# Independent methods recommendation

Prepared November 30, 2026

## Recommended public-facing question

**Where have pedestrian injury crashes repeatedly clustered since 2022, and which clusters are outside NYC DOT’s published Vision Zero priority corridors and intersections?**

This is more useful and answerable than asking whether visible features differ between high- and low-crash corridors. The present photo sample has no matched lower-crash images, is old and uneven, and YOLO26n cannot detect crosswalks, bike lanes, or obstructions. Keep it as an appendix showing what the model can and cannot see; do not make the sample the main evidence.

The revised project would give residents, community boards, and NYC DOT a reproducible map of recurring crash locations that could merit a closer engineering review. It must say “candidate for review,” not “ignored,” “unsafe,” or “high risk.”

## Important correction to the existing headline

The current 6.26× result is a descriptive comparison, not a measure of personal or per-trip risk. Crash points are assigned by proximity to current corridor lines, while street miles are clipped inside and outside the same buffers; events are not joined to individual street segments. The comparison is also unmatched by borough, street type, or travel exposure, and DOT's priority locations were selected using earlier pedestrian injury history. Move this ratio out of the hero, label it clearly as a crude descriptive geography comparison, and avoid “risk” or causal wording. Make the repeated-cluster question the lead result.

The current imagery result should remain separate: 13 real KartaView photos from eight priority corridors in four boroughs; most predate 2022; 11 frames received one-person image-level checks; the model missed one visible cyclist. There is no matched comparison photo sample.

## Proposed data and method

1. **Crash events:** Download all records from the NYPD Motor Vehicle Collisions — Crashes dataset for complete calendar years 2022–2025. Retain valid, nonzero coordinates and events with at least one pedestrian injured or killed. Count each crash event once, keep the source event ID, and report missing and excluded records. Use pedestrian injuries and deaths as recorded; do not label all injuries “severe” or “KSI.”
2. **Official comparison geography:** Download NYC DOT VZV Priority Corridors and VZV Priority Intersections. Check the reference period and retrieval date of the layers; compare clusters to both layers, and label near-boundary or uncertain assignments.
3. **Street context:** Use NYC Street Centerline (CSCL) for street labels and manual location checking. Do not snap every cluster to an intersection automatically: some crashes are mid-block and geocoding can be uncertain.
4. **Spatial clustering:** Project crash points into NYC's local projected CRS, EPSG:2263. Run scikit-learn DBSCAN with a small, predeclared sensitivity grid: neighborhood radii 50, 75, and 100 meters; minimum cluster sizes 3 and 5. Keep noise points as points rather than forcing them into clusters.
5. **Cluster facts:** For each cluster report unique crash events, pedestrian injuries, deaths, number of distinct years represented, and whether it overlaps a published DOT corridor or intersection. Highlight repeat events across at least three of the four years as a screening rule, not a future-crash prediction.
6. **Robustness and check:** Compare cluster membership across the six parameter combinations; call a candidate “stable” only if it appears under multiple nearby settings. Fit candidate locations on 2022–2024 and inspect whether 2025 events recur nearby as a temporal holdout diagnostic. Manually inspect a documented sample against source records and street geometry. This is a stability/recurrence check, not proof that DBSCAN forecasts crashes.

Use the full filtered dataset; do not substitute the map's 800-record live display for research inputs. Save the exact query, retrieval timestamp, row counts, data dictionary, and analysis code. Police-reported data may be incomplete or revised.

## Use of pedestrian counts

NYC DOT's Bi-Annual Pedestrian Counts dataset is available at 114 sites, with 100 on-street locations, 13 East/Harlem River bridge locations, and the Hudson River Greenway. The official DOT data-feed page says sampling is conducted in morning, midday, and evening periods. The public endpoint returned real records when checked on November 30, 2026.

This is useful optional context near a cluster, but it is not a complete citywide exposure surface and its count periods do not automatically align with all crashes. Show the nearest count location/year/period if helpful; do not divide four-year crash counts by the latest count and call it risk per pedestrian.

## Outputs for the website

- Interactive NYC map with crash points, repeated DBSCAN clusters, official DOT corridors/intersections, and filters for year, borough, and fatality.
- “Outside the published priority layers” list with event count, injuries, deaths, recurrence years, parameter stability, nearest street label, and links to source records.
- A simple explanation of DBSCAN (“nearby crash points form a group; isolated points remain ungrouped”) and the distance settings used.
- Annual counts at candidate clusters and a 2025 holdout view.
- A conspicuous caveat that more recorded crashes do not necessarily mean more individual risk when pedestrian exposure is unknown.
- Keep the actual KartaView photos and manual model check in a separate visual-method appendix.

## Course fit

- **Geospatial Python:** real vector inputs, reprojection, buffers/distances, spatial joins, and map design.
- **Introductory ML:** unsupervised DBSCAN with parameter sensitivity and understandable cluster outputs.
- **Computer vision:** retain YOLO as a small, honest pilot; a future experiment could use a street-scene segmentation model with crosswalk/bike-lane labels, but only after checking real image coverage, licensing, and manually validating a new sample.
- **AI governance:** police-reporting gaps, old imagery, location uncertainty, exposure bias, and the harm of labeling a location “safe” or “dangerous” from incomplete data.
- **Optional LLM:** generate a short, source-linked plain-language summary from a fixed table of verified cluster facts. Keep all calculations in Python/GIS and require human review; do not let the LLM invent recommendations.

## Scorecard and limitations

**Study-design scorecard—not a student grade: feasibility 8/10 · public value 8/10 · fit to selected course methods 8/10.** These scores assess the proposed research framing. They are separate from the instructor-style review on the website, which scores the evidence in the current project against the professor's seven stated learning outcomes. The project uses public NYC-wide inputs, has a clear public output, and needs no camera credentials or GPU. DBSCAN's results depend on spatial settings, and police crash reports are not pedestrian exposure. The output is a screening map, not a safety grade, causal analysis, or engineering decision.

Do not claim that an off-list cluster was ignored, that clustering identifies a cause, that the records include every injury, that a crash near an intersection occurred at that intersection, or that YOLO identified a hazard.

## Real sources and access

- NYPD Motor Vehicle Collisions — Crashes: https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95
- Socrata JSON endpoint for the crash dataset: https://data.cityofnewyork.us/resource/h9gi-nx95.json
- NYC DOT VZV Priority Corridors: https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp
- NYC DOT VZV Priority Intersections: https://data.cityofnewyork.us/Transportation/VZV-Priority-Intersections/tmt9-43em
- NYC Street Centerline (CSCL): https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z
- Bi-Annual Pedestrian Counts: https://data.cityofnewyork.us/Transportation/Bi-Annual-Pedestrian-Counts/cqsj-cfgu
- NYC DOT description of counts and other transportation feeds: https://www.nyc.gov/html/dot/html/about/datafeeds.shtml
- DOT's 2023 Borough Pedestrian Safety Action Plans: https://www.nyc.gov/html/dot/downloads/pdf/ped-safety-action-plan-update-2023.pdf
- NYC DOT Vision Zero data catalogue: https://www.nyc.gov/content/visionzero/pages/open-data

## Suggested title

**NYC Pedestrian Safety Watch: Finding Repeated Crash Clusters Beyond Official Priority Streets**

Short subtitle: *A reproducible map of where pedestrian-injury crashes have recurred—and what the data cannot tell us.*

