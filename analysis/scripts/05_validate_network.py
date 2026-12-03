"""STEP 5 - check the network before any catchment is drawn.

Run in: Python Command Prompt:  propy C:\\BECC_TOD\\scripts\\05_validate_network.py
Checks the 'public' network (the one the zones are drawn from) and lists what needs verification.

Outputs (BECC_TOD.gdb and outputs\\qa):
    qa_components      public links with the id and size of their connected piece
    qa_gaps            dead ends within 5 m of an unconnected link (likely drawing gaps in OSM)
    qa_rail_crossings  places where a walk link meets a railway line, and whether that is a mapped crossing
    qa_entrances       each entrance with the link it would start from
    05_components.csv, 05_entrance_check.csv, 05_rail_crossings.csv, 05_verify_links.csv
What to look at: see docs\\RUN_STEPS.md, step 5.
"""
import arcpy, os, csv
from collections import defaultdict
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

arcpy.env.overwriteOutput = True
NET = C.net_lines(C.BASE_SCENARIO)
ENT = C.fc("entrances_scope")
TMP = arcpy.env.scratchGDB


def write_csv(name, rows):
    path = os.path.join(C.QA, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print("Saved", path, f"({len(rows)} rows)")


# ---------------------------------------------------------------- 1. connected pieces
parent = {}


def find(a):
    while parent.setdefault(a, a) != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


key = lambda p: (round(p.X, 2), round(p.Y, 2))
ends = {}
for oid, g in arcpy.da.SearchCursor(NET, ["OID@", "SHAPE@"]):
    a, b = key(g.firstPoint), key(g.lastPoint)
    ends[oid] = (a, b, g.length)
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[ra] = rb
comp_len, comp_n = defaultdict(float), defaultdict(int)
for oid, (a, b, ln) in ends.items():
    comp_len[find(a)] += ln
    comp_n[find(a)] += 1
order = sorted(comp_len, key=lambda c: -comp_len[c])
cid = {c: i + 1 for i, c in enumerate(order)}

QC = C.fc("qa_components")
arcpy.management.CopyFeatures(NET, QC)
arcpy.management.AddField(QC, "comp_id", "LONG")
arcpy.management.AddField(QC, "comp_km", "DOUBLE")
with arcpy.da.UpdateCursor(QC, ["OID@", "comp_id", "comp_km"]) as cur:
    for oid, _, _ in cur:
        c = find(ends[oid][0])
        cur.updateRow([oid, cid[c], round(comp_len[c] / 1000, 3)])
print(f"Public network: {len(order)} connected pieces; largest {comp_len[order[0]] / 1000:.1f} km "
      f"({100 * comp_len[order[0]] / sum(comp_len.values()):.1f}% of length)")

# ---------------------------------------------------------------- 2. entrances: where would each start?
near_tbl = os.path.join(TMP, "ent_near")
arcpy.analysis.GenerateNearTable(ENT, QC, near_tbl, f"{3 * C.SEARCH_TOLERANCE_M} Meters", "LOCATION", "NO_ANGLE",
                                 "ALL", 3)
link = {r[0]: r[1:] for r in arcpy.da.SearchCursor(QC, ["OID@", "name", "road_class", "bridge", "comp_id", "comp_km"])}
ent_info = {r[0]: r[1:] for r in arcpy.da.SearchCursor(ENT, ["OID@", "entrance_id", "station_id", "station_name", "SHAPE@"])}
near = defaultdict(list)
for fid, nid, d, rank in arcpy.da.SearchCursor(near_tbl, ["IN_FID", "NEAR_FID", "NEAR_DIST", "NEAR_RANK"]):
    near[fid].append((rank, d, nid))
osm_ent = [g for g, k, v in arcpy.da.SearchCursor(C.fc("osm_points"), ["SHAPE@", "kind", "value"])
           if v in ("subway_entrance", "train_station_entrance") or k == "entrance"]
rows = []
for fid, (eid, sid, sname, g) in ent_info.items():
    cand = sorted(near.get(fid, []))
    d_osm = min([g.distanceTo(o) for o in osm_ent], default=None)
    flag = []
    if not cand or cand[0][1] > C.SEARCH_TOLERANCE_M:
        flag.append(f"no public link within {C.SEARCH_TOLERANCE_M:.0f} m: check location or network")
    else:
        d0, n0 = cand[0][1], link[cand[0][2]]
        if n0[2] not in ("", "no"):
            flag.append("nearest link is a bridge: check level")
        if n0[3] != 1:
            flag.append(f"nearest link is on a separate network piece of {n0[4]} km (step 6 snaps to the main network instead)")
        if len(cand) > 1 and cand[1][1] - d0 < 10 and link[cand[1][2]][0] != n0[0]:
            flag.append("two different streets within 10 m: check which one the entrance opens onto")
    if d_osm is not None and d_osm > 30:
        flag.append(f"nearest OSM station entrance is {d_osm:.0f} m away: check position")
    n0 = link[cand[0][2]] if cand else ("", "", "", "", "")
    rows.append(dict(station_id=sid, station_name=sname, entrance_id=eid,
                     dist_to_link_m=round(cand[0][1], 1) if cand else None, link_name=n0[0], link_class=n0[1],
                     link_piece=n0[3], dist_to_osm_entrance_m=round(d_osm, 1) if d_osm is not None else None,
                     check="; ".join(flag) or "ok"))
write_csv("05_entrance_check.csv", sorted(rows, key=lambda r: (r["station_id"], r["entrance_id"])))
arcpy.management.CopyFeatures(ENT, C.fc("qa_entrances"))

# ---------------------------------------------------------------- 3. dead ends close to another piece
pts = os.path.join(TMP, "dead_ends")
arcpy.management.CreateFeatureclass(TMP, "dead_ends", "POINT", spatial_reference=arcpy.Describe(NET).spatialReference)
arcpy.management.AddField(pts, "comp_id", "LONG")
deg = defaultdict(int)
for a, b, _ in ends.values():
    deg[a] += 1
    deg[b] += 1
with arcpy.da.InsertCursor(pts, ["comp_id", "SHAPE@XY"]) as ins:
    for oid, (a, b, _) in ends.items():
        for p in (a, b):
            if deg[p] == 1:
                ins.insertRow([cid[find(p)], p])
gap_tbl = os.path.join(TMP, "gap_near")
arcpy.analysis.GenerateNearTable(pts, QC, gap_tbl, "5 Meters", "LOCATION", "NO_ANGLE", "ALL", 5)
pcomp = {r[0]: r[1] for r in arcpy.da.SearchCursor(pts, ["OID@", "comp_id"])}
lcomp = {r[0]: r[1] for r in arcpy.da.SearchCursor(QC, ["OID@", "comp_id"])}
gaps = {}
for fid, nid, d, x, y in arcpy.da.SearchCursor(gap_tbl, ["IN_FID", "NEAR_FID", "NEAR_DIST", "FROM_X", "FROM_Y"]):
    if lcomp[nid] != pcomp[fid] and d > 0.01:
        gaps.setdefault(fid, (round(d, 2), x, y, pcomp[fid], lcomp[nid]))
QG = C.fc("qa_gaps")
arcpy.management.CreateFeatureclass(C.GDB, "qa_gaps", "POINT", spatial_reference=arcpy.Describe(NET).spatialReference)
for f, t in [("gap_m", "DOUBLE"), ("piece", "LONG"), ("other_piece", "LONG")]:
    arcpy.management.AddField(QG, f, t)
with arcpy.da.InsertCursor(QG, ["gap_m", "piece", "other_piece", "SHAPE@XY"]) as ins:
    for d, x, y, a, b in gaps.values():
        ins.insertRow([d, a, b, (x, y)])
print("Possible drawing gaps (dead end within 5 m of another network piece):", len(gaps))

# ---------------------------------------------------------------- 4. walk links meeting railway lines
rail = arcpy.management.MakeFeatureLayer(C.fc("railway_lines"), "rail_lyr", "railway IN ('rail','narrow_gauge')")
xp = os.path.join(TMP, "rail_x")
arcpy.analysis.PairwiseIntersect([NET, rail], xp, "ALL", output_type="POINT")
crossings = [g for g, v in arcpy.da.SearchCursor(C.fc("osm_points"), ["SHAPE@", "value"])
             if v in ("level_crossing", "crossing")]
QR = C.fc("qa_rail_crossings")
arcpy.management.CopyFeatures(xp, QR)
arcpy.management.AddField(QR, "verdict", "TEXT", field_length=120)
rrows = []
flds = [f.name for f in arcpy.ListFields(QR)]
b1, b2 = ("bridge", "bridge_1") if "bridge_1" in flds else ("bridge", "bridge")
with arcpy.da.UpdateCursor(QR, ["SHAPE@", "name", "highway", b1, b2, "verdict"]) as cur:
    for g, nm, hw, lb, rb, _ in cur:
        g1 = g if g.type == "point" else arcpy.PointGeometry(g.firstPoint, g.spatialReference)
        if (lb or "") not in ("", "no") or (rb or "") not in ("", "no"):
            v = "grade-separated (bridge): fine if the bridge is walkable"
        elif any(g1.distanceTo(c) < 15 for c in crossings):
            v = "mapped level / pedestrian crossing: check it is open and safe"
        else:
            v = "PROBLEM: link crosses the railway at grade with no crossing mapped"
        cur.updateRow([g, nm, hw, lb, rb, v])
        ll = g1.projectAs(arcpy.SpatialReference(C.WGS_WKID)).firstPoint
        rrows.append(dict(link_name=nm, highway=hw, lat=round(ll.Y, 6), lon=round(ll.X, 6),
                          x=round(g1.firstPoint.X, 1), y=round(g1.firstPoint.Y, 1), verdict=v))
arcpy.management.Delete("rail_lyr")
write_csv("05_rail_crossings.csv", rrows)

# ---------------------------------------------------------------- 5. links to verify, nearest the stations first
lyr = arcpy.management.MakeFeatureLayer(C.fc("walk_links"), "ver_lyr", "status IN ('Uncertain','Conditional')")
vt = os.path.join(TMP, "ver_near")
arcpy.analysis.GenerateNearTable(lyr, ENT, vt, f"{C.minutes_to_metres(C.STANDARD_MIN) + 200:.0f} Meters",
                                 closest="CLOSEST")
dist = {r[0]: (r[1], r[2]) for r in arcpy.da.SearchCursor(vt, ["IN_FID", "NEAR_DIST", "NEAR_FID"])}
eid = {r[0]: r[1] for r in arcpy.da.SearchCursor(ENT, ["OID@", "station_id"])}
vrows, seen = [], set()
for oid, osm, nm, hw, st, why, ln in arcpy.da.SearchCursor(lyr, ["OID@", "osm_id", "name", "highway", "status",
                                                                 "reason", "SHAPE@LENGTH"]):
    if oid in dist and osm not in seen:
        seen.add(osm)
        vrows.append(dict(osm_id=osm, station_id=eid[dist[oid][1]], dist_to_entrance_m=round(dist[oid][0]),
                          status=st, reason=why, name=nm, highway=hw, length_m=round(ln),
                          osm_link=f"https://www.openstreetmap.org/way/{osm}", your_decision="", note=""))
arcpy.management.Delete("ver_lyr")
write_csv("05_verify_links.csv", sorted(vrows, key=lambda r: r["dist_to_entrance_m"]))
write_csv("05_components.csv", [dict(piece=cid[c], km=round(comp_len[c] / 1000, 3), links=comp_n[c]) for c in order[:50]])
print("NEXT: review the QA layers (docs\\RUN_STEPS.md), record decisions in data\\inputs\\link_overrides.csv, "
      "re-run 03-05 if anything changed, then run 06_service_areas.py")
