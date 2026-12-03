"""STEP 4 - build one walking network per scenario (public / conditional / all).

The network settings are copied from the earlier project's network (MetroWalk.gdb\\Network\\Walk_ND)
as a template, so the 'Walking Distance' travel mode (cost = length in metres) is reused unchanged.
MetroWalk is only read; nothing is written there.

Run in: Python Command Prompt:  propy C:\\BECC_TOD\\scripts\\04_build_networks.py
Needs: Network Analyst extension.
Outputs: C:\\BECC_TOD\\networks\\net_<scenario>.gdb\\Net\\Walk_ND (+ walk_lines), for public / conditional / all.
One geodatabase per scenario, because the template's source name walk_lines can exist only once per geodatabase.

Links are already split at every OSM junction node in step 3, so 'end point' connectivity is correct;
road bridges do not share nodes with roads below them, so they do not connect.
"""
import arcpy, os
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

arcpy.env.overwriteOutput = True
arcpy.CheckOutExtension("Network")
UTM = arcpy.SpatialReference(C.UTM_WKID)

if not os.path.exists(C.TEMPLATE_XML):
    arcpy.na.CreateTemplateFromNetworkDataset(C.TEMPLATE_ND, C.TEMPLATE_XML)
    print("Template saved:", C.TEMPLATE_XML)
xml = open(C.TEMPLATE_XML, encoding="utf-8").read()
if "walk_lines" not in xml:
    raise SystemExit("The template does not use a source called 'walk_lines'. Open walk_nd_template.xml and check "
                     "the edge source name, or build the network by hand (see docs\\RUN_STEPS.md, step 4).")
for word in ("Oneway", "oneway", "Endpoint", "AnyVertex", "Any Vertex", "End Point"):
    if word in xml:
        print(f"  template mentions '{word}' - check this after the build (walking should ignore one-way rules)")

os.makedirs(C.NET_DIR, exist_ok=True)
for scen in C.SCENARIOS:                       # remove the partial build of the first attempt
    old_fd = C.fc(f"Net_{scen}")
    if arcpy.Exists(old_fd):
        arcpy.management.Delete(old_fd)
        print(f"  removed old {old_fd}")

for scen, statuses in C.SCENARIOS.items():
    fd_name = f"net_{scen}"
    gdb = C.net_gdb(scen)
    if arcpy.Exists(gdb):
        arcpy.management.Delete(gdb)
    arcpy.management.CreateFileGDB(C.NET_DIR, os.path.basename(gdb))
    arcpy.management.CreateFeatureDataset(gdb, "Net", UTM)
    fd = os.path.join(gdb, "Net")
    where = "status IN ('" + "','".join(statuses) + "')"
    arcpy.conversion.ExportFeatures(C.fc("walk_links"), C.net_lines(scen), where)
    n = arcpy.management.GetCount(C.net_lines(scen))[0]
    # largest connected piece (end-point connectivity, as in the network); step 6 snaps entrances only to it,
    # so an entrance next to a short stub (e.g. station stairs not joined to the street) is not trapped there
    parent = {}
    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    key = lambda pt: (round(pt.X, 2), round(pt.Y, 2))
    ends = {}
    for oid, g in arcpy.da.SearchCursor(C.net_lines(scen), ["OID@", "SHAPE@"]):
        a, b = key(g.firstPoint), key(g.lastPoint)
        ends[oid] = (a, g.length)
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    clen = {}
    for oid, (a, ln) in ends.items():
        clen[find(a)] = clen.get(find(a), 0) + ln
    big = max(clen, key=clen.get)
    arcpy.management.AddField(C.net_lines(scen), "main_piece", "SHORT")
    with arcpy.da.UpdateCursor(C.net_lines(scen), ["OID@", "main_piece"]) as cur:
        for oid, _ in cur:
            cur.updateRow([oid, 1 if find(ends[oid][0]) == big else 0])
    print(f"  {scen}: largest connected piece {clen[big] / 1000:.1f} km of {sum(clen.values()) / 1000:.1f} km; "
          f"{len(clen) - 1} smaller pieces")
    arcpy.na.CreateNetworkDatasetFromTemplate(C.TEMPLATE_XML, fd)
    arcpy.env.workspace = fd
    nds = arcpy.ListDatasets(feature_type="Network")
    nd = os.path.join(fd, nds[0])
    arcpy.na.BuildNetwork(nd)
    modes = arcpy.nax.GetTravelModes(nd)
    if C.TRAVEL_MODE not in modes:
        raise SystemExit(f"Travel mode '{C.TRAVEL_MODE}' not found in {nd}. Available: {list(modes)}")
    tm = modes[C.TRAVEL_MODE]
    print(f"{fd_name}: {n} links ({', '.join(statuses)}); network {nds[0]}; travel mode '{C.TRAVEL_MODE}': "
          f"impedance={tm.impedance}, restrictions={list(tm.restrictions)}, "
          f"hierarchy={getattr(tm, 'useHierarchy', 'n/a')}")
    if any("one" in r.lower() for r in tm.restrictions):
        print("  WARNING: a one-way restriction is active. All links carry oneway='B', but check the result.")
arcpy.env.workspace = None
print("NEXT: run 05_validate_network.py")
