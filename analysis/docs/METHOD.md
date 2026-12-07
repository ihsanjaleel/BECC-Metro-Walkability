# BECC metro walkability: roads within walking time of each station (method, data and assumptions)

Status: run of 3 December 2026 (OSM data of 2 December 2026). Results are provisional.

**Framing (agreed 3 December 2026).** This is walkability work, not TOD zoning. Access is measured on the roads themselves, as a proxy for the footpaths along them: the km of road, and separately of footpaths and paths, that can be reached on foot from each station within 6 and 12 minutes. No zones of land are drawn. Earlier trials with zone polygons and street blocks were dropped (their scripts are in `scripts\_unused`). The station entrances and the links on the verification list have not yet been checked on site; that will happen during the field survey. Until then, the assumptions below stand as they are.

## 1. Policy basis

The source is the Bengaluru TOD Policy, DULT, approved by GO No. UDD 127 PRJ 2022 dated 17-11-2022. Page numbers are the policy's printed page numbers.

| Parameter | Value used | Policy source |
|---|---|---|
| Walking speed | 5 km/h (83.3 m per minute) | Ch. 2, footnote 3, p. 2: "walk speed of up to 5kmph" |
| 6-minute walk | 500 m of network distance (the Policy's Core TOD Zone time) | Ch. 2, p. 2; Table 1, p. 3 |
| 12-minute walk | 1000 m of network distance (the Policy's Standard TOD Zone time) | Table 1, p. 3: "6-minute cycling time (or 12 minutes of walking)" |
| Method | Station Access Time on the road network | Ch. 2, p. 2; Annexure pp. i–ii, xliv |
| Corridor approach | Not used | Annexure p. i |
| Railway crossings and stations | Ticketed or paid links are treated as Conditional, not open to all | Action 2.1.2, p. 18 |

## 2. Data

| Data | Source | Status |
|---|---|---|
| BECC boundary | GBA final ward delimitation: 369 wards, notified 19 Nov 2025 (`gba-369-wards-december-2025.kml`). The 50 East wards are dissolved, giving 163.7 sq km. | Ready. It matches the five-corporation map of Sept 2025 to within 0.44 sq km. |
| Stations and entrances | BMRCL GTFS (unofficial, Vonter/bmrcl-gtfs, OSM-based, Aug 2026), from `C:\MetroWalk\inputs` | 13 stations and 29 entrances in BECC. **Entrances need verification.** |
| Metro lines | `C:\MetroWalk\inputs\metro_lines.geojson` | Ready |
| Walking network | OpenStreetMap through the Overpass API, with full tags (step 2) | To download. The MetroWalk network was built from the Geofabrik "free" layer, which has no access tags. Only its network settings are reused, as a template. |
| Restricted land | OSM tags: military, railway land, airfield, prison, construction, access=private areas | From the same download. Incomplete where OSM is incomplete. |
| Land use (viewer) | KSRSAC 2017, grouped (`landuse_2017.geojson` from the earlier metro viewer) | Background layer in the viewer, within 1.3 km of the entrances. |

## 3. Pedestrian link rules

The rules are in `scripts\osm_rules.py` and `scripts\03_classify_links.py`. Your verified overrides, in `data\inputs\link_overrides.csv`, always take priority.

Where OpenStreetMap is missing a connection, or has drawn one wrongly, a walkway is drawn into the network in `scripts\config.py` (`DRAWN_WALKWAYS`). Step 3 adds each one as a public footway from an existing OSM node to the nearest point of an OSM way, and records the reason. Each was checked against satellite imagery (Esri World Imagery, Google Maps) before it was added.

<<<<<<< Updated upstream
- Benniganahalli, Entrance B (7 Dec 2026): a 35 m walkway from the foot of the Entrance B stairs to Old Madras Road. In OSM the entrance led only through about 115 m of footways to the east, so the nearest junction on Old Madras Road was about 710 m away on foot and no street south of the road fell within 6 minutes. With the walkway it is about 60 m.
=======
- Benniganahalli, Entrance B (7 Dec 2026): a 41 m walkway from the foot of the Entrance B stairs across the open forecourt (auto stand) to Old Madras Road at the Swamy Vivekananda Road junction, drawn from Google Street View (Nov 2026). The OSM path running east from the entrance (way 1212109888 and the sidewalks it joined) was wrong and is removed (`REMOVED_WAYS`). Before the fix, the nearest junction on Old Madras Road was about 710 m away on foot.
>>>>>>> Stashed changes

Entrances missing from the MetroWalk entrance list are added in `scripts\config.py` (`EXTRA_ENTRANCES`) and are marked unverified:

- Singayyanapalya, Entrance B (7 Dec 2026): BMRCL and Wikipedia list two entrances (A towards Mahadevapura Police Station, B towards Maheshwari Nagar); OpenStreetMap and the GTFS-based list have only A. B is placed on the south footpath of Whitefield Road opposite A, an estimate from imagery to be checked on site.

| Status | Rule (first match wins) |
|---|---|
| Not a link | Proposed and construction ways; platforms; area outlines |
| Road centreline | Footpath data is incomplete, so walking routes follow road centrelines (decided 7 Dec 2026). Separately drawn sidewalks and the crossings between them are excluded. Stairs, foot-over-bridges, skywalks and stand-alone paths (lanes, park paths) that roads do not cover are kept; any whose end touched only a dropped sidewalk is joined to the nearest public road centreline within 30 m (`outputs\qa\03_auto_joins.csv`). These links are used for routing only and are not counted or shown as footpaths. |
| Excluded | Motorway; foot=no; access=private/no without foot=yes (except named streets, below); driveways and parking aisles; named flyovers and elevated roads; road bridges or underpasses over 150 m long with no footway tagged; local roads and paths at least 80% inside restricted land (main roads are kept) |
| Conditional | Footways and steps on bridges that cross a railway (FOB, platform ticket); paths at least 50% inside station premises; access=destination or customers; opening hours; indoor corridors; at-grade pedestrian rail crossings; gates with conditional access |
| Uncertain | Footways and paths crossing a railway line at grade with no crossing mapped; named residential or larger streets tagged access=private/no (a gated layout or a tagging error); road bridges 60–150 m long; local roads and paths at least 80% inside likely gated premises (campuses, named apartment complexes, commercial or industrial premises; named layouts, nagars, colonies and stages are open neighbourhoods and are not treated as gated); ways with a private gate |
| Public | Everything else: main roads, local streets, service roads (named or not), tracks, highway=road, informal paths, access=permissive ways, pedestrian streets, footways, paths, steps and cycleways not marked foot=no. Unconfirmed access alone does not remove a link (7 Dec 2026). Tracks count as paths, not road km. |

**Three networks**
- `public`: Public links only. **All reported km come from this network.**
- `conditional`: adds Conditional links. The extra road km is reported as access that depends on restricted links.
- `all`: adds Uncertain links as well. The extra road km shows how much verification could change the result.

## 4. Assumptions to confirm

1. **Road km = centreline length.** Each stretch is counted once per station, even if several entrances reach it. A divided road drawn in OpenStreetMap as two one-way carriageways counts at half length: a one-way main road (arterial, sub-arterial, collector) with a same-named one-way road within 60 m alongside it. Ordinary one-way streets count in full.
2. **Entrance search tolerance of 40 m.** An entrance further than this from a usable link is reported, not snapped silently. Entrances snap only to the largest connected piece of the network, so a station stair or skywalk drawn without a join to the street cannot trap the start point; such cases are listed in `05_entrance_check.csv`.
3. **Footpaths and paths** (footways, paths, steps, pedestrian streets) are listed separately and never added to road km. Separately drawn sidewalks are listed on their own. Roads reached by two stations count for each; the combined total counts each road once.
4. **Pure distance.** Time is distance at 5 km/h, as in the policy. There are no penalties for signals, waiting or stairs.
5. **Existing network only.** Planned roads are not included, although the policy expects TOD Zone Plans to consider them (Annexure, footnote 22).
6. **Thresholds for gated premises and road bridges** (80% inside; 60 m and 150 m). These are working rules, and the `05_verify_links.csv` list is how they are checked. Only an explicit bridge or tunnel tag (or "underpass" in the name) marks a road as grade-separated; a layer tag alone does not (fixed 3 December: it had cut off Netharavathi Road and Gangappa Layout).

## 5. Scope and open items

- **Stations in scope.** The 13 Purple Line stations inside BECC, from Benniganahalli to Whitefield (Kadugodi).
  - The nearest station outside BECC is Baiyappanahalli, in the Central corporation; its nearest entrance is 1.24 km from the BECC boundary. Its walking reach cannot extend into BECC: network distance is never shorter than the straight-line distance, so its 1000 m limit falls short of the boundary.
  - Step 1 recomputes this from the entrances.
- **Roads are not clipped to BECC.** Benniganahalli is 0.5 km from the boundary, so some of its reached roads lie in Bengaluru Central.
- **Blue Line (ORR–Airport, under construction).** Several of its stations will lie in BECC, but they are not in the station data. Adding them is a scope decision.
- **Entrance verification** is deferred to the field survey. The results use all 29 entrances as given in the GTFS feed.
- **Main roads tagged sidewalk=no** (about 20 km, including the ORR at Benniganahalli) are kept as Public for now.

## 6. Results (7 December 2026)

<<<<<<< Updated upstream
Public network, centreline km, after the 7 December changes (Benniganahalli Entrance B walkway, Singayyanapalya Entrance B added, unconfirmed links counted as public). All stations combined, each road counted once: **51.4 km of road within 6 minutes and 152.2 km within 12 minutes** (3 December run: 38.0 and 138.9 km).

| Station | Roads, 6 min | Roads, 12 min | Footpaths and paths, 12 min | Extra road km if FOBs / station premises open | Extra if unverified links also open |
|---|---|---|---|---|---|
| Benniganahalli | 8.7 | 36.1 | 1.6 | 0.0 | 0.3 |
| Garudacharpalya | 3.9 | 20.0 | 0.2 | 0.0 | 1.3 |
| Hoodi | 3.1 | 12.8 | 0.9 | 0.0 | 0.8 |
| Hopefarm Channasandra | 2.6 | 10.4 | 0.3 | 0.0 | 0.8 |
| Kadugodi Tree Park | 4.1 | 13.6 | 0.4 | 0.0 | 2.1 |
| Krishnarajapura | 6.3 | 31.0 | 0.7 | 0.0 | 0.1 |
| Kundalahalli | 1.8 | 7.2 | 1.2 | 0.0 | 0.8 |
| Nallurahalli | 4.5 | 9.6 | 0.9 | 0.2 | 0.7 |
| Pattandur Agrahara | 1.8 | 5.6 | 0.2 | 0.6 | 1.1 |
| Seetharampalya | 2.9 | 13.7 | 1.4 | 0.0 | 0.8 |
| Singayyanapalya | 6.8 | 27.0 | 0.2 | 0.0 | 3.2 |
| Sri Sathya Sai Hospital | 2.6 | 7.9 | 0.6 | 0.2 | 0.8 |
| Whitefield (Kadugodi) | 3.1 | 7.8 | 1.1 | 10.5 | 11.4 |
=======
Public network, road-centreline method, after the 7 December changes (sidewalks dropped and stairs/bridges/paths joined to roads; Benniganahalli Entrance B walkway to the Swamy Vivekananda Road junction; Singayyanapalya Entrance B added; unconfirmed links counted as public). All stations combined, each road counted once: **51.6 km of road within 6 minutes and 152.5 km within 12 minutes** (3 December run: 38.0 and 138.9 km).

| Station | Roads, 6 min | Roads, 12 min | Extra road km if FOBs / station premises open | Extra if unverified links also open |
|---|---|---|---|---|
| Benniganahalli | 8.3 | 35.1 | 0.0 | 0.3 |
| Garudacharpalya | 4.0 | 20.0 | 0.0 | 1.3 |
| Hoodi | 3.1 | 12.8 | 0.0 | 0.8 |
| Hopefarm Channasandra | 2.6 | 10.2 | 0.0 | 0.6 |
| Kadugodi Tree Park | 4.7 | 14.1 | 0.0 | 2.1 |
| Krishnarajapura | 6.4 | 31.3 | 0.0 | 0.1 |
| Kundalahalli | 1.8 | 7.0 | 0.0 | 0.8 |
| Nallurahalli | 4.5 | 9.4 | 0.2 | 0.7 |
| Pattandur Agrahara | 1.8 | 5.6 | 0.6 | 1.4 |
| Seetharampalya | 2.9 | 13.6 | 0.0 | 0.8 |
| Singayyanapalya | 6.8 | 27.0 | 0.0 | 3.2 |
| Sri Sathya Sai Hospital | 2.6 | 7.8 | 0.2 | 0.8 |
| Whitefield (Kadugodi) | 3.1 | 7.8 | 10.5 | 11.4 |
>>>>>>> Stashed changes

Station figures by road type are in `outputs\qa\07_station_stats.csv` and the viewer's `data/stations.csv`.
