"""STEP 6 - 6-minute and 12-minute walking isochrones for every station, from its verified entrances.

Walking time is converted to network distance with the policy speed (config.WALK_SPEED_KMH = 5 km/h):
6 min = 500 m, 12 min = 1000 m. The network cost is length, so this is exact, not an approximation.
Each station is solved on its own, from all its entrances together (an entrance marked verified = 'N' is skipped),
so neighbouring stations' isochrones may overlap; zones are combined in step 7.

Run in: Python Command Prompt:  propy C:\\BECC_TOD\\scripts\\06_service_areas.py
Needs: Network Analyst. Run 05 first and resolve its problems.
Outputs (BECC_TOD.gdb):
    iso_polygons   one polygon per station x scenario x break (disks: 0-6 min and 0-12 min)
    iso_lines      reachable street lines, with the band (6 or 12 min) they fall in
    corridor_buffers (only if RUN_CORRIDOR_CHECK)
    outputs\\qa\\06_solve_log.csv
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
arcpy.CheckOutExtension("Network")
SR = arcpy.SpatialReference(C.UTM_WKID)
TMP = arcpy.env.scratchGDB
ENT = C.fc("entrances_scope")

POLY, LINES = C.fc("iso_polygons"), C.fc("iso_lines")
for path, geom, extra in [(POLY, "POLYGON", [("area_km2", "DOUBLE", None), ("entrances_used", "SHORT", None),
                                             ("entrances_unverified", "SHORT", None)]),
                          (LINES, "POLYLINE", [("length_m", "DOUBLE", None), ("road_class", "TEXT", 30),
                                               ("name", "TEXT", 120), ("osm_id", "TEXT", 15)])]:
    if arcpy.Exists(path):
        arcpy.management.Delete(path)
    arcpy.management.CreateFeatureclass(C.GDB, os.path.basename(path), geom, spatial_reference=SR)
    for n, t, L in [("station_id", "TEXT", 12), ("station_name", "TEXT", 80), ("scenario", "TEXT", 20),
                    ("speed_kmh", "DOUBLE", None), ("minutes", "SHORT", None), ("cutoff_m", "DOUBLE", None)] + extra:
        arcpy.management.AddField(path, n, t, field_length=L)

runs = [(s, C.WALK_SPEED_KMH) for s in C.SCENARIOS]
if C.RUN_SLOW_WALK_TEST:
    runs.append((C.BASE_SCENARIO, C.SLOW_WALK_KMH))
stations = [r for r in arcpy.da.SearchCursor(C.fc("stations_scope"), ["station_id", "station_name"])]
log = []
reach = {}
snaps = []
printed_fields = False
UNIT_M = {"meters": 1.0, "kilometers": 1000.0, "miles": 1609.344, "feet": 0.3048, "yards": 0.9144,
          "nauticalmiles": 1852.0, "decimeters": 0.1, "centimeters": 0.01, "millimeters": 0.001, "inches": 0.0254}


# road classes (step 3) grouped for reporting: roads by type (centreline km) and footpaths / paths separately
GROUP = {"Arterial": "arterial", "Sub-arterial": "sub_arterial", "Collector": "collector", "Local": "local",
         "Service road": "service", "Track": "service", "Pedestrian street": "footpath", "Footway": "footpath",
         "Path": "footpath", "Steps": "footpath", "Cycleway": "footpath", "Indoor corridor": "footpath",
         "Sidewalk": "sidewalk"}
ROADS = ("arterial", "sub_arterial", "collector", "local", "service")
KEYS = ROADS + ("footpath", "sidewalk")


def union_km(intervals, edges):
    """km reached by group, counting each stretch once even if several entrances reach it."""
    out = dict.fromkeys(KEYS, 0.0)
    for soid, lst in intervals.items():
        lst = sorted(lst)
        cs, ce, covered = None, None, 0.0
        for a, b in lst:
            if ce is None or a > ce:
                if ce is not None:
                    covered += ce - cs
                cs, ce = a, b
            else:
                ce = max(ce, b)
        if ce is not None:
            covered += ce - cs
        e = edges.get(soid, (0, "", "", "", ""))
        g = GROUP.get(e[3])
        if g:
            out[g] += covered * e[0] / 1000
    out["roads"] = sum(out[k] for k in ROADS)
    return out


for scen, speed in runs:
    nd = C.network_path(scen)
    lyr_name = f"nd_{scen}_{int(speed)}"
    arcpy.nax.MakeNetworkDatasetLayer(nd, lyr_name)
    mode = arcpy.nax.GetTravelModes(lyr_name)[C.TRAVEL_MODE]
    imp_units = "unknown"
    try:
        for att in arcpy.Describe(nd).attributes:
            if att.name == mode.impedance:
                imp_units = str(att.units)
    except Exception:
        pass
    to_m = UNIT_M.get(imp_units.lower().replace(" ", ""))
    edges = {oid: (ln, osm, st, rc, nm) for oid, ln, osm, st, rc, nm in
             arcpy.da.SearchCursor(C.net_lines(scen), ["OID@", "SHAPE@LENGTH", "osm_id", "status", "road_class", "name"])}
    breaks = [(m, C.minutes_to_metres(m, speed)) for m, _ in C.BREAKS]
    label = scen if speed == C.WALK_SPEED_KMH else f"{scen}_{speed:g}kmh"
    print(f"== {label}: breaks {breaks}; network cost '{mode.impedance}' in {imp_units}")
    for sid, sname in stations:
        where = f"station_id = '{sid}' AND (verified IS NULL OR verified <> 'N')"
        fac = arcpy.management.MakeFeatureLayer(ENT, "fac", where)
        n_fac = int(arcpy.management.GetCount(fac)[0])
        n_unv = len([1 for v, in arcpy.da.SearchCursor(fac, ["verified"]) if v != "Y"])
        if n_fac == 0:
            log.append(dict(scenario=label, station_id=sid, status="no usable entrance", located=0, entrances=0))
            arcpy.management.Delete("fac")
            continue
        sa = arcpy.nax.ServiceArea(lyr_name)
        sa.travelMode = mode
        sa.distanceUnits = arcpy.nax.DistanceUnits.Meters
        sa.defaultImpedanceCutoffs = [c for _, c in breaks]
        sa.travelDirection = arcpy.nax.TravelDirection.ToFacility          # walking TO the station
        sa.outputType = arcpy.nax.ServiceAreaOutputType.PolygonsAndLines
        sa.geometryAtCutoff = arcpy.nax.ServiceAreaPolygonCutoffGeometry.Disks
        sa.geometryAtOverlap = arcpy.nax.ServiceAreaOverlapGeometry.Dissolve   # one shape per station, all entrances
        sa.polygonDetail = arcpy.nax.ServiceAreaPolygonDetail.High
        sa.polygonBufferDistance = C.POLYGON_TRIM_M
        sa.polygonBufferDistanceUnits = arcpy.nax.DistanceUnits.Meters
        sa.searchTolerance = C.SEARCH_TOLERANCE_M
        sa.searchToleranceUnits = arcpy.nax.DistanceUnits.Meters
        # start every scenario from the same place: the nearest PUBLIC link on the main network (main_piece set in
        # step 4). Scenarios then differ only in what can be walked through, so extra links can only add reach.
        sa.searchQuery = [["walk_lines", "main_piece = 1 AND status = 'Public'"]]
        fm = sa.fieldMappings(arcpy.nax.ServiceAreaInputDataType.Facilities)
        fm["Name"].mappedFieldName = "entrance_id"
        sa.load(arcpy.nax.ServiceAreaInputDataType.Facilities, "fac", fm, False)   # layer name: load() rejects a Result object
        res = sa.solve()
        arcpy.management.Delete("fac")
        located = [n for n, st in res.searchCursor(arcpy.nax.ServiceAreaOutputDataType.Facilities, ["Name", "Status"])
                   if st == 0]
        msgs = "; ".join(m[-1] for m in res.solverMessages(arcpy.nax.MessageSeverity.Warning))[:300]
        log.append(dict(scenario=label, station_id=sid, status="ok" if res.solveSucceeded else "FAILED",
                        located=len(located), entrances=n_fac, warnings=msgs))
        if not res.solveSucceeded:
            print(f"  {sid}: FAILED {msgs}")
            continue
        tf = os.path.join(TMP, "sa_fac")
        res.export(arcpy.nax.ServiceAreaOutputDataType.Facilities, tf)
        ff = [f.name for f in arcpy.ListFields(tf)]
        dfield = next((f for f in ff if f.lower().startswith("distancetonetwork")), None)
        for row in arcpy.da.SearchCursor(tf, ["Name", "Status", "SourceOID"] + ([dfield] if dfield else [])):
            e = edges.get(row[2], (None, "", "", "", ""))
            snaps.append(dict(scenario=label, station_id=sid, entrance_id=row[0], located="yes" if row[1] == 0 else "no",
                              snapped_osm_id=e[1], snapped_status=e[2],
                              snap_dist_m=round(row[3], 1) if dfield and row[3] is not None else ""))
        tp, tl = os.path.join(TMP, "sa_poly"), os.path.join(TMP, "sa_line")
        res.export(arcpy.nax.ServiceAreaOutputDataType.Polygons, tp)
        res.export(arcpy.nax.ServiceAreaOutputDataType.Lines, tl)
        with arcpy.da.InsertCursor(POLY, ["station_id", "station_name", "scenario", "speed_kmh", "minutes", "cutoff_m",
                                          "area_km2", "entrances_used", "entrances_unverified", "SHAPE@"]) as ins:
            for tb, g in arcpy.da.SearchCursor(tp, ["ToBreak", "SHAPE@"]):
                m = [mm for mm, c in breaks if abs(c - tb) < 0.5][0]
                ins.insertRow([sid, sname, label, speed, m, tb, round(g.area / 1e6, 4), len(located), n_unv, g])
        # cumulative distance field of the impedance (Length); other ToCumul_ fields can be empty
        cums = [f.name for f in arcpy.ListFields(tl) if f.name.startswith("ToCumul_")]
        # pick a distance field and read its unit from the name (e.g. ToCumul_Kilometers -> x1000)
        dist_f = [f for f in cums if f.split("_", 1)[1].lower() in UNIT_M]
        cum = next((f for f in cums if f.lower() == f"tocumul_{str(mode.impedance).lower()}"),
                   dist_f[0] if dist_f else cums[0])
        field_unit = UNIT_M.get(cum.split("_", 1)[1].lower())
        n_skip = 0
        fcum = cum.replace("ToCumul_", "FromCumul_")
        flds_l = [f.name for f in arcpy.ListFields(tl)]
        rows_l = [(max(v for v in (a, b) if v is not None) if (a is not None or b is not None) else None, so, fp, tp_, g)
                  for a, b, so, fp, tp_, g in arcpy.da.SearchCursor(
                      tl, [cum, fcum if fcum in flds_l else cum, "SourceOID", "FromPosition", "ToPosition", "SHAPE@"])]
        f_m = field_unit if field_unit is not None else to_m
        if f_m is None:                      # units unknown: infer from the largest value reached
            mx = max([r[0] for r in rows_l if r[0] is not None], default=0)
            f_m = 1000.0 if 0 < mx < breaks[-1][1] / 100 else 1.0
        if not printed_fields:
            vals = [r[0] for r in rows_l if r[0] is not None]
            print(f"    (lines: {len(rows_l)}; cost field {cum} x {f_m:g} = metres; range "
                  f"{min(vals, default=0) * f_m:.0f}-{max(vals, default=0) * f_m:.0f} m)")
            printed_fields = True
        iv = {mm: defaultdict(list) for mm, _ in breaks}
        with arcpy.da.InsertCursor(LINES, ["station_id", "station_name", "scenario", "speed_kmh", "minutes", "cutoff_m",
                                           "length_m", "road_class", "name", "osm_id", "SHAPE@"]) as ins:
            for tc, soid, fp, tpos, g in rows_l:
                if tc is None:
                    n_skip += 1
                    continue
                tcm = tc * f_m
                m, c = next(((mm, cc) for mm, cc in breaks if tcm <= cc + 0.5), breaks[-1])
                e = edges.get(soid, (0, "", "", "", ""))
                ins.insertRow([sid, sname, label, speed, m, c, round(g.length, 1), e[3], (e[4] or "")[:120], e[1], g])
                if fp is not None and tpos is not None:
                    iv[m][soid].append((min(fp, tpos), max(fp, tpos)))
        if n_skip:
            print(f"    {sid}: {n_skip} street lines had no distance in {cum} (fields: {cums})")
        km6 = union_km(iv[C.CORE_MIN], edges)
        both = defaultdict(list)
        for mm in iv:
            for k, v in iv[mm].items():
                both[k] += v
        km12 = union_km(both, edges)
        areas = {mm: a for mm, a in arcpy.da.SearchCursor(POLY, ["minutes", "area_km2"],
                                                           f"station_id = '{sid}' AND scenario = '{label}'")}
        reach[(label, sid)] = (km6, km12)
        print(f"  {sid:6} {sname:28} entrances {len(located)}/{n_fac}  roads 6-min {km6['roads']:5.1f} km, "
              f"12-min {km12['roads']:5.1f} km | footpaths and paths 6-min {km6['footpath']:4.1f} km, 12-min {km12['footpath']:4.1f} km")

# ---- check: adding links (public -> conditional -> all) can only add reach
print("Reach check (public -> conditional -> all):")
problems = 0
for sid, sname in stations:
    seq = [reach.get((sc, sid)) for sc in C.SCENARIOS]
    if None in seq:
        continue
    for (a_prev, b_prev), (a_next, b_next) in zip(zip(C.SCENARIOS, seq), list(zip(C.SCENARIOS, seq))[1:]):
        for i, what in ((0, "6-min"), (1, "12-min")):
            prev = b_prev[i]["roads"] + b_prev[i]["footpath"]
            nxt = b_next[i]["roads"] + b_next[i]["footpath"]
            if nxt < prev - 0.05:
                problems += 1
                print(f"  REACH DROP {sid} {what} km: {a_prev} {prev:.2f} -> {a_next} {nxt:.2f}")
print("  km reached never drops" if problems == 0 else f"  {problems} reach drops: send these to Claude")

if C.RUN_CORRIDOR_CHECK:   # Annexure p. i: Distance from Corridor approach, for comparison only
    lines = arcpy.management.MakeFeatureLayer(C.fc("metro_lines"), "ml")
    arcpy.management.SelectLayerByLocation(lines, "INTERSECT", C.fc("study_area"))
    clip = os.path.join(TMP, "ml_clip")
    arcpy.analysis.PairwiseClip(lines, C.fc("study_area"), clip)
    arcpy.analysis.MultipleRingBuffer(clip, C.fc("corridor_buffers"), [500, 1000], "Meters", "corridor_m", "ALL", "FULL")
    print("corridor_buffers written (comparison only, not a TOD zone)")

path = os.path.join(C.QA, "06_solve_log.csv")
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["scenario", "station_id", "status", "located", "entrances", "warnings"])
    w.writeheader()
    w.writerows(log)
print("Saved", path)
path = os.path.join(C.QA, "06_reach.csv")          # read by step 7
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["scenario", "station_id"] + [f"{k}_{m}min_km" for m in (C.CORE_MIN, C.STANDARD_MIN) for k in ("roads",) + KEYS])
    for (lab, sid), (k6, k12) in sorted(reach.items()):
        w.writerow([lab, sid] + [round(d[k], 3) for d in (k6, k12) for k in ("roads",) + KEYS])
print("Saved", path)
path = os.path.join(C.QA, "06_entrance_snaps.csv")
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["scenario", "station_id", "entrance_id", "located", "snapped_osm_id",
                                      "snapped_status", "snap_dist_m"])
    w.writeheader()
    w.writerows(snaps)
print("Saved", path)
print("NEXT: inspect iso_polygons over imagery (docs\\RUN_STEPS.md, step 6), then run 07_tod_zones.py")
