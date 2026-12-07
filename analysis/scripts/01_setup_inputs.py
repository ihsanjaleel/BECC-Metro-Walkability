"""STEP 1 - geodatabase, BECC boundary, stations and entrances in scope, study area.

Run in: ArcGIS Pro > Analysis > Python > Python Command Prompt:
    propy C:\\BECC_TOD\\scripts\\01_setup_inputs.py
Needs: ArcGIS Pro 3.x (2023), no extensions. Does not write to C:\\MetroWalk.

Outputs (BECC_TOD.gdb):
    becc_wards, becc_boundary, becc_boundary_line
    stations_all, entrances_all            all stations / entrances from MetroWalk inputs
    stations_scope, entrances_scope        stations in scope and their entrances (entrances get verification fields)
    metro_lines, study_area
    data\\raw\\study_bbox.json              bounding box for the OSM download (step 2)
    outputs\\qa\\01_station_scope.csv
"""
import arcpy, os, csv, json
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

arcpy.env.overwriteOutput = True
UTM = arcpy.SpatialReference(C.UTM_WKID)
WGS = arcpy.SpatialReference(C.WGS_WKID)

# ---- geodatabase
if not arcpy.Exists(C.GDB):
    arcpy.management.CreateFileGDB(os.path.dirname(C.GDB), os.path.basename(C.GDB))


def from_geojson(src, out, geom):
    tmp = out + "_wgs"
    arcpy.conversion.JSONToFeatures(src, tmp, geom)
    arcpy.management.Project(tmp, out, UTM)
    arcpy.management.Delete(tmp)


# ---- BECC wards and boundary (50 wards, GBA final delimitation, 19 Nov 2025)
from_geojson(C.BECC_WARDS_GEOJSON, C.fc("becc_wards"), "POLYGON")
arcpy.management.Dissolve(C.fc("becc_wards"), C.fc("becc_boundary"))
arcpy.management.PolygonToLine(C.fc("becc_boundary"), C.fc("becc_boundary_line"))
n_wards = int(arcpy.management.GetCount(C.fc("becc_wards"))[0])
area = sum(r[0] for r in arcpy.da.SearchCursor(C.fc("becc_boundary"), ["SHAPE@AREA"])) / 1e6
print(f"BECC: {n_wards} wards, {area:.2f} sq km")
assert n_wards == 50, "Expected 50 BECC wards (final notification). Check becc_wards.geojson."

# ---- stations and entrances (MetroWalk inputs, read only)
for csv_path, out in [(C.STATIONS_CSV, "stations_all"), (C.ENTRANCES_CSV, "entrances_all")]:
    tmp = C.fc(out + "_wgs")
    arcpy.management.XYTableToPoint(csv_path, tmp, "longitude", "latitude", coordinate_system=WGS)
    arcpy.management.Project(tmp, C.fc(out), UTM)
    arcpy.management.Delete(tmp)
    print(out, arcpy.management.GetCount(C.fc(out))[0])

# entrances missing from the MetroWalk list (config.EXTRA_ENTRANCES): estimated positions, to verify on site
extra = getattr(C, "EXTRA_ENTRANCES", [])
if extra:
    flds = ["station_id", "station_name", "entrance_id", "entrance_name", "latitude", "longitude", "origin_type", "source"]
    have = {f.name for f in arcpy.ListFields(C.fc("entrances_all"))}
    for f in flds:
        if f not in have:
            arcpy.management.AddField(C.fc("entrances_all"), f, "DOUBLE" if f in ("latitude", "longitude") else "TEXT",
                                      field_length=None if f in ("latitude", "longitude") else 255)
    lens = {f.name: f.length for f in arcpy.ListFields(C.fc("entrances_all")) if f.type == "String"}
    with arcpy.da.InsertCursor(C.fc("entrances_all"), flds + ["SHAPE@"]) as ins:
        for e in extra:
            pt = arcpy.PointGeometry(arcpy.Point(e["longitude"], e["latitude"]), WGS).projectAs(UTM)
            ins.insertRow([str(e[f])[:lens[f]] if f in lens else e[f] for f in flds] + [pt])
    print("Entrances added from config.EXTRA_ENTRANCES:", [e["entrance_id"] for e in extra])

from_geojson(C.METRO_LINES_GEOJSON, C.fc("metro_lines"), "POLYLINE")

# ---- which stations are in scope
boundary = [r[0] for r in arcpy.da.SearchCursor(C.fc("becc_boundary"), ["SHAPE@"])][0]
edge = boundary.boundary()
stations = {r[0]: dict(name=r[1], line=r[2], geom=r[3]) for r in
            arcpy.da.SearchCursor(C.fc("stations_all"), ["station_id", "station_name", "line", "SHAPE@"])}
ents = {}
for eid, sid, g in arcpy.da.SearchCursor(C.fc("entrances_all"), ["entrance_id", "station_id", "SHAPE@"]):
    ents.setdefault(sid, []).append((eid, g))

scope, report = [], []
for sid, s in stations.items():
    inside = boundary.contains(s["geom"])
    d_edge = s["geom"].distanceTo(edge)
    e_list = ents.get(sid, [])
    e_dist = min([g.distanceTo(boundary) for _, g in e_list], default=s["geom"].distanceTo(boundary))
    if inside:
        reason = "Station inside BECC"
    elif e_dist <= C.INCLUDE_OUTSIDE_STATION_M:
        reason = f"Outside BECC; entrance within {C.INCLUDE_OUTSIDE_STATION_M:.0f} m of boundary, so its 12-min zone may reach BECC"
    else:
        reason = ""
    if reason:
        scope.append(sid)
    if inside or e_dist <= 3000:
        report.append(dict(station_id=sid, station_name=s["name"], line=s["line"], in_becc="Y" if inside else "N",
                           dist_station_to_becc_edge_m=round(d_edge), nearest_entrance_to_becc_m=round(e_dist),
                           entrances=len(e_list), in_scope="Y" if reason else "N", reason=reason or
                           "Outside BECC; network distance to BECC exceeds 1000 m, so its zones cannot reach BECC"))

# keep your entrance checks if this step is run again
kept = {}
if arcpy.Exists(C.fc("entrances_scope")) and "verified" in [f.name for f in arcpy.ListFields(C.fc("entrances_scope"))]:
    for eid, g, v, a, n in arcpy.da.SearchCursor(C.fc("entrances_scope"),
                                                  ["entrance_id", "SHAPE@", "verified", "access_type", "verify_note"]):
        if v or a or n:
            kept[eid] = (g, v, a, n)

ids = "('" + "','".join(scope) + "')"
arcpy.analysis.Select(C.fc("stations_all"), C.fc("stations_scope"), f"station_id IN {ids}")
arcpy.analysis.Select(C.fc("entrances_all"), C.fc("entrances_scope"), f"station_id IN {ids}")
for fld, length in [("in_becc", 1), ("verified", 1), ("access_type", 30), ("verify_note", 200)]:
    arcpy.management.AddField(C.fc("entrances_scope"), fld, "TEXT", field_length=length)
for fld, ftype in [("in_becc", "TEXT"), ("dist_edge_m", "DOUBLE")]:
    arcpy.management.AddField(C.fc("stations_scope"), fld, ftype)
with arcpy.da.UpdateCursor(C.fc("stations_scope"), ["SHAPE@", "in_becc", "dist_edge_m"]) as cur:
    for g, _, _ in cur:
        cur.updateRow([g, "Y" if boundary.contains(g) else "N", round(g.distanceTo(edge))])
with arcpy.da.UpdateCursor(C.fc("entrances_scope"),
                           ["entrance_id", "SHAPE@", "in_becc", "verified", "access_type", "verify_note"]) as cur:
    for eid, g, _, v, a, n in cur:
        if eid in kept:                      # restore your checked position and notes
            g, v, a, n = kept[eid]
        cur.updateRow([eid, g, "Y" if boundary.contains(g) else "N", v, a, n])
print("Entrance checks kept from an earlier run:", len(kept))

out_csv = os.path.join(C.QA, "01_station_scope.csv")
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(report[0].keys()))
    w.writeheader()
    w.writerows(sorted(report, key=lambda r: (r["in_scope"] != "Y", r["line"], r["station_name"])))
print(f"Stations in scope: {len(scope)} -> {sorted(scope)}")
print("Entrances in scope:", arcpy.management.GetCount(C.fc("entrances_scope"))[0])

# ---- study area: street network kept around every entrance in scope (not clipped to BECC)
arcpy.analysis.PairwiseBuffer(C.fc("entrances_scope"), C.fc("study_area"), f"{C.STUDY_BUFFER_M} Meters",
                              dissolve_option="ALL")
ext = arcpy.Describe(C.fc("study_area")).extent.projectAs(WGS)
bbox = dict(south=round(ext.YMin, 5), west=round(ext.XMin, 5), north=round(ext.YMax, 5), east=round(ext.XMax, 5))
json.dump(bbox, open(os.path.join(C.RAW, "study_bbox.json"), "w"), indent=1)
print("Study bbox:", bbox)
print("Saved:", out_csv)
print("NEXT: check 01_station_scope.csv, then run 02_fetch_osm.py")
