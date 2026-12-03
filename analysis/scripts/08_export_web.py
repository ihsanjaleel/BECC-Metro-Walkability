"""STEP 8 - export checked results to GeoJSON (WGS84) for the web viewer.

Run only after the isochrones and zones have been reviewed and approved.
Run in: Python Command Prompt:  propy C:\\BECC_TOD\\scripts\\08_export_web.py
Outputs: outputs\\web\\*.geojson, station_stats.csv, manifest.json (parameters, data dates, sources)
"""
import arcpy, os, json, shutil, time
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

arcpy.env.overwriteOutput = True
TMP = arcpy.env.scratchGDB

# station layer with its statistics joined
st = os.path.join(TMP, "stations_web")
arcpy.management.CopyFeatures(C.fc("stations_scope"), st)
stat_fields = [f.name for f in arcpy.ListFields(C.fc("station_stats"))
               if f.name not in ("station_id", "station_name") and f.type not in ("OID", "Geometry")]
arcpy.management.JoinField(st, "station_id", C.fc("station_stats"), "station_id", stat_fields)

links = os.path.join(TMP, "links_web")
arcpy.analysis.Select(C.fc("walk_links"), links, "status IN ('Conditional','Uncertain','Excluded')")
links_lyr = arcpy.management.MakeFeatureLayer(links, "links_lyr")
arcpy.management.SelectLayerByLocation(links_lyr, "WITHIN_A_DISTANCE", C.fc("entrances_scope"),
                                       f"{C.minutes_to_metres(C.STANDARD_MIN) + 300:.0f} Meters")
links_near = os.path.join(TMP, "links_near")
arcpy.management.CopyFeatures(links_lyr, links_near)
ml = os.path.join(TMP, "lines_web")
view = os.path.join(TMP, "view_area")
arcpy.analysis.PairwiseBuffer(C.fc("study_area"), view, "3000 Meters")
arcpy.analysis.PairwiseClip(C.fc("metro_lines"), view, ml)

LAYERS = {
    "becc_boundary": C.fc("becc_boundary"),
    "becc_wards": C.fc("becc_wards"),
    "metro_lines": ml,
    "stations": st,
    "entrances": C.fc("entrances_scope"),
    "reached_roads": C.fc("reached_roads"),              # roads and paths within 6 / 12 min, per station
    "links_to_verify": links_near,                       # Conditional / Uncertain / Excluded links near stations
}
for name, src in LAYERS.items():
    out = os.path.join(C.WEB, name + ".geojson")
    arcpy.conversion.FeaturesToJSON(src, out, geoJSON="GEOJSON", outputToWGS84="WGS84")
    print(f"{name:26} {arcpy.management.GetCount(src)[0]:>6} features  {os.path.getsize(out) / 1e6:.2f} MB")
shutil.copy(os.path.join(C.QA, "07_station_stats.csv"), os.path.join(C.WEB, "station_stats.csv"))


osm = json.load(open(os.path.join(C.RAW, "osm_meta.json")))
manifest = dict(
    exported=time.strftime("%Y-%m-%d %H:%M"),
    policy="Bengaluru TOD Policy, DULT (GO No. UDD 127 PRJ 2022, 17-11-2022)",
    walk_speed_kmh=C.WALK_SPEED_KMH, core_minutes=C.CORE_MIN, standard_minutes=C.STANDARD_MIN,
    breaks_m=[c for _, c in C.BREAKS], network_scenario=C.BASE_SCENARIO,
    combined=json.load(open(os.path.join(C.QA, "07_combined.json"))),
    status_note="Roads within a 6- and 12-minute walk (TOD Policy walking times) on the public network; roads as a proxy for footpaths.",
    sources=dict(boundary="GBA final ward delimitation, 369 wards (19 Nov 2025): 50 BECC wards dissolved",
                 stations="BMRCL GTFS (unofficial, Vonter/bmrcl-gtfs, OSM-based), Aug 2026; entrances verified as marked",
                 network=f"{osm['source']}, data as of {osm['osm_timestamp']}"))
json.dump(manifest, open(os.path.join(C.WEB, "manifest.json"), "w"), indent=1)
print("Saved to", C.WEB)
