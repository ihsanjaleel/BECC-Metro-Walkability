r"""Rebuilds the viewer's data/ folder from the ArcPy outputs (roads within a 6- and 12-minute walk).

Inputs: C:\BECC_TOD\outputs\web (written by analysis/scripts/08_export_web.py) and the grouped KSRSAC 2017
land use (landuse_2017.geojson from the JUSP-Metro-Walkability viewer).
Needs Python with geopandas (not the ArcGIS Pro Python). Run from the viewer folder:
    python tools/build_data.py --web C:\BECC_TOD\outputs\web --landuse path\to\landuse_2017.geojson
Then rebuild the folder copy:  python tools/make_fallback.py
"""
import argparse
import json, os, geopandas as gpd, pandas as pd
from shapely.ops import unary_union
ap = argparse.ArgumentParser()
ap.add_argument("--web", default=r"C:\BECC_TOD\outputs\web")
ap.add_argument("--landuse", required=True)
a = ap.parse_args()
W = os.path.join(a.web, "")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "")
LU = a.landuse
U = 32643
rd = lambda f: gpd.read_file(W + f + ".geojson")
def save(gdf, name, keep, tol=None, prec=6):
    g = gdf.to_crs(U)
    if tol: g["geometry"] = g.geometry.simplify(tol, preserve_topology=True)
    g = g.to_crs(4326)[keep + ["geometry"]]
    p = OUT + name + ".geojson"
    if os.path.exists(p): os.remove(p)
    g.to_file(p, driver="GeoJSON", COORDINATE_PRECISION=prec)
    print(f"{name:24} {len(g):5} features {os.path.getsize(p)/1e6:.2f} MB")
    return g

ent = rd("entrances"); sta = rd("stations"); wards = rd("becc_wards"); bd = rd("becc_boundary"); ml = rd("metro_lines")
roads = rd("reached_roads")
stats = pd.read_csv(W + "station_stats.csv")
manifest = json.load(open(W + "manifest.json"))
for old in ("tod_zones_station", "tod_zones_combined", "block_zones_station", "block_zones_combined"):
    if os.path.exists(OUT + old + ".geojson"):
        os.remove(OUT + old + ".geojson")

# --- boundaries, lines, entrances, reached roads
save(bd.assign(name="Bengaluru East City Corporation"), "becc_boundary", ["name"], tol=3)
wards["population"] = pd.to_numeric(wards["TOT_P"], errors="coerce").round().astype("Int64")
save(wards, "becc_wards", ["ward_id", "ward_name", "ward_name_kn", "ac", "population", "area_km2"], tol=3)
save(ml, "metro_lines", ["line", "colour", "description", "source"], tol=2)
ent["verified"] = ent["verified"].fillna("")
save(ent, "entrances", ["station_id", "station_name", "entrance_id", "entrance_name", "verified", "source"])
roads["name"] = roads["name"].fillna("")
roads = roads[roads["road_class"].isin(["Arterial", "Sub-arterial", "Collector", "Local", "Service road"])]   # roads only
save(roads, "reached_roads", ["station_id", "minutes", "band", "road_class", "name", "length_m"], tol=1)

# --- straight-line circles from entrances (comparison only)
e32 = ent.to_crs(U); rows = []
for sid, g in e32.groupby("station_id"):
    for r in (500, 1000):
        rows.append(dict(station_id=sid, radius_m=r, geometry=unary_union(g.buffer(r, 64).values)))
save(gpd.GeoDataFrame(rows, crs=U), "circles", ["station_id", "radius_m"], tol=1)

# --- land use: KSRSAC 2017 (roads removed) within 1.3 km of the entrances (background layer only)
lu = gpd.read_file(LU).to_crs(U)
area = unary_union(e32.buffer(1300).values)
lu = lu[lu.intersects(area)].copy(); lu["geometry"] = lu.geometry.intersection(area)
lu = lu[~lu.geometry.is_empty]; lu["area_ha"] = (lu.area / 1e4).round(2)
save(lu.to_crs(4326), "landuse_2017", ["group", "area_ha"], tol=1.5)

# --- station table
sta = sta[[c for c in sta.columns if not c.endswith("_1")]]
sta = sta[["station_id", "station_name", "short_name", "line", "latitude", "longitude", "geometry"]].merge(
    stats.drop(columns=["station_name"], errors="ignore"), on="station_id")
wj = gpd.sjoin(sta.to_crs(U)[["station_id", "geometry"]], wards.to_crs(U)[["ward_name", "ac", "geometry"]], how="left", predicate="within")
sta["ward"] = sta["station_id"].map(dict(zip(wj.station_id, wj.ward_name)))
sta["assembly"] = sta["station_id"].map(dict(zip(wj.station_id, wj.ac)))
sta = sta.sort_values("station_name").reset_index(drop=True)
keep = [c for c in stats.columns if c not in ("station_id", "station_name")]
out = []
for _, r in sta.iterrows():
    notes = []
    gc, gu = r.get("gain_conditional_roads_km") or 0, r.get("gain_unverified_roads_km") or 0
    if gc >= 0.5:
        notes.append(f"+{gc:.1f} km of road within 12 minutes if railway foot-over-bridges (platform ticket), station premises "
                     "or customer-only paths were open to all.")
    if gu >= 0.5:
        notes.append(f"+{gu:.1f} km in all if, in addition, links not yet verified (gated complexes and campuses, named streets tagged private, private gates) are public.")
    out.append(dict(station_id=r.station_id, station_name=r.station_name, short_name=r.short_name, line=r.line,
                    latitude=round(r.latitude, 6), longitude=round(r.longitude, 6), ward=r.ward or "", assembly=r.assembly or "",
                    **{k: r[k] for k in keep}, notes=" | ".join(notes)))
df = pd.DataFrame(out)
# short-name corrections and metro ridership (data/ridership.csv, BMRCL September 2025 weekdays)
SHORT = {"VDHP": "Nallurahalli", "VWIA": "Seetharampalya", "UWVL": "Hopefarm"}
for k, v in SHORT.items(): df.loc[df.station_id == k, "short_name"] = v
if os.path.exists(OUT + "ridership.csv"):
    notes = df.pop("notes"); df = df.merge(pd.read_csv(OUT + "ridership.csv"), on="station_id", how="left"); df["notes"] = notes
df.to_csv(OUT + "stations.csv", index=False)
print(df[["station_id", "roads_6min_km", "roads_12min_km", "footpaths_6min_km", "footpaths_12min_km", "notes"]].to_string())
json.dump(manifest, open(OUT + "analysis_manifest.json", "w"), indent=1)
cfg = json.load(open(OUT + "config.json"))
cfg["combined"] = manifest.get("combined")
json.dump(cfg, open(OUT + "config.json", "w"), indent=1)
