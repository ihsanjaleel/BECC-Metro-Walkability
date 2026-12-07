"""STEP 3 - build the classified pedestrian link layer from OpenStreetMap.

Run in: Python Command Prompt:  propy C:\\BECC_TOD\\scripts\\03_classify_links.py
Re-run any time after editing data\\inputs\\link_overrides.csv (your verified corrections).

Outputs (BECC_TOD.gdb):
    walk_links       every OSM way split at junctions, with status (Public / Conditional / Uncertain / Excluded)
                     and reason. This is the master layer; the networks in step 4 are copies of it.
    land_areas       restricted land, likely-gated premises and station premises from OSM
    railway_lines    railway lines (barriers; crossings are checked in step 5)
    osm_points       gates, level crossings and OSM station entrances
    outputs\\qa\\03_link_status_summary.csv
"""
import arcpy, os, json, csv
from collections import defaultdict
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)
import osm_rules as R
importlib.reload(R)

arcpy.env.overwriteOutput = True
UTM = arcpy.SpatialReference(C.UTM_WKID)
WGS = arcpy.SpatialReference(C.WGS_WKID)
ways_js = json.load(open(os.path.join(C.RAW, "osm_ways.json"), encoding="utf-8"))["elements"]
areas_js = json.load(open(os.path.join(C.RAW, "osm_areas.json"), encoding="utf-8"))["elements"]

nodes = {e["id"]: (e["lon"], e["lat"]) for e in ways_js if e["type"] == "node"}

# walkways drawn into the network (config.DRAWN_WALKWAYS): a new node on the target way, then a footway to it
DRAWN = {}
_way_by_id = {e["id"]: e for e in ways_js if e["type"] == "way"}
for k, d in enumerate(getattr(C, "DRAWN_WALKWAYS", [])):
<<<<<<< Updated upstream
    tw, a = _way_by_id.get(d["to_way"]), nodes.get(d["from_node"])
=======
    a = nodes.get(d["from_node"])
    if d.get("to_node"):                               # walkway to an existing OSM node
        if a is None or d["to_node"] not in nodes:
            print(f"Drawn walkway {d['id']}: node {d['from_node']} or {d['to_node']} not in the download - skipped")
            continue
        ways_js.append({"type": "way", "id": d["id"], "nodes": [d["from_node"], d["to_node"]],
                        "tags": {"highway": "footway", "becc_drawn": "yes"}})
        DRAWN[d["id"]] = d
        b = nodes[d["to_node"]]
        print(f"Drawn walkway {d['id']}: {round((((a[0] - b[0]) * 111320 * 0.9744) ** 2 + ((a[1] - b[1]) * 110574) ** 2) ** 0.5, 1)} m to node {d['to_node']}")
        continue
    tw = _way_by_id.get(d["to_way"])
>>>>>>> Stashed changes
    if tw is None or a is None:
        print(f"Drawn walkway {d['id']}: OSM way {d['to_way']} or node {d['from_node']} not in the download - skipped")
        continue
    kx = 111320 * 0.9744                               # metres per degree of longitude at 13 N
    best = None
    for i in range(len(tw["nodes"]) - 1):
        p, q = nodes.get(tw["nodes"][i]), nodes.get(tw["nodes"][i + 1])
        if p is None or q is None:
            continue
        dx, dy = (q[0] - p[0]) * kx, (q[1] - p[1]) * 110574
        L2 = dx * dx + dy * dy or 1e-9
        t = max(0.0, min(1.0, ((a[0] - p[0]) * kx * dx + (a[1] - p[1]) * 110574 * dy) / L2))
        fx, fy = p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])
        dist = ((a[0] - fx) * kx) ** 2 + ((a[1] - fy) * 110574) ** 2
        if best is None or dist < best[0]:
            best = (dist, i, t, (fx, fy))
    _, i, t, foot = best
    if t <= 0.001:
        end = tw["nodes"][i]
    elif t >= 0.999:
        end = tw["nodes"][i + 1]
    else:
        end = -(k + 1)                                  # new node, negative id
        nodes[end] = foot
        tw["nodes"].insert(i + 1, end)
    ways_js.append({"type": "way", "id": d["id"], "nodes": [d["from_node"], end],
                    "tags": {"highway": "footway", "becc_drawn": "yes"}})
    DRAWN[d["id"]] = d
    print(f"Drawn walkway {d['id']}: {round(best[0] ** 0.5, 1)} m to way {d['to_way']}")
<<<<<<< Updated upstream
=======
REMOVED = {d["osm_id"]: d["note"] for d in getattr(C, "REMOVED_WAYS", [])}
>>>>>>> Stashed changes
point_tags = {e["id"]: e.get("tags", {}) for e in areas_js if e["type"] == "node"}

# ---------------------------------------------------------------- 1. tag rules and splitting at junctions
links, rails = [], []
for e in ways_js:
    if e["type"] != "way":
        continue
    t = e.get("tags", {})
    if "railway" in t and "highway" not in t:
        if t["railway"] in ("rail", "narrow_gauge", "light_rail", "subway", "monorail"):
            rails.append((e["id"], t, e["nodes"]))
        continue
    res = R.classify_tags(t)
    if res is None:
        continue
    status, reason, rc, flags = res
    # gates and pedestrian rail crossings on the way
    for n in e["nodes"]:
        pt = point_tags.get(n, {})
        if pt.get("barrier"):
            acc = pt.get("access") or pt.get("foot") or ""
            if acc in R.NO_ACCESS and status == "Public":
                status, reason = "Uncertain", f"{pt['barrier']} with access={acc} on this way"
            elif acc in R.CONDITIONAL_ACCESS and status == "Public":
                status, reason = "Conditional", f"{pt['barrier']} with access={acc}"
            else:
                flags.add("gate")
        if pt.get("railway") == "crossing" and status == "Public":
            status, reason = "Conditional", "at-grade pedestrian railway crossing (verify legality and safety)"
    if e["id"] in REMOVED:
        status, reason = "Excluded", "Removed (BECC_TOD): " + REMOVED[e["id"]]
    links.append(dict(id=e["id"], tags=t, nodes=e["nodes"], status=status, reason=reason, rc=rc, flags=flags))

# road-centreline method: join stairs, bridges and paths left hanging by the dropped sidewalks to the nearest road
KX, KY = 111320 * 0.9744, 110574
dropped_nodes = {n for l in links if l["reason"].startswith("Separately drawn") for n in l["nodes"]}
deg = defaultdict(int)
for l in links:
    if l["status"] != "Excluded":
        for n in l["nodes"]:
            deg[n] += 1
road_links = [l for l in links if l["status"] == "Public" and l["tags"].get("highway") in (set(R.MAIN) | set(R.LOCAL))]
cells = defaultdict(list)                               # 100 m grid of road segments for a quick nearest search
for l in road_links:
    for i in range(len(l["nodes"]) - 1):
        p, q = nodes.get(l["nodes"][i]), nodes.get(l["nodes"][i + 1])
        if p and q:
            for cx in range(int(min(p[0], q[0]) * KX // 100), int(max(p[0], q[0]) * KX // 100) + 1):
                for cy in range(int(min(p[1], q[1]) * KY // 100), int(max(p[1], q[1]) * KY // 100) + 1):
                    cells[(cx, cy)].append((l, i))
skip = set(getattr(C, "NO_AUTO_JOIN_NODES", []))
maxd = getattr(C, "AUTO_JOIN_MAX_M", 30)
AUTO, joins = {}, []
for l in [l for l in links if l["status"] != "Excluded" and l["tags"].get("highway") in R.PATHS and l["rc"] != "Sidewalk"]:
    for n in {l["nodes"][0], l["nodes"][-1]}:
        if n not in nodes or n in skip or deg[n] != 1 or n not in dropped_nodes:
            continue
        a = nodes[n]
        cx, cy = int(a[0] * KX // 100), int(a[1] * KY // 100)
        best = None
        for c in [(cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
            for rl, i in cells.get(c, []):
                p, q = nodes[rl["nodes"][i]], nodes[rl["nodes"][i + 1]]
                dx, dy = (q[0] - p[0]) * KX, (q[1] - p[1]) * KY
                L2 = dx * dx + dy * dy or 1e-9
                t = max(0.0, min(1.0, ((a[0] - p[0]) * KX * dx + (a[1] - p[1]) * KY * dy) / L2))
                f = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                dd = (((a[0] - f[0]) * KX) ** 2 + ((a[1] - f[1]) * KY) ** 2) ** 0.5
                if best is None or dd < best[0]:
                    best = (dd, rl, i, t, f)
        if best is None or best[0] > maxd:
            continue
        dd, rl, i, t, f = best
        if dd < 0.5 and 0.001 < t < 0.999:                # path end already on the road line: share the node
            rl["nodes"].insert(i + 1, n)
            joins.append(dict(id="(shared node)", from_node=n, from_way=l["id"], to_way=rl["id"], dist_m=round(dd, 1)))
            continue
        if t <= 0.001:
            end = rl["nodes"][i]
        elif t >= 0.999:
            end = rl["nodes"][i + 1]
        else:
            end = -(1000 + len(joins))
            nodes[end] = f
            rl["nodes"].insert(i + 1, end)
        aid = f"a-{len(AUTO) + 1}"
        joins.append(dict(id=aid, from_node=n, from_way=l["id"], to_way=rl["id"], dist_m=round(dd, 1)))
        AUTO[aid] = f"Joined to the road centreline (drawn sidewalk dropped): {round(dd, 1)} m from OSM way {l['id']}"
        links.append(dict(id=aid, tags={"highway": "footway", "becc_auto": "yes"}, nodes=[n, end], status="Public",
                          reason=AUTO[aid], rc="Footway", flags=set()))
        # rebuild the grid entries of this road link, whose node list just changed
        for c in list(cells):
            cells[c] = [(x, j) for x, j in cells[c] if x is not rl]
        for j in range(len(rl["nodes"]) - 1):
            p, q = nodes.get(rl["nodes"][j]), nodes.get(rl["nodes"][j + 1])
            if p and q:
                for cx2 in range(int(min(p[0], q[0]) * KX // 100), int(max(p[0], q[0]) * KX // 100) + 1):
                    for cy2 in range(int(min(p[1], q[1]) * KY // 100), int(max(p[1], q[1]) * KY // 100) + 1):
                        cells[(cx2, cy2)].append((rl, j))
with open(os.path.join(C.QA, "03_auto_joins.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["id", "from_node", "from_way", "to_way", "dist_m"])
    w.writeheader()
    w.writerows(joins)
print(f"Links joined to the road centreline after dropping drawn sidewalks: {len(joins)} (outputs\\qa\\03_auto_joins.csv)")

splits = R.split_points([l["nodes"] for l in links])
print(f"OSM ways kept as links: {len(links)}; railway lines: {len(rails)}")

# ---------------------------------------------------------------- 2. write layers (WGS84, then project)
tmp_gdb = arcpy.env.scratchGDB
LINK_FIELDS = [("osm_id", "TEXT", 15), ("seg_no", "SHORT", None), ("highway", "TEXT", 30), ("fclass", "TEXT", 30),
               ("name", "TEXT", 120), ("road_class", "TEXT", 30), ("status", "TEXT", 12), ("reason", "TEXT", 160),
               ("bridge", "TEXT", 40), ("tunnel", "TEXT", 40), ("layer", "SHORT", None), ("foot", "TEXT", 40),
               ("access", "TEXT", 40), ("service", "TEXT", 40), ("flags", "TEXT", 60), ("oneway", "TEXT", 2),
               ("walk", "SHORT", None), ("way_len_m", "DOUBLE", None)]


def new_fc(path, geom, fields):
    if arcpy.Exists(path):
        arcpy.management.Delete(path)
    arcpy.management.CreateFeatureclass(os.path.dirname(path), os.path.basename(path), geom, spatial_reference=WGS)
    for n, t, L in fields:
        arcpy.management.AddField(path, n, t, field_length=L)


def line(coords):
    return arcpy.Polyline(arcpy.Array([arcpy.Point(x, y) for x, y in coords]), WGS)


tmp_links = os.path.join(tmp_gdb, "links_wgs")
new_fc(tmp_links, "POLYLINE", LINK_FIELDS)
names = [f[0] for f in LINK_FIELDS] + ["SHAPE@"]
n_seg = 0
with arcpy.da.InsertCursor(tmp_links, names) as ins:
    for l in links:
        t = l["tags"]
        for k, part in enumerate(R.split_way(l["nodes"], splits)):
            coords = [nodes[n] for n in part if n in nodes]
            if len(coords) < 2:
                continue
            ins.insertRow([str(l["id"]), k, t.get("highway")[:30], t.get("highway")[:30], t.get("name", "")[:120], l["rc"],
                           l["status"], l["reason"][:160], t.get("bridge", "")[:40], t.get("tunnel", "")[:40],
                           R._int(t.get("layer", "0")), t.get("foot", "")[:40], t.get("access", "")[:40], t.get("service", "")[:40],
                           ",".join(sorted(l["flags"])), "B", 1, None, line(coords)])
            n_seg += 1
arcpy.management.Project(tmp_links, C.fc("walk_links"), UTM)
print("Link segments:", n_seg)

tmp_rail = os.path.join(tmp_gdb, "rail_wgs")
new_fc(tmp_rail, "POLYLINE", [("osm_id", "TEXT", 15), ("railway", "TEXT", 20), ("name", "TEXT", 120),
                              ("bridge", "TEXT", 40), ("tunnel", "TEXT", 40), ("layer", "SHORT", None)])
with arcpy.da.InsertCursor(tmp_rail, ["osm_id", "railway", "name", "bridge", "tunnel", "layer", "SHAPE@"]) as ins:
    for i, t, nd in rails:
        coords = [nodes[n] for n in nd if n in nodes]
        if len(coords) >= 2:
            ins.insertRow([str(i), t["railway"][:20], t.get("name", "")[:120], t.get("bridge", "")[:40], t.get("tunnel", "")[:40],
                           R._int(t.get("layer", "0")), line(coords)])
arcpy.management.Project(tmp_rail, C.fc("railway_lines"), UTM)

tmp_area = os.path.join(tmp_gdb, "areas_wgs")
new_fc(tmp_area, "POLYGON", [("osm_id", "TEXT", 20), ("hardness", "TEXT", 12), ("kind", "TEXT", 80), ("name", "TEXT", 120)])
tmp_pts = os.path.join(tmp_gdb, "points_wgs")
new_fc(tmp_pts, "POINT", [("osm_id", "TEXT", 15), ("kind", "TEXT", 40), ("value", "TEXT", 40), ("access", "TEXT", 20),
                          ("name", "TEXT", 120)])
area_rows, point_rows = [], []          # collected first: one insert cursor open at a time
for e in areas_js:
    t = e.get("tags", {})
    if e["type"] == "node":
        kind = "barrier" if "barrier" in t else ("railway" if "railway" in t else "entrance")
        point_rows.append([str(e["id"]), kind, (t.get("barrier") or t.get("railway") or t.get("entrance", ""))[:40],
                           (t.get("access", "") or t.get("foot", ""))[:20], t.get("name", "")[:120],
                           arcpy.PointGeometry(arcpy.Point(e["lon"], e["lat"]), WGS)])
        continue
    ak = R.area_kind(t)
    if ak is None:
        continue
    if e["type"] == "way":
        g = e.get("geometry", [])
        rings = [[(p["lon"], p["lat"]) for p in g]] if g and (g[0] == g[-1]) else []
    else:
        rings = R.rings_from_relation(e.get("members", []))
    if not rings:
        continue
    poly = arcpy.Polygon(arcpy.Array([arcpy.Array([arcpy.Point(x, y) for x, y in r]) for r in rings]), WGS)
    area_rows.append([f"{e['type'][0]}{e['id']}", ak[0], ak[1][:80], t.get("name", "")[:120], poly])
with arcpy.da.InsertCursor(tmp_area, ["osm_id", "hardness", "kind", "name", "SHAPE@"]) as ia:
    for r in area_rows:
        ia.insertRow(r)
with arcpy.da.InsertCursor(tmp_pts, ["osm_id", "kind", "value", "access", "name", "SHAPE@"]) as ip:
    for r in point_rows:
        ip.insertRow(r)
print(f"Land / premises polygons: {len(area_rows)}; points: {len(point_rows)}")
arcpy.management.Project(tmp_area, C.fc("land_areas"), UTM)
arcpy.management.Project(tmp_pts, C.fc("osm_points"), UTM)
arcpy.management.RepairGeometry(C.fc("land_areas"))

# ---------------------------------------------------------------- 3. rules that need geometry
L = C.fc("walk_links")
way_len, seg_len = defaultdict(float), {}
for oid, osm, ln in arcpy.da.SearchCursor(L, ["OID@", "osm_id", "SHAPE@LENGTH"]):
    way_len[osm] += ln
    seg_len[oid] = ln

# 3a. share of each link inside restricted / gated / station areas
inside = defaultdict(lambda: defaultdict(float))
labels = {}
ix = os.path.join(tmp_gdb, "links_x_areas")
arcpy.analysis.PairwiseIntersect([L, C.fc("land_areas")], ix, "ALL")
fid = [f.name for f in arcpy.ListFields(ix) if f.name.upper().startswith("FID_WALK_LINKS")][0]
for lid, hard, kind, nm, ln in arcpy.da.SearchCursor(ix, [fid, "hardness", "kind", "name_1", "SHAPE@LENGTH"]):
    inside[lid][hard] += ln
    labels[(lid, hard)] = kind + (f": {nm}" if nm else "")

# 3b. path bridges crossing a railway -> railway foot-over-bridges
lyr = arcpy.management.MakeFeatureLayer(L, "pb", "flags LIKE '%path_bridge%' AND road_class <> 'Sidewalk'")
arcpy.management.SelectLayerByLocation(lyr, "INTERSECT", C.fc("railway_lines"))
fob = {r[0] for r in arcpy.da.SearchCursor(lyr, ["OID@"])}
arcpy.management.Delete("pb")

PATH_CLASSES = set(R.PATHS.values()) | {"Sidewalk"}
MAIN_CLASSES = set(R.MAIN.values())

# 3c. footways / paths crossing a railway line at grade where no level or pedestrian crossing is mapped
pc_where = ("road_class IN ('" + "','".join(sorted(PATH_CLASSES)) + "') AND (flags IS NULL OR flags NOT LIKE '%path_bridge%') "
            "AND (tunnel IS NULL OR tunnel IN ('', 'no', 'culvert', 'building_passage'))")
pc = arcpy.management.MakeFeatureLayer(L, "pc", pc_where)
rl = arcpy.management.MakeFeatureLayer(C.fc("railway_lines"), "rl", "railway IN ('rail', 'narrow_gauge')")
px = os.path.join(tmp_gdb, "paths_x_rail")
arcpy.analysis.PairwiseIntersect(["pc", "rl"], px, "ALL", output_type="POINT")
xing = [g for g, v in arcpy.da.SearchCursor(C.fc("osm_points"), ["SHAPE@", "value"]) if v in ("level_crossing", "crossing")]
pfid = [f.name for f in arcpy.ListFields(px) if f.name.upper().startswith("FID_") and "RAIL" not in f.name.upper()][0]
path_rail = {lid for lid, g in arcpy.da.SearchCursor(px, [pfid, "SHAPE@"]) if not any(g.distanceTo(c) < 15 for c in xing)}   # 15 m: a sidewalk runs beside the road crossing node
arcpy.management.Delete("pc"); arcpy.management.Delete("rl")
print("Paths crossing the railway at grade with no crossing mapped:", len(path_rail))
with arcpy.da.UpdateCursor(L, ["OID@", "osm_id", "road_class", "status", "reason", "flags", "way_len_m"]) as cur:
    for oid, osm, rc, st, why, flags, _ in cur:
        wl, ln = way_len[osm], seg_len[oid]
        fl = flags.split(",") if flags else []
        share = {h: v / ln for h, v in inside.get(oid, {}).items()} if ln > 0 else {}
        if osm in DRAWN:
            st, why = "Public", "Drawn walkway (BECC_TOD): " + DRAWN[osm]["note"]
<<<<<<< Updated upstream
=======
        elif osm in AUTO:
            st, why = "Public", AUTO[osm]
        elif why and why.startswith(("Removed (BECC_TOD)", "Separately drawn")):
            pass
>>>>>>> Stashed changes
        elif st != "Excluded":
            if "named_flyover" in fl and ("road_bridge" in fl or "road_underpass" in fl):
                st, why = "Excluded", "Named flyover / elevated road / vehicle underpass"
            elif "road_bridge" in fl or "road_underpass" in fl:
                if wl > 150:
                    st, why = "Excluded", "Road bridge or underpass over 150 m, no footway tagged (grade-separated)"
                elif wl >= 60 and st == "Public":
                    st, why = "Uncertain", "Road bridge or underpass 60-150 m: check for a footpath"
            if oid in fob:
                st, why = "Conditional", "Railway foot-over-bridge: platform ticket may be needed (Policy 2.1.2: free traverse)"
            elif oid in path_rail and st != "Excluded":
                st, why = "Uncertain", "Path crosses the railway at grade, no crossing mapped (trespass? verify)"
            elif rc not in MAIN_CLASSES and share.get("restricted", 0) >= 0.8:
                st, why = "Excluded", "Inside restricted land - " + labels[(oid, "restricted")]
            elif rc in PATH_CLASSES and share.get("station", 0) >= 0.5 and st == "Public":
                st, why = "Conditional", "Inside station premises (paid / unpaid area to verify) - " + labels[(oid, "station")]
            elif rc not in MAIN_CLASSES and share.get("gated", 0) >= 0.8 and st == "Public":
                st, why = "Uncertain", "Inside likely gated premises - " + labels[(oid, "gated")]
        cur.updateRow([oid, osm, rc, st, (why or "")[:160], flags, round(wl, 1)])

# ---------------------------------------------------------------- 4. your verified corrections (always win)
ov_path = os.path.join(C.INPUTS, "link_overrides.csv")
if not os.path.exists(ov_path):
    with open(ov_path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["osm_id", "status", "note"])
ov = {r["osm_id"].strip(): r for r in csv.DictReader(open(ov_path, encoding="utf-8")) if r.get("osm_id")}
n_ov = 0
if ov:
    with arcpy.da.UpdateCursor(L, ["osm_id", "status", "reason"]) as cur:
        for osm, st, why in cur:
            if osm in ov and ov[osm]["status"] in ("Public", "Conditional", "Uncertain", "Excluded"):
                cur.updateRow([osm, ov[osm]["status"], ("Verified: " + ov[osm].get("note", ""))[:160]])
                n_ov += 1
print("Overrides applied to segments:", n_ov)

# ---------------------------------------------------------------- 5. summary
summ = defaultdict(lambda: [0, 0.0])
for st, why, ln in arcpy.da.SearchCursor(L, ["status", "reason", "SHAPE@LENGTH"]):
    key = (st, why.split(" - ")[0].split(":")[0] if why else "")
    summ[key][0] += 1
    summ[key][1] += ln / 1000
out = os.path.join(C.QA, "03_link_status_summary.csv")
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["status", "reason", "segments", "km"])
    for (st, why), (n, km) in sorted(summ.items()):
        w.writerow([st, why, n, round(km, 2)])
tot = defaultdict(float)
for (st, _), (_, km) in summ.items():
    tot[st] += km
print("km by status:", {k: round(v, 1) for k, v in tot.items()})
print("Saved:", out)
print("NEXT: run 04_build_networks.py")
