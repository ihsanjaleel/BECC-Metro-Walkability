"""BECC TOD accessibility analysis - shared settings.

All scripts import this file. Change paths here only.
Policy source: Bengaluru TOD Policy (DULT), approved by GO No. UDD 127 PRJ 2022, 17-11-2022.
Page numbers refer to the printed page numbers of the policy.
"""
import os

# ---------------------------------------------------------------- folders
BASE = r"C:\BECC_TOD"                       # this project (independent of MetroWalk)
METROWALK = r"C:\MetroWalk"                 # earlier project: read only, never written to
GDB = os.path.join(BASE, "BECC_TOD.gdb")
INPUTS = os.path.join(BASE, "data", "inputs")
RAW = os.path.join(BASE, "data", "raw")
QA = os.path.join(BASE, "outputs", "qa")
WEB = os.path.join(BASE, "outputs", "web")

# inputs reused from MetroWalk (read only)
STATIONS_CSV = os.path.join(METROWALK, "inputs", "metro_stations_v2.csv")
ENTRANCES_CSV = os.path.join(METROWALK, "inputs", "metro_station_entrances_v2.csv")
METRO_LINES_GEOJSON = os.path.join(METROWALK, "inputs", "metro_lines.geojson")
TEMPLATE_ND = os.path.join(METROWALK, "MetroWalk.gdb", "Network", "Walk_ND")   # used only as a template
TEMPLATE_XML = os.path.join(BASE, "data", "walk_nd_template.xml")

# inputs prepared for this project (in data\inputs)
BECC_WARDS_GEOJSON = os.path.join(INPUTS, "becc_wards.geojson")
BECC_BOUNDARY_GEOJSON = os.path.join(INPUTS, "becc_boundary.geojson")

# ---------------------------------------------------------------- coordinate systems
UTM_WKID = 32643    # WGS 1984 UTM Zone 43N, metres: all processing
WGS_WKID = 4326     # GeoJSON export only

# ---------------------------------------------------------------- policy parameters
WALK_SPEED_KMH = 5.0    # Ch. 2, footnote 3, p. 2: "Assuming a walk speed of up to 5kmph"
CORE_MIN = 6            # Ch. 2, p. 2: "The area within a 6-minute walk to the station represents the Core TOD Zone"
STANDARD_MIN = 12       # Table 1, p. 3: Standard TOD Zone "6- minute cycling time (or 12 minutes of walking)"


def minutes_to_metres(minutes, speed_kmh=WALK_SPEED_KMH):
    """Network walking distance for a walking time. 5 km/h -> 83.33 m/min: 6 min = 500 m, 12 min = 1000 m."""
    return round(speed_kmh * 1000.0 / 60.0 * minutes, 1)


BREAKS = [(CORE_MIN, minutes_to_metres(CORE_MIN)), (STANDARD_MIN, minutes_to_metres(STANDARD_MIN))]

# optional analysis-only runs (not TOD zones; off by default)
RUN_SLOW_WALK_TEST = False      # same breaks at 4 km/h (older people, people with disabilities)
SLOW_WALK_KMH = 4.0
RUN_CORRIDOR_CHECK = False      # Annexure p. i: Distance from Corridor buffers, 500 m and 1000 m, for comparison only

# ---------------------------------------------------------------- analysis settings (assumptions, see docs\METHOD.md)
SEARCH_TOLERANCE_M = 40         # an entrance further than this from a usable link is reported, not snapped
INCLUDE_OUTSIDE_STATION_M = 1000  # stations outside BECC with an entrance within this of the boundary are included
STUDY_BUFFER_M = 2000           # street network kept around each entrance (12-min limit + room for detours)
TRAVEL_MODE = "Walking Distance"  # travel mode from the MetroWalk network template (cost = length in metres)

# network scenarios: which link statuses each network contains
SCENARIOS = {
    "public": ["Public"],                                   # base result: zones are drawn from this
    "conditional": ["Public", "Conditional"],               # + ticketed FOBs, station premises, permissive links
    "all": ["Public", "Conditional", "Uncertain"],          # + unverified links: shows what verification could change
}
BASE_SCENARIO = "public"

# ---------------------------------------------------------------- OpenStreetMap download
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

for _d in (INPUTS, RAW, QA, WEB):
    os.makedirs(_d, exist_ok=True)


def fc(name, dataset=None):
    """Full path of a feature class in the project geodatabase."""
    return os.path.join(GDB, dataset, name) if dataset else os.path.join(GDB, name)


NET_DIR = os.path.join(BASE, "networks")


def net_gdb(scenario):
    """Each scenario gets its own small geodatabase, because a feature class name (walk_lines,
    fixed by the template) may exist only once per geodatabase."""
    return os.path.join(NET_DIR, f"net_{scenario}.gdb")


def net_lines(scenario):
    """walk_lines feature class of a scenario network."""
    return os.path.join(net_gdb(scenario), "Net", "walk_lines")


def network_path(scenario):
    """Path of the network dataset built in step 4 for a scenario."""
    import arcpy
    fd = os.path.join(net_gdb(scenario), "Net")
    old = arcpy.env.workspace
    arcpy.env.workspace = fd
    nds = arcpy.ListDatasets(feature_type="Network") or []
    arcpy.env.workspace = old
    if not nds:
        raise SystemExit(f"No network dataset in {fd}. Run 04_build_networks.py first.")
    return os.path.join(fd, nds[0])

# ---------------------------------------------------------------- walkways drawn into the network (step 3)
# Connections that OpenStreetMap is missing or has drawn wrongly, checked against satellite imagery.
# Each walkway runs from an existing OSM node to the nearest point of an OSM way; step 3 adds a node there,
# draws the walkway as a public footway and leaves it out of the land-area rules.
DRAWN_WALKWAYS = [
    dict(id="d-JTPM_B",
         station="JTPM",
         from_node=12551629108,          # foot of the Entrance B stairs, Benniganahalli
<<<<<<< Updated upstream
         to_way=473787611,               # Old Madras Road (tagged Outer Ring Road), south carriageway
         note="Benniganahalli Entrance B to the Old Madras Road footpath; OSM led only through ~115 m of "
              "footways east, cutting the entrance off from the streets south of the road "
              "(Esri World Imagery; confirmed by user, 7 Dec 2026)"),
]

=======
         to_node=3800594551,             # Old Madras Road at the Swamy Vivekananda Road junction (Tin Factory bus stop)
         note="Benniganahalli Entrance B across the open forecourt (auto stand) to Old Madras Road at the Swamy "
              "Vivekananda Road junction; Google Street View, Nov 2026; agreed with user, 7 Dec 2026"),
]

# OSM ways taken out of the network because they are drawn wrongly (checked against imagery / Street View)
REMOVED_WAYS = [
    dict(osm_id=1212109888, note="Benniganahalli Entrance B: short footway on a wrongly drawn path east of the entrance"),
]

# road-centreline method: a stair, bridge or path whose end touched only a separately drawn sidewalk is joined to the
# nearest public road centreline within this distance (step 3); nodes listed here are not joined automatically
AUTO_JOIN_MAX_M = 30
NO_AUTO_JOIN_NODES = [12551629108, 12551629112]   # Benniganahalli Entrance B stairs and ramp: d-JTPM_B is used

>>>>>>> Stashed changes
# ---------------------------------------------------------------- entrances missing from the MetroWalk entrance list (step 1)
# Added to entrances_all after the MetroWalk CSV is read; estimated positions are to be checked on site.
EXTRA_ENTRANCES = [
    dict(station_id="MDVP", station_name="Singayyanapalya", entrance_id="MDVP_B",
         entrance_name="Singayyanapalya - Entrance B (estimated)", latitude=12.9965063, longitude=77.6924685,
         origin_type="entrance",
         source="Estimated by BECC_TOD from imagery, 7 Dec 2026: BMRCL lists Entry B towards Maheshwari Nagar "
                "(south of Whitefield Road); placed on the south footpath opposite Entrance A. Unverified."),
]
