# NYC Street-Safety Research

Source materials for the static site snapshot in `../site/`. This copy was opened from Site version 19 (source commit `136b23117f7ebb2a6ed9b492bee52bf58b6eaf80`) on December 1, 2026. The GitHub Pages copy is served from `work/pedestrian-crash-clusters/site/`; the original hosted Site remains at https://nyc-street-safety-audit.genial-tetra-8373.chatgpt.site/.

This buildless site presents a citywide, real-data DBSCAN screen of NYC police-reported pedestrian-injury/fatal crashes, a KartaView image pilot, and a dedicated page for the proposed matched corridor visual audit. The hand-drawn page overlays the saved primary cluster GeoJSON with current public NYC DOT layers and a separate live set of up to 800 recent crashes for context. Research outputs and repeatable analysis scripts are in `research/` and copied to `../site/research/` for readers. The public corridor page includes the research question, course-concept review, data and method, planned output, and study limits. It distinguishes the completed priority-corridor pilot from the matched custom-model study, which remains pending. The separate course-outcome review includes an illustrative score, presentation plan, and defense prompts; the suggested score is not an official course grade. Worksheet notes stay on the visitor’s device and are not submitted to the project team.

The site also includes a [public analysis guide](../site/public-guide.html) explaining the research question, method choices, course fit, and limitations; an [illustrative course-outcome review](../site/assessment.html) with a suggested score, presentation plan, and defense prompts; an interactive [method chooser](../site/method-picker.html); and a [community location-review worksheet](../site/community-audit.html). The suggested score is not an official course grade. Worksheet notes stay on the visitor’s device and are not submitted to the project team.

## Main findings: repeated crash clusters

- **Crash records and time split:** 33,844 eligible geocoded NYPD events from 2022–2025; DBSCAN was fit to 25,167 events from 2022–2024 and checked against 8,677 events in 2025.
- **Primary setting:** 75 m neighborhood radius and a minimum of 5 events identified 1,127 training clusters. The 2025 holdout had 2,246 events within 75 m of a training core point (25.88%).
- **Centroid screen:** 573 primary-setting centroids were more than 25 m from both current NYC DOT priority corridors and priority intersections. A stricter screen—events in at least two of the three training years, at least one 2025 nearby event, and centroid >25 m from both layers—produced 429 candidate centroids for manual review. A centroid is not the entire cluster; these are not proven gaps or danger locations.
- **Model sensitivity:** the six tested settings found between 875 and 2,804 clusters, and 2025 recurrence ranged from 16.94% to 67.74%. The primary setting is one transparent view, not a unique correct answer.
- **Exposure and causality:** no pedestrian-exposure denominator is included. Counts do not measure personal risk, explain causes, or grade streets.

## Secondary area comparison

- A separate 2022–2025 area comparison put 14,267/33,844 events within 10 m of current priority lines (42.2%). Its descriptive casualties-per-100-current-centerline-mile ratio was 6.26×. Crash points are not joined to street segments and the comparison is not exposure-adjusted; see `research/results.md`. It is not the primary cluster result.

## Separate street-imagery appendix

- **Street imagery:** 13 KartaView photos from eight sampled priority corridors in four boroughs were run through YOLO26n, with a two-frame-per-corridor cap. Eleven usable frames received one-reviewer image-level reference labels. Car presence was detected in 10/11 positive frames; traffic-light presence was detected in 6/7. One visible cyclist was missed. There is still no matched non-priority image sample, so the visual-feature comparison is inconclusive.

## Real sources

- NYPD Motor Vehicle Collisions — Crashes: [`h9gi-nx95`](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95)
- NYC DOT VZV Priority Corridors: [`36nr-7fbp`](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp)
- NYC DOT VZV Priority Intersections: [`tmt9-43em`](https://data.cityofnewyork.us/Transportation/VZV-Priority-Intersections/tmt9-43em)
- NYC Street Centerline: [`inkn-q76z`](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z)
- KartaView public photo API and [CC BY-SA 4.0 terms](https://kartaview.org/terms). Credit: `© Grab and KartaView Contributors`.
- Official [YOLO26n ONNX model release](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.onnx), pretrained on COCO; model license AGPL-3.0.

## Reproduce and inspect

- `research/dbscan_report.md`: full cluster analysis report, six-setting sensitivity, 2025 holdout method, and limitations.
- `research/analyze_crash_clusters.py`: retrieves the real Socrata crash and DOT layers, projects to EPSG:2263, runs six DBSCAN settings, holds out 2025, and writes CSV/GeoJSON outputs. Raw API responses are cached under ignored `research/raw/`.
- `research/build_dbscan_report.py`: regenerates the report and `dbscan_summary.json` from the saved CSV/GeoJSON outputs.
- `research/dbscan_primary.geojson`: the pre-filtered 1,127-centroid 75 m / minimum 5 layer loaded by the site map.
- `research/dbscan_clusters.geojson`: cluster-centroid outputs for all six model settings; offered as the full research download.
- `research/dbscan_sensitivity.csv`, `research/dbscan_cluster_detail.csv`, and `research/dbscan_metadata.json`: sensitivity results, per-cluster details, query provenance, and method settings.
- `research/recommendation.md`: independent methods recommendation and public-value framing.
- `research/results.md`: crash-analysis method, results, sources, and limitations.
- `research/analyze_nyc_safety.py`: script that downloads current source data and computes the crash summary.
- `research/imagery-results.md`: street-imagery pilot method and interpretation.
- `research/kartaview_coverage.py`: repeatable coverage sampling script.
- `research/kartaview_coverage_points.csv` and `research/kartaview_coverage_summary.json`: recorded pilot observations.
- `research/vision_sample.json`: pinned photo IDs, sequence IDs, capture dates, coordinates, and image URLs.
- `research/run_vision_pilot.py`: runs the official YOLO26n ONNX model on that pinned sample; downloads and SHA-256-checks the model automatically. Use `--refresh` to create a new live API sample (existing manual labels then need to be redone).
- `research/vision_manual_review.json`, `research/validate_vision_pilot.py`, and `research/vision_validation.json`: manual class-presence labels and the image-level validation calculations.
- `research/vision_detections.csv`: per-image predictions and human reference labels.

Install the research dependencies from `research/requirements.txt`, then run `python research/run_vision_pilot.py` followed by `python research/validate_vision_pilot.py`. The model file and downloaded photos stay in ignored local folders; metadata, labels, and results are stored in the project. KartaView image availability is volunteer-contribution dependent. The model cannot recognize crosswalks, bike lanes, or bike-lane obstructions, and the small single-reviewer check does not validate exact counts or bounding boxes.

## Preview locally

Serve the sibling `../site` directory with any static HTTP server, then open its local URL. The interactive map needs internet access for NYC Open Data, Leaflet, and OpenStreetMap tiles.
