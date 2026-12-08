"""Clean up the ArcGIS side of the BECC walkability analysis, keeping only what the current scripts produce.
Run in the ArcGIS Pro Python window, with the project open:

    exec(open(r"C:\\BECC_TOD\\scripts\\cleanup_gis.py", encoding="utf-8").read())

1. Removes every layer and table from the ACTIVE map (basemaps are kept).
2. Deletes from BECC_TOD.gdb every feature class, table and dataset that steps 1-8 do not produce now
   (zone and street-block trials, partial network builds, temporary copies), empties the scratch geodatabase
   and compacts BECC_TOD.gdb.
3. Adds a clean set of layers, bottom to top: BECC wards, BECC boundary, walk links by status (off; for checking),
   roads within a 6- and 12-minute walk (dark blue / neon blue, as in the viewer), Purple Line, entrances, stations.
networks\\ (the three walking networks) and data\\ and outputs\\ are not touched.
"""
import arcpy, os
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

# everything steps 1-8 write to BECC_TOD.gdb; anything else is an earlier version
KEEP = {"becc_wards", "becc_boundary", "becc_boundary_line", "stations_all", "entrances_all", "stations_scope",
        "entrances_scope", "metro_lines", "study_area", "walk_links", "railway_lines", "land_areas", "osm_points",
        "qa_components", "qa_entrances", "qa_gaps", "qa_rail_crossings", "iso_lines", "reached_roads", "station_stats"}

aprx = arcpy.mp.ArcGISProject("CURRENT")
m = aprx.activeMap or aprx.listMaps()[0]
print("Map:", m.name)

# ---------------------------------------------------------------- 1. empty the map (keep basemaps)
n = 0
for lyr in m.listLayers():
    if lyr.isBasemapLayer or lyr.longName.split("\\")[0] != lyr.name:   # top-level, non-basemap layers only
        continue
    m.removeLayer(lyr)
    n += 1
for t in m.listTables():
    m.removeTable(t)
    n += 1
print(f"Removed {n} layers / tables from the map")

# ---------------------------------------------------------------- 2. delete everything the current steps do not produce
arcpy.env.workspace = C.GDB
gone = []
for ds in arcpy.ListDatasets() or []:                 # feature datasets and network datasets (old Net_* builds)
    arcpy.management.Delete(os.path.join(C.GDB, ds))
    gone.append(ds)
for name in (arcpy.ListFeatureClasses() or []) + (arcpy.ListTables() or []):
    if name.lower() not in KEEP:
        arcpy.management.Delete(os.path.join(C.GDB, name))
        gone.append(name)
print("Deleted from BECC_TOD.gdb:", ", ".join(gone) if gone else "nothing")
missing = sorted(k for k in KEEP if not arcpy.Exists(C.fc(k)))
if missing:
    print("Not found (made by a step not run since):", ", ".join(missing))
scratch = arcpy.env.scratchGDB
arcpy.env.workspace = scratch
n = 0
for name in (arcpy.ListFeatureClasses() or []) + (arcpy.ListTables() or []) + (arcpy.ListDatasets() or []):
    arcpy.management.Delete(os.path.join(scratch, name))
    n += 1
print(f"Emptied the scratch geodatabase ({n} items)")
arcpy.env.workspace = None
arcpy.management.Compact(C.GDB)
print("Compacted BECC_TOD.gdb")


# ---------------------------------------------------------------- 3. add a clean set of layers
def rgb(h, a=100):
    h = h.lstrip("#")
    return {"RGB": [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a]}


def add(name, visible=True):
    p = C.fc(name)
    if not arcpy.Exists(p):
        print("  missing", name, "- run the steps that create it")
        return None
    lyr = m.addDataFromPath(p)
    lyr.visible = visible
    return lyr


def simple(lyr, color=None, outline=None, width=None, outline_width=None, size=None):
    try:
        sym = lyr.symbology
        s = sym.renderer.symbol
        if color is not None:
            s.color = color
        if outline is not None:
            s.outlineColor = outline
        if width is not None:
            s.width = width                    # line symbols
        if outline_width is not None:
            s.outlineWidth = outline_width     # polygon symbols
        if size is not None:
            s.size = size                      # point symbols
        lyr.symbology = sym
    except Exception as e:
        print("  (symbology not set for", lyr.name, ":", str(e)[:80], ")")


def unique(lyr, field, colors, widths=None):
    try:
        sym = lyr.symbology
        sym.updateRenderer("UniqueValueRenderer")
        sym.renderer.fields = [field]
        for grp in sym.renderer.groups:
            for itm in grp.items:
                v = str(itm.values[0][0])
                if v in colors:
                    itm.symbol.color = rgb(colors[v])
                    if widths and v in widths:
                        itm.symbol.width = widths[v]
        lyr.symbology = sym
    except Exception as e:
        print("  (symbology not set for", lyr.name, ":", str(e)[:80], ")")


w = add("becc_wards")
if w:
    w.name = "BECC wards"
    simple(w, color=rgb("#FFFFFF", 0), outline=rgb("#8C8C8C"))
b = add("becc_boundary")
if b:
    b.name = "BECC boundary"
    simple(b, color=rgb("#FFFFFF", 0), outline=rgb("#0E0F0F"), outline_width=2)
lk = add("walk_links", visible=False)
if lk:
    lk.name = "Walk links by status (for checking)"
    unique(lk, "status", {"Public": "#9C9C9C", "Conditional": "#F6A424", "Uncertain": "#7B3FA0", "Excluded": "#9A1B44"})
rr = add("reached_roads")
if rr:
    rr.name = "Roads within a 6- and 12-minute walk"
    unique(rr, "band", {"0-6 min": "#1F3E96", "6-12 min": "#2ACAD9"}, {"0-6 min": 3, "6-12 min": 2})
ml = add("metro_lines")
if ml:
    ml.name = "Purple Line"
    simple(ml, color=rgb("#8C2877"), width=3)
en = add("entrances_scope")
if en:
    en.name = "Station entrances"
    simple(en, color=rgb("#0E0F0F"), size=5)
st = add("stations_scope")
if st:
    st.name = "Metro stations"
    simple(st, color=rgb("#8C2877"), outline=rgb("#FFFFFF"), size=10)
    try:
        st.showLabels = True
        for lc in st.listLabelClasses():
            lc.expression = "$feature.station_name"
            lc.visible = True
    except Exception:
        pass
print("Map ready. Save the project (Ctrl + S) to keep this layer set.")
