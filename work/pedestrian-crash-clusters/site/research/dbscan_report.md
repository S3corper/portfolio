# NYC pedestrian-crash cluster pilot

**API query timestamp UTC:** 2026-11-30T18:48:12+00:00  
**Study window:** 2022-01-01 through 2025-12-31, complete calendar years. 
**Filtered rows returned:** 33,844; valid in-city events: 33,844.
**Training:** 25,167 events in 2022–2024. **2025 holdout:** 8,677 events.
**Official layers:** 199 current corridor geometries and 304 priority-intersection points.

## Parameter sensitivity and 2025 holdout

| eps_m | min_samples | train_events | clusters | train_events_clustered | train_share_clustered_pct | holdout_2025_events | holdout_events_near_train_cores | holdout_recurrence_pct | holdout_injuries_near_clusters | holdout_deaths_near_clusters | clusters_with_train_events_in_3plus_years |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50.0 | 3.0 | 25167.0 | 2715.0 | 12368.0 | 49.14 | 8677.0 | 2921.0 | 33.66 | 3015.0 | 34.0 | 1204.0 |
| 50.0 | 5.0 | 25167.0 | 875.0 | 6164.0 | 24.49 | 8677.0 | 1470.0 | 16.94 | 1524.0 | 21.0 | 660.0 |
| 75.0 | 3.0 | 25167.0 | 2804.0 | 14754.0 | 58.62 | 8677.0 | 3802.0 | 43.82 | 3930.0 | 42.0 | 1391.0 |
| 75.0 | 5.0 | 25167.0 | 1127.0 | 8797.0 | 34.95 | 8677.0 | 2246.0 | 25.88 | 2326.0 | 26.0 | 861.0 |
| 100.0 | 3.0 | 25167.0 | 2412.0 | 19784.0 | 78.61 | 8677.0 | 5878.0 | 67.74 | 6032.0 | 70.0 | 1426.0 |
| 100.0 | 5.0 | 25167.0 | 1337.0 | 15127.0 | 60.11 | 8677.0 | 4388.0 | 50.57 | 4490.0 | 55.0 | 1087.0 |

A 2025 event is assigned to the nearest training DBSCAN core point only if it is within that model's epsilon. This is a retrospective recurrence check, not a safety forecast.

## Primary model: 75 m, min_samples=5

This setting found 1,127 training clusters. Of these, 573 centroids are more than 25 m from both current DOT layers. This is a centroid-only screen; it does not mean the whole cluster is outside either layer.
A stricter recurrence screen—at least two training years (2022–2024) and at least one 2025 event assigned within 75 m of a training core point—keeps 873 clusters; 429 of those centroids are more than 25 m from both DOT layers. These are candidate centroids for manual review, not confirmed gaps.

### Distance-cutoff sensitivity for the recurring subset

| distance beyond both current DOT layers (m) | candidate centroids |
| --- | --- |
| 10 | 486 |
| 25 | 429 |
| 50 | 351 |
| 100 | 277 |

### How stable is this DBSCAN setting?

The sensitivity table above reports all six settings: 50, 75, and 100 m neighborhoods with minimum cluster sizes of 3 and 5. Cluster counts and holdout recurrence change substantially; 75 m / 5 is a transparent primary setting, not a uniquely correct result.

### Highest-count cluster centroids more than 25 m from both DOT layers (clusters with at least five training events)

| cluster_id | train_events | train_injuries | train_deaths | train_years | holdout_2025_events | holdout_2025_injuries | holdout_2025_deaths | distance_to_priority_corridor_m | distance_to_priority_intersection_m | street_names |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 92 | 48 | 49 | 1 | 2022,2023,2024 | 10 | 10 | 0 | 34.27 | 179.35 | FLATBUSH AVENUE / AVENUE H; FLATBUSH AVENUE / NOSTRAND AVENUE; 2166      NOSTRAND AVENUE |
| 89 | 43 | 44 | 0 | 2022,2023,2024 | 12 | 12 | 0 | 1598.0 | 215.51 | DELANCEY STREET / ESSEX STREET; ESSEX STREET / DELANCEY STREET; BROOME STREET / NORFOLK STREET |
| 58 | 38 | 40 | 0 | 2022,2023,2024 | 20 | 20 | 0 | 38.84 | 57.06 | EAST FORDHAM ROAD / WEBSTER AVENUE; WEBSTER AVENUE / EAST FORDHAM ROAD; EAST FORDHAM ROAD / MARION AVENUE |
| 42 | 36 | 38 | 0 | 2022,2023,2024 | 6 | 6 | 0 | 47.27 | 141.1 | WEST 39 STREET / 7 AVENUE; 7 AVENUE / WEST 42 STREET; W 42 ST / 7 AVE |
| 212 | 35 | 35 | 1 | 2022,2023,2024 | 9 | 9 | 0 | 126.27 | 789.54 | BROADWAY; FLUSHING AVENUE; FLUSHING AVENUE / BROADWAY |
| 46 | 32 | 34 | 0 | 2022,2023,2024 | 5 | 6 | 0 | 33.21 | 221.84 | EAST 116 STREET / 3 AVENUE; EAST 116 STREET / LEXINGTON AVENUE; LEXINGTON AVENUE / EAST 115 STREET |
| 66 | 29 | 31 | 0 | 2022,2023,2024 | 8 | 8 | 0 | 33.55 | 849.24 | WEST 42 STREET / AVENUE OF THE AMERICAS; WEST 41 STREET / AVENUE OF THE AMERICAS; 1095      AVENUE OF THE AMERICAS |
| 309 | 24 | 26 | 0 | 2022,2023,2024 | 10 | 10 | 0 | 76.67 | 360.63 | JAMAICA AVENUE; SUTPHIN BLVD / ARCHER AVE; JAMAICA AVENUE / 149 STREET |
| 502 | 24 | 24 | 0 | 2022,2023,2024 | 5 | 5 | 0 | 97.81 | 110.96 | OCEAN AVENUE; 191       PARKSIDE AVENUE; OCEAN AVENUE / PARKSIDE AVENUE |
| 452 | 23 | 24 | 0 | 2022,2023,2024 | 7 | 9 | 0 | 62.49 | 436.76 | HUNTS POINT AVENUE / BRUCKNER BOULEVARD; 925       HUNTS POINT AVENUE; EAST 163 STREET / SOUTHERN BOULEVARD |
| 103 | 21 | 21 | 0 | 2022,2023,2024 | 7 | 14 | 0 | 65.18 | 854.84 | WEST 31 STREET / 8 AVENUE; WEST 31 STREET; WEST 30 STREET / 8 AVENUE |
| 16 | 21 | 23 | 0 | 2022,2023,2024 | 5 | 5 | 0 | 206.6 | 2457.3 | EAST 163 STREET / 3 AVENUE; EAST 163 STREET / WASHINGTON AVENUE; 3 AVENUE / EAST 163 STREET |
| 81 | 20 | 19 | 1 | 2022,2023,2024 | 7 | 7 | 0 | 715.16 | 520.28 | KINGS HIGHWAY / EAST 13 STREET; KINGS HIGHWAY / EAST 14 STREET; KINGS HIGHWAY / EAST 16 STREET |
| 186 | 19 | 18 | 1 | 2022,2023,2024 | 5 | 6 | 0 | 30.19 | 1540.91 | WHITE PLAINS ROAD / EAST GUN HILL ROAD; EAST GUN HILL ROAD / WHITE PLAINS ROAD; WHITE PLAINS RD / E GUN HILL RD |
| 784 | 19 | 19 | 1 | 2022,2023,2024 | 4 | 4 | 0 | 766.79 | 168.3 | GRAND STREET / CHRYSTIE STREET; CHRYSTIE STREET / GRAND STREET; CHRYSTIE STREET |
| 125 | 19 | 21 | 0 | 2022,2023,2024 | 5 | 5 | 0 | 98.96 | 1565.48 | WESTCHESTER AVENUE / SOUTHERN BOULEVARD; SOUTHERN BOULEVARD / WESTCHESTER AVENUE; 1046      SOUTHERN BOULEVARD |
| 285 | 19 | 20 | 0 | 2022,2023,2024 | 4 | 4 | 0 | 557.43 | 725.88 | PENNSYLVANIA AVENUE / SUTTER AVENUE; SUTTER AVENUE; 560       SUTTER AVENUE |
| 48 | 19 | 20 | 0 | 2022,2023,2024 | 3 | 5 | 0 | 58.8 | 713.79 | FLATBUSH AVENUE / CHURCH AVENUE; CHURCH AVENUE / FLATBUSH AVENUE; 911       FLATBUSH AVENUE |
| 97 | 18 | 17 | 1 | 2022,2023,2024 | 8 | 8 | 0 | 27.05 | 42.06 | EAST 125 STREET / LEXINGTON AVENUE; 2060      LEXINGTON AVENUE; 115       EAST 125 STREET |
| 314 | 18 | 17 | 1 | 2022,2023,2024 | 3 | 3 | 0 | 132.81 | 471.07 | AVENUE P / OCEAN AVENUE; AVENUE P / EAST 19 STREET; OCEAN AVENUE / KINGS HIGHWAY |
| 324 | 18 | 20 | 0 | 2022,2023,2024 | 1 | 1 | 0 | 30.12 | 1223.62 | ROCKAWAY PARKWAY / SHORE PARKWAY; SHORE PARKWAY / ROCKAWAY PARKWAY; ROCKAWAY PARKWAY / SCHENCK STREET |
| 44 | 17 | 18 | 0 | 2022,2023,2024 | 2 | 3 | 0 | 43.83 | 797.03 | WEST 125 STREET / 7 AVENUE; 163       WEST 125 STREET; WEST 125 STREET |
| 236 | 17 | 17 | 0 | 2022,2023,2024 | 2 | 2 | 0 | 1791.11 | 73.84 | WEST 207 STREET / 10 AVENUE; WEST 207 STREET; WEST 207 STREET / POST AVENUE |
| 279 | 17 | 17 | 0 | 2022,2023,2024 | 2 | 2 | 0 | 114.68 | 1985.51 | FULTON STREET; FULTON STREET / GREENE AVENUE; FULTON STREET / SOUTH PORTLAND AVENUE |
| 409 | 17 | 17 | 0 | 2022,2023,2024 | 2 | 2 | 0 | 132.2 | 3423.9 | NEW UTRECHT AVENUE / FORT HAMILTON PARKWAY; 45 ST / FORT HAMILTON PKWY; NEW UTRECHT AVENUE / 45 STREET |

## Reproduction and sources

Run analyze_crash_clusters.py with requests, pandas, GeoPandas, Shapely, scikit-learn, and NumPy installed, then run build_dbscan_report.py to regenerate this report and dbscan_summary.json from the saved CSV and GeoJSON outputs. Raw API responses are cached under raw/ (ignored by Git); delete cache files to retrieve again. Exact filters, query timestamp, projection, parameters, holdout assignment, and overlay rule are documented in dbscan_metadata.json.
Sources: [NYPD crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95), [DOT corridors](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp), [DOT intersections](https://data.cityofnewyork.us/Transportation/VZV-Priority-Intersections/tmt9-43em), [street centerline](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z).

## Limitations

- Police-reported events may be incomplete/revised; coordinates may be imprecise.
- The NYPD public table does not contain the same serious-injury/KSI classification as DOT's priority-study data.
- No pedestrian/vehicle exposure denominator; clusters are counts, not personal risk or safety grades.
- DBSCAN results depend on distance and min-sample settings; sensitivity is reported.
- Current priority layers may not provide a frozen 2023 snapshot, so overlap is a current-map comparison, not a causal treatment/control comparison.
- Centroid proximity simplifies cluster geometry; review map and source street labels manually.
- Holdout recurrence is descriptive temporal checking, not independent proof of predictive accuracy.
