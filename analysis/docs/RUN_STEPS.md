# BECC TOD accessibility: how to run (ArcGIS Pro 3.x, 2023)

Unzip so that the scripts are at `C:\BECC_TOD\scripts`. Run each step in either of these ways:

- **ArcGIS Pro Python window** (Analysis > Python > Python Window): open the script in Notepad, copy all of it, paste it into the window and press Enter.
- **Python Command Prompt** (Start menu > ArcGIS > Python Command Prompt):
  ```
  cd /d C:\BECC_TOD\scripts
  propy 01_setup_inputs.py
  ```

`C:\MetroWalk` is only read (stations, entrances, metro lines, and the earlier network as a template). Nothing is written there.
Steps 4 and 6 need the Network Analyst extension. Step 2 needs internet.

Send me the console output and the `outputs\qa` CSVs after each checkpoint (marked **CHECK**).

| Step | Script | Produces | CHECK before moving on |
|---|---|---|---|
| 1 | `01_setup_inputs.py` | `BECC_TOD.gdb`, BECC boundary (50 wards), stations and entrances in scope, study area | **CHECK** `qa\01_station_scope.csv`: expected 13 Purple Line stations inside BECC; no outside station in scope |
| — | *Entrance verification (manual)* | In ArcGIS Pro, open `entrances_scope` over imagery. For each entrance: move the point to the street-side door or stair foot, set `verified` = Y (or N to drop it), `access_type` (street stairs / lift / skywalk / FOB), `verify_note`. Add missing entrances as new points with `station_id` filled. Re-running step 1 keeps these edits. | |
| 2 | `02_fetch_osm.py` | `data\raw\osm_*.json` (full OSM tags) | Download finishes; note the OSM date it prints |
| 3 | `03_classify_links.py` | `walk_links` with status and reason; `land_areas`, `railway_lines`, `osm_points` | **CHECK** `qa\03_link_status_summary.csv`; symbolise `walk_links` by `status` and look around each station |
| 4 | `04_build_networks.py` | `networks\net_public.gdb`, `net_conditional.gdb`, `net_all.gdb`, each with `Net\Walk_ND` | Travel mode found; no one-way restriction warning; hierarchy False |
| 5 | `05_validate_network.py` | `qa_components`, `qa_gaps`, `qa_rail_crossings`, `qa_entrances`; `qa\05_*.csv` | **CHECK** see below |
| 6 | `06_service_areas.py` | `iso_lines` (reached roads, 6 and 12 min) | **CHECK** `qa\06_solve_log.csv`: every entrance located; reached roads over imagery |
| 7 | `07_road_access.py` | `reached_roads`, `station_stats`, `qa\07_station_stats.csv` | **CHECK** road and footpath km per station |
| 8 | `08_export_web.py` | `outputs\web\*.geojson`, `manifest.json` | Then rebuild the viewer data |
| — | `cleanup_gis.py` (optional) | Deletes everything in the geodatabase that steps 1–8 no longer produce, empties the scratch geodatabase, compacts, and sets up a clean map | Run after step 8, with the project open |

## Step 5: what to check

1. **`05_entrance_check.csv`**: every row should say `ok`. Fix the entrance point or the network for the rest.
2. **`qa_rail_crossings`**: any `PROBLEM` row means a walk link crosses the railway with no crossing. Decide in `link_overrides.csv`, usually `Excluded`.
3. **`qa_gaps`**: dead ends within 5 m of another piece of network.
   - If imagery shows a real connection, the gap is an OSM drawing error. Note it; we can add a connector link.
   - If there is a wall, ignore it.
4. **`qa_components`**: every entrance should sit on piece 1, the largest. Small pieces near stations usually mean a missing link or a wrongly excluded one.
5. **`05_verify_links.csv`**: Conditional and Uncertain links near the stations, nearest first.
   - Check each one on imagery or on site, starting with those within about 300 m.
   - Copy the decision into `data\inputs\link_overrides.csv` as `osm_id,status,note`. Status is one of Public, Conditional, Uncertain or Excluded.
   - Re-run steps 3 to 5.

## Step 6: what to look for in `iso_polygons`

- **Crossings:** a polygon should cross a railway, highway median, lake or wall only where there is a mapped, walkable crossing.
- **Private land:** no coverage deep inside gated campuses, defence land or depots. The 50 m trim may cover building frontages.
- **Comparison:** compare with a 500 m and 1000 m circle. A much smaller isochrone usually points to a real barrier; confirm it on imagery.

## Re-running

- Steps 3 to 7 can be re-run in order at any time.
- Step 2 keeps its downloaded files. Delete `data\raw\osm_*.json` to download fresh data.
- Change parameters only in `scripts\config.py`.
