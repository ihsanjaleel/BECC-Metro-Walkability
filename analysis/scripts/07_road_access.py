"""STEP 7 - roads within a 6- and 12-minute walk of each station, and station statistics.

Walkability framing (agreed 3 Dec 2026): accessibility is measured on the roads themselves, as a proxy for
footpaths, not as zones of land. Roads are counted by centreline length; footways, paths, steps and pedestrian
streets are listed separately; separately drawn sidewalks are listed on their own and never added to road km.
The time limits are the Bengaluru TOD Policy's walking times (Ch. 2, p. 2; Table 1, p. 3): 6 minutes = 500 m and
12 minutes = 1,000 m along the public network at 5 km/h.

Divided roads: OpenStreetMap draws a divided road as two one-way lines, one per carriageway. To count centreline
length, main roads (arterial, sub-arterial, collector) tagged one-way count at half their length.

Reads: iso_lines (step 6) and data\\raw\\osm_ways.json (one-way tags)
Run in: ArcGIS Pro Python window (paste) or  propy C:\\BECC_TOD\\scripts\\07_road_access.py
Outputs (BECC_TOD.gdb): reached_roads (dissolved by station, time band, road type and name), station_stats (table)
                        + outputs\\qa\\07_station_stats.csv
"""
import arcpy, os, csv, json
from collections import defaultdict
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

arcpy.env.overwriteOutput = True
TMP = arcpy.env.scratchGDB
B = C.BASE_SCENARIO
M6, M12 = C.CORE_MIN, C.STANDARD_MIN
ROADS = ("arterial", "sub_arterial", "collector", "local", "service")
ROAD_CLASSES = ("Arterial", "Sub-arterial", "Collector", "Local", "Service road")   # tracks: paths, not road km

# ---------------------------------------------------------------- 1. reached roads, one line per station / band / road
lyr = arcpy.management.MakeFeatureLayer(C.fc("iso_lines"), "iso_pub", f"scenario = '{B}'")
rr = C.fc("reached_roads")
arcpy.analysis.PairwiseDissolve(lyr, rr, ["station_id", "station_name", "minutes", "road_class", "name"])
arcpy.management.Delete("iso_pub")
arcpy.management.AddField(rr, "band", "TEXT", field_length=20)
arcpy.management.AddField(rr, "length_m", "DOUBLE")
with arcpy.da.UpdateCursor(rr, ["minutes", "band", "SHAPE@LENGTH", "length_m"]) as cur:
    for m, _, ln, _ in cur:
        cur.updateRow([m, "0-6 min" if m == M6 else "6-12 min", ln, round(ln, 1)])
print("reached_roads:", arcpy.management.GetCount(rr)[0], "lines")

# ---------------------------------------------------------------- 3. km by road type, per scenario, station and time
GROUP = {"Arterial": "arterial", "Sub-arterial": "sub_arterial", "Collector": "collector", "Local": "local",
         "Service road": "service", "Track": "footpath", "Pedestrian street": "footpath", "Footway": "footpath",
         "Path": "footpath", "Steps": "footpath", "Cycleway": "footpath", "Indoor corridor": "footpath",
         "Sidewalk": "sidewalk"}
MAIN = ("arterial", "sub_arterial", "collector")
ways = json.load(open(os.path.join(C.RAW, "osm_ways.json"), encoding="utf-8"))["elements"]
# a one-way main road counts as one carriageway of a divided road only when another one-way main road with the
# same name runs alongside it (a vertex within 60 m of its midpoint); ordinary one-way streets count in full
import math
nodes = {e["id"]: (e["lat"], e["lon"]) for e in ways if e["type"] == "node"}
MAIN_HW = ("trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link")
cand = defaultdict(list)
for e in ways:
    t = e.get("tags", {})
    if e["type"] == "way" and t.get("highway") in MAIN_HW and t.get("oneway") in ("yes", "1", "-1"):
        pts = [nodes[n] for n in e["nodes"] if n in nodes]
        if len(pts) >= 2:
            cand[(t.get("name") or t.get("ref") or "").lower()].append((str(e["id"]), pts))
def _d(a, b):
    return math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - b[0]) * 110540)
oneway = set()
for key, lst in cand.items():
    for wid, pts in lst:
        mid = pts[len(pts) // 2]
        if any(oid != wid and any(_d(mid, q) < 60 for q in opts) for oid, opts in lst):
            oneway.add(wid)
print(f"Divided-road carriageways found: {len(oneway)} one-way main-road ways with a parallel twin")
del ways, nodes

km = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))     # km[scenario][station][f"{group}_{m}"]
for scen in C.SCENARIOS:
    for m in (M6, M12):
        l3 = arcpy.management.MakeFeatureLayer(C.fc("iso_lines"), "kmlyr", f"scenario = '{scen}' AND minutes <= {m}")
        d = os.path.join(TMP, "km_diss")
        # one line per station and OSM way: stretches reached from several entrances are counted once
        arcpy.analysis.PairwiseDissolve(l3, d, ["station_id", "osm_id", "road_class"])
        arcpy.management.Delete("kmlyr")
        for sid, osm, rc, ln in arcpy.da.SearchCursor(d, ["station_id", "osm_id", "road_class", "SHAPE@LENGTH"]):
            g = GROUP.get(rc)
            if not g:
                continue
            f = 0.5 if (g in MAIN and osm in oneway) else 1.0
            km[scen][sid][f"{g}_{m}"] += ln * f / 1000
            if g in MAIN and osm in oneway:
                km[scen][sid][f"divided_{m}"] += ln / 1000
for scen in km:
    for sid in km[scen]:
        for m in (M6, M12):
            km[scen][sid][f"roads_{m}"] = sum(km[scen][sid][f"{k}_{m}"] for k in ROADS)

# ---------------------------------------------------------------- 4. station statistics
ents = defaultdict(int)
for sid, v in arcpy.da.SearchCursor(C.fc("entrances_scope"), ["station_id", "verified"]):
    if v != "N":
        ents[sid] += 1
stations = {s: n for s, n in arcpy.da.SearchCursor(C.fc("stations_scope"), ["station_id", "station_name"])}

rows = []
for sid, name in stations.items():
    p = km[B].get(sid)
    if not p:
        print(f"{sid}: no reached roads - check 06_solve_log.csv")
        continue
    row = dict(station_id=sid, station_name=name, entrances=ents.get(sid, 0))
    for m in (M6, M12):
        row[f"roads_{m}min_km"] = round(p[f"roads_{m}"], 2)
        for k in ROADS:
            row[f"{k}_{m}min_km"] = round(p[f"{k}_{m}"], 2)
        row[f"footpaths_{m}min_km"] = round(p[f"footpath_{m}"], 2)
        row[f"sidewalks_{m}min_km"] = round(p[f"sidewalk_{m}"], 2)
        row[f"divided_road_lines_{m}min_km"] = round(p[f"divided_{m}"], 2)
    for scen, key in (("conditional", "gain_conditional_roads_km"), ("all", "gain_unverified_roads_km")):
        q = km[scen].get(sid)
        row[key] = round(max(0.0, q[f"roads_{M12}"] - p[f"roads_{M12}"]), 2) if q else None
    rows.append(row)

# ---------------------------------------------------------------- 5. all stations combined (each road counted once)
def combined_km(where):
    l2 = arcpy.management.MakeFeatureLayer(C.fc("iso_lines"), "comb", where)
    out = os.path.join(TMP, "comb_diss")
    arcpy.analysis.PairwiseDissolve(l2, out, ["osm_id", "road_class"])
    arcpy.management.Delete("comb")
    return sum(ln * (0.5 if (GROUP.get(rc) in MAIN and osm in oneway) else 1.0)
               for osm, rc, ln in arcpy.da.SearchCursor(out, ["osm_id", "road_class", "SHAPE@LENGTH"])) / 1000


road_in = "road_class IN ('" + "','".join(ROAD_CLASSES) + "')"
comb6 = combined_km(f"scenario = '{B}' AND minutes = {M6} AND {road_in}")
comb12 = combined_km(f"scenario = '{B}' AND {road_in}")

path = os.path.join(C.QA, "07_station_stats.csv")
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
if arcpy.Exists(C.fc("station_stats")):
    arcpy.management.Delete(C.fc("station_stats"))
arcpy.conversion.ExportTable(path, C.fc("station_stats"))

print(f"{'station':28} roads 6-min  12-min   footpaths 6-min  12-min   +if FOBs open  +if unverified open")
for r in rows:
    print(f"  {r['station_name'][:26]:26} {r[f'roads_{M6}min_km']:8.1f} {r[f'roads_{M12}min_km']:7.1f}   "
          f"{r[f'footpaths_{M6}min_km']:12.1f} {r[f'footpaths_{M12}min_km']:7.1f}   "
          f"{r['gain_conditional_roads_km'] or 0:10.1f} {r['gain_unverified_roads_km'] or 0:14.1f}")
print(f"All stations combined, each road counted once: {comb6:.1f} km within 6 min, {comb12:.1f} km within 12 min")
json.dump(dict(roads_6min_km=round(comb6, 1), roads_12min_km=round(comb12, 1)),
          open(os.path.join(C.QA, "07_combined.json"), "w"), indent=1)
print("Saved", path)
print("NEXT: run 08_export_web.py")
