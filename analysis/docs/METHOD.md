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

| Status | Rule (first match wins) |
|---|---|
| Not a link | Proposed and construction ways; platforms; area outlines |
| Sidewalks | Separately drawn sidewalks are kept as walk links (class Sidewalk), because station stairs, crossings and footpaths often join the sidewalk rather than the road centreline. They are left out of street-km totals so a road with mapped sidewalks is not counted twice. |
| Excluded | Motorway; foot=no; access=private/no without foot=yes (except named streets, below); driveways and parking aisles; named flyovers and elevated roads; road bridges or underpasses over 150 m long with no footway tagged; local roads and paths at least 80% inside restricted land (main roads are kept) |
| Conditional | Footways and steps on bridges that cross a railway (FOB, platform ticket); paths at least 50% inside station premises; access=permissive, destination or customers; opening hours; indoor corridors; at-grade pedestrian rail crossings; gates with conditional access |
| Uncertain | Footways and paths crossing a railway line at grade with no crossing mapped; named residential or larger streets tagged access=private/no (a gated layout or a tagging error); unnamed service roads; tracks; highway=road; road bridges 60–150 m long; local roads and paths at least 80% inside likely gated premises (campuses, named residential, commercial or industrial premises); ways with a private gate |
| Public | Everything else: main roads, local streets, named service roads, pedestrian streets, footways, paths, steps and cycleways not marked foot=no |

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

## 6. Results (3 December 2026)

Public network, centreline km. All stations combined, each road counted once: **38.0 km of road within 6 minutes and 138.9 km within 12 minutes**.

| Station | Roads, 6 min | Roads, 12 min | Footpaths and paths, 12 min | Extra road km if FOBs / station premises open | Extra if unverified links also open |
|---|---|---|---|---|---|
| Benniganahalli | 4.7 | 31.7 | 1.4 | 0.0 | 2.5 |
| Garudacharpalya | 3.0 | 19.5 | 0.2 | 0.7 | 1.7 |
| Hoodi | 2.5 | 10.9 | 0.6 | 0.4 | 2.7 |
| Hopefarm Channasandra | 2.0 | 9.9 | 0.3 | 0.3 | 1.3 |
| Kadugodi Tree Park | 3.2 | 12.3 | 0.3 | 1.1 | 3.5 |
| Krishnarajapura | 4.9 | 30.3 | 0.5 | 0.0 | 1.0 |
| Kundalahalli | 1.5 | 6.9 | 1.2 | 0.0 | 1.0 |
| Nallurahalli | 3.5 | 8.9 | 0.9 | 0.2 | 1.3 |
| Pattandur Agrahara | 1.7 | 5.6 | 0.2 | 0.5 | 1.1 |
| Seetharampalya | 1.9 | 12.0 | 1.4 | 0.0 | 2.6 |
| Singayyanapalya | 4.5 | 23.3 | 0.2 | 1.3 | 3.7 |
| Sri Sathya Sai Hospital | 2.3 | 7.4 | 0.6 | 0.2 | 1.3 |
| Whitefield (Kadugodi) | 2.8 | 7.8 | 0.1 | 9.9 | 12.4 |

Station figures by road type are in `outputs\qa\07_station_stats.csv` and the viewer's `data/stations.csv`.
