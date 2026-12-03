"""STEP 2 - download OpenStreetMap data with full tags (access, foot, bridge, layer, service ...).

Why not reuse MetroWalk.gdb\\Network\\walk_lines: it was built from the Geofabrik 'free' roads layer,
which has no access, foot or service tags. Those tags are needed to keep private, restricted and
ticketed links out of the walking network (lesson from the Yeshwanthpur pilot).

Run in: Python Command Prompt (needs internet):  propy C:\\BECC_TOD\\scripts\\02_fetch_osm.py
Outputs (data\\raw):
    osm_ways.json    all highway and railway ways in the study box, with their nodes
    osm_areas.json   land and premises polygons, gates, level crossings, station entrances
    osm_meta.json    download time and OSM data timestamp (cite this in the viewer)
If every server fails, wait and re-run; the raw files are kept once downloaded.
"""
import json, os, time, urllib.request, urllib.parse
import sys, importlib
SCRIPTS = r"C:\BECC_TOD\scripts"          # lets this run when pasted into the ArcGIS Pro Python window
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import config as C
importlib.reload(C)

bbox = json.load(open(os.path.join(C.RAW, "study_bbox.json")))
B = f'{bbox["south"]},{bbox["west"]},{bbox["north"]},{bbox["east"]}'

Q_WAYS = f"""[out:json][timeout:600];
(
  way["highway"]({B});
  way["railway"~"^(rail|light_rail|subway|narrow_gauge|monorail|construction|platform)$"]({B});
);
out body;
>;
out skel qt;"""

Q_AREAS = f"""[out:json][timeout:600];
(
  way["landuse"~"^(military|railway|industrial|residential|commercial|retail|construction|cemetery|institutional)$"]({B});
  relation["landuse"~"^(military|railway|industrial|residential|commercial|retail|construction|cemetery|institutional)$"]({B});
  way["military"]({B});            relation["military"]({B});
  way["aeroway"="aerodrome"]({B}); relation["aeroway"="aerodrome"]({B});
  way["amenity"~"^(school|college|university|hospital|prison|police|fire_station|bus_station|kindergarten)$"]({B});
  relation["amenity"~"^(school|college|university|hospital|prison|police|fire_station|bus_station)$"]({B});
  way["railway"="station"]({B});   relation["railway"="station"]({B});
  way["public_transport"="station"]({B}); relation["public_transport"="station"]({B});
  way["access"~"^(private|no)$"]["highway"!~"."]({B});
  node["barrier"~"^(gate|lift_gate|swing_gate|sliding_gate|turnstile|full-height_turnstile|kissing_gate|entrance|bollard|block)$"]({B});
  node["railway"~"^(level_crossing|crossing|subway_entrance|train_station_entrance)$"]({B});
  node["entrance"]({B});
);
out geom;"""

# water bodies and channels: removed from the zones (step 7) and used as block edges (step 7b)
Q_WATER = f"""[out:json][timeout:300];
(
  way["natural"~"^(water|wetland)$"]({B});       relation["natural"~"^(water|wetland)$"]({B});
  way["landuse"~"^(reservoir|basin)$"]({B});     relation["landuse"~"^(reservoir|basin)$"]({B});
  way["waterway"~"^(riverbank|river|stream|canal|drain)$"]({B});
);
out geom;"""


def fetch(query, out_name):
    path = os.path.join(C.RAW, out_name)
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        print(f"{out_name} already downloaded ({os.path.getsize(path) / 1e6:.1f} MB) - delete it to download again")
        return json.load(open(path, encoding="utf-8"))
    data = urllib.parse.urlencode({"data": query}).encode()
    for url in C.OVERPASS_URLS:
        for attempt in range(3):
            try:
                print(f"Downloading {out_name} from {url} (try {attempt + 1}) ...")
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "BECC-TOD-analysis/1.0"})
                with urllib.request.urlopen(req, timeout=900) as r:
                    raw = r.read()
                js = json.loads(raw)
                if "remark" in js and "runtime error" in js["remark"]:
                    raise RuntimeError(js["remark"])
                with open(path, "wb") as f:
                    f.write(raw)
                print(f"  saved {len(js['elements'])} elements, {len(raw) / 1e6:.1f} MB")
                return js
            except Exception as e:
                print("  failed:", str(e)[:200])
                time.sleep(20 * (attempt + 1))
    raise SystemExit(f"All Overpass servers failed for {out_name}. Try again later.")


ways = fetch(Q_WAYS, "osm_ways.json")
areas = fetch(Q_AREAS, "osm_areas.json")
water = fetch(Q_WATER, "osm_water.json")
meta = dict(bbox=bbox, downloaded=time.strftime("%Y-%m-%d %H:%M"),
            osm_timestamp=ways.get("osm3s", {}).get("timestamp_osm_base", ""),
            source="OpenStreetMap contributors (ODbL), via Overpass API")
json.dump(meta, open(os.path.join(C.RAW, "osm_meta.json"), "w"), indent=1)
n_hw = sum(1 for e in ways["elements"] if e["type"] == "way" and "highway" in e.get("tags", {}))
print(f"Highway ways: {n_hw}; OSM data as of {meta['osm_timestamp']}")
print(f"Water features: {sum(1 for e in water['elements'] if e['type'] != 'node')}")
print("NEXT: run 03_classify_links.py (or, if only the water file was new, go straight to 06_service_areas.py)")
