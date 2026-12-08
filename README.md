# BECC Metro Walkability Viewer

An interactive map of the roads people can reach on foot from the 13 Purple Line metro stations in Bengaluru East City Corporation (BECC). It shows reach within a 6-minute walk (500 m) and a 12-minute walk (1,000 m), measured along public streets and paths from the station entrances at 5 km/h.

Roads stand in for the footpaths along them. The walking times follow the Bengaluru TOD Policy (DULT, GO No. UDD 127 PRJ 2022, 17 November 2022).

The results are provisional: the station entrances and some street links have not yet been verified on site.

Prepared by Janaagraha, December 2026.

## Publish on GitHub Pages

1. Upload everything in this folder to the repository, keeping the folder structure: `index.html`, `README.md`, `css/`, `js/`, `lib/`, `data/`, `tools/` and `analysis/`. If the web uploader stalls, use GitHub Desktop.
2. Go to **Settings** → **Pages** → **Deploy from a branch**, then choose `main` and `/ (root)`.
3. After you upload a new version, press Ctrl + F5 on the site to see it.

`data/fallback-data.js` is only needed when `index.html` is opened by double-clicking. A single station can be linked directly with `#st-` and its code, for example `#st-WHTM` for Whitefield.

## Layers

| Layer | File |
| --- | --- |
| Roads within a 6- and 12-minute walk | `data/reached_roads.geojson` |
| Stations and their figures | `data/stations.csv` |
| 500 m and 1 km straight-line circles from the entrances (comparison only, off by default) | `data/circles.geojson` |
| Purple Line, station entrances | `data/metro_lines.geojson`, `data/entrances.geojson` |
| BECC boundary and 50 wards | `data/becc_boundary.geojson`, `data/becc_wards.geojson` |
| Land use 2017 (KSRSAC), background only | `data/landuse_2017.geojson` |
| Revised Master Plan 2015 (MapWarper tiles) | link in `data/config.json` |

Click a station or one of its roads to see:

- the km of road within 6 and 12 minutes, in total and by road type;
- the entrances used;
- how many more km of road could be reached if railway foot-over-bridges or unverified links were open.

## How the analysis was done

The `analysis/` folder holds the method notes (`docs/METHOD.md`), the run guide (`docs/RUN_STEPS.md`) and the ArcPy scripts for ArcGIS Pro (`scripts/01` to `08`).

1. **Classify the walking network.** Download the OpenStreetMap network (Overpass API) and give every link a status:
   - **public**;
   - **conditional**: ticketed foot-over-bridges, station premises, customer-only paths;
   - **uncertain**: gated apartment complexes, tech parks and campuses, named streets tagged private, private gates;

   Unnamed service roads and lanes, tracks, informal and permissive paths, and the streets of open named layouts (for example Pai Layout) count as public. A link is left out only where access is known to be restricted, not because it is unconfirmed. Missing links between station entrances and the street are drawn in from satellite imagery (Benniganahalli Entrance B), and entrances missing from the GTFS list are added at an estimated position (Singayyanapalya Entrance B); both are to be checked on site.
   - **excluded**.
2. **Build three networks:** public; public with conditional; and all.
3. **Find the reach.** Solve 500 m and 1,000 m service areas from each station's entrances. The reported km use the **public** network only.
4. **Measure the roads reached:**
   - **Roads** by centreline length and type, each stretch counted once per station. Divided roads drawn as two carriageways count at half length.
   - Footpath data is incomplete, so routes follow road centrelines: separately drawn sidewalks are left out; stairs, foot-over-bridges and stand-alone paths are joined to the nearest road and used for routing only, not counted.
   - The extra km that conditional or uncertain links would add.

Run of 7 December 2026, all stations combined with each road counted once: 51.6 km of road within 6 minutes, 152.5 km within 12 minutes.

## Updating the data

1. Re-run the ArcPy scripts. Step 8 writes `C:\BECC_TOD\outputs\web`.
2. Rebuild the viewer data with `python tools/build_data.py --web C:\BECC_TOD\outputs\web --landuse <landuse_2017.geojson>`. This needs Python with geopandas, which is not the ArcGIS Pro Python.
3. Rebuild the folder copy with `python tools/make_fallback.py`.
4. Upload the changed files in `data/`.

## Sources and licences

- **Streets, paths, stations, entrances and line:** © OpenStreetMap contributors, ODbL. The station and line data come via BMRCL GTFS (unofficial, Vonter/bmrcl-gtfs, August 2026).
- **BECC boundary and wards:** GBA ward delimitation, 369 wards, November 2025.
- **Land use:** KSRSAC urban land use 2017, via OpenCity.
- **Master plan:** Revised Master Plan 2015, georeferenced by volunteers on MapWarper.
- **Map library:** OpenLayers, BSD 2-Clause licence.

## Metro riders

`data/ridership.csv` holds average weekday and weekend entries and exits per station for September 2025 (BMRCL station ridership released under RTI, via OpenCity). `tools/build_data.py` merges it into `data/stations.csv`; the station card shows it and the Stations table ranks by it.
