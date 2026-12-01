# Street-image audit at candidate crash centroids

## Research question

What common street objects can a pretrained computer-vision model find in real street photos near the 429 recurring-crash candidate centroids, and what does it miss?

This image audit adds context to the crash-cluster map. It does not decide whether a location is dangerous, compare candidate locations with safer streets, or show that a feature caused a crash.

## Real data and how the 13 photos were selected

- **Crash-cluster candidates:** NYC motor-vehicle crash records were clustered in the project's DBSCAN analysis. The strict screen retained 429 centroids with crashes in at least two training years, at least one nearby 2025 event, and more than 25 m from the current DOT priority layers.
- **Street imagery:** real photos and GPS/time metadata from the [KartaView public photo API](https://api.kartaview.org/2.0/photo/), credited to Grab and KartaView contributors under [CC BY-SA 4.0](https://kartaview.org/terms).
- **Candidate search:** the saved search checked all 429 candidate centroids within 100 m. It returned 1,883 photo-to-centroid matches, covering 326 photo-bearing clusters. Distances were recomputed from photo and centroid coordinates using the Haversine formula.
- **Gallery selection:** one image from each of 13 distinct candidate centroids and 13 distinct KartaView sequences. We visually screened the source frames to exclude wrapped 360-degree projections and unusably unclear views, and favored ordinary forward-facing street/intersection scenes. This is a small purposive sample—not a random sample of all 429 centroids or New York streets.

Every gallery image is within 100 m of its linked centroid. The distances range from 3.2 m to 81.1 m. Capture dates range from 2018 to 2026; most photos are from 2018–2019. Each image is historical context and may not show the street when a crash occurred.

| Photo ID | Candidate centroid | Nearby street name from crash cluster | Capture date | Photo-to-centroid distance | YOLO boxes returned |
|---|---:|---|---|---:|---|
| 2633535896 | #42 | WEST 39 STREET / 7 AVENUE | 2026-09-02 | 81.1 m | 3 cars, 2 persons, 1 traffic light |
| 2634631441 | #330 | FLATLANDS AVENUE / UTICA AVENUE | 2026-08-19 | 25.3 m | 2 buses, 4 cars, 2 trucks |
| 328330847 | #44 | WEST 125 STREET / 7 AVENUE | 2018-11-02 | 35 m | 6 persons, 1 truck, 4 traffic lights, 3 cars, 1 bus |
| 369727419 | #194 | ADAMS STREET / TILLARY STREET | 2019-03-13 | 11.8 m | 6 cars, 2 persons, 1 traffic light |
| 334461409 | #744 | EAST 101 STREET / MADISON AVENUE | 2018-12-05 | 14.3 m | 12 cars |
| 366689635 | #316 | WEST 36 STREET | 2019-03-05 | 7.7 m | 4 cars, 1 bus, 7 persons, 3 traffic lights |
| 364932855 | #1102 | 9 AVENUE | 2019-02-28 | 4.1 m | 3 cars, 3 traffic lights |
| 364369361 | #117 | LAFAYETTE STREET / GRAND STREET | 2019-02-26 | 32.4 m | 1 truck, 1 car, 1 traffic light, 1 person |
| 334246939 | #999 | GARNET STREET / SMITH STREET | 2018-12-04 | 32.1 m | 2 cars, 1 person, 1 truck |
| 363235055 | #147 | EAST 43 STREET / LEXINGTON AVENUE | 2019-02-22 | 52.6 m | 1 traffic light, 1 car |
| 295759631 | #109 | 170 STREET / JAMAICA AVENUE | 2018-08-06 | 3.9 m | 4 cars, 4 persons, 1 traffic light |
| 334958573 | #784 | GRAND STREET / CHRYSTIE STREET | 2018-12-06 | 53 m | 8 cars, 2 trucks, 5 persons, 1 bicycle |
| 317837955 | #175 | WEST 56 STREET / AVENUE OF THE AMERICAS | 2018-10-03 | 3.2 m | 7 cars, 1 bicycle, 8 persons, 2 trucks |

## Model and manual check

We ran the same official [YOLO26n ONNX model](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.onnx), pretrained on COCO, with ONNX Runtime 1.32.0 on CPU. The input was letterboxed to 640 × 640 pixels. We used a 0.25 confidence threshold. We did not fine-tune the model on New York imagery.

One reviewer looked at each original, unannotated image and recorded whether a person, bicycle, car, or traffic light appeared anywhere in the frame. A predicted class counted as present if the model returned one or more boxes for it. Two images were unclear for traffic-light presence and were excluded for that class only. These scores assess image-level presence, not object counts or box overlap.

| Class | True positive | False positive | True negative | False negative | Reviewed photos | Recall |
|---|---:|---:|---:|---:|---:|---:|
| person | 9 | 0 | 3 | 1 | 13 | 90% |
| bicycle | 2 | 0 | 10 | 1 | 13 | 67% |
| car | 13 | 0 | 0 | 0 | 13 | 100% |
| traffic light | 8 | 0 | 1 | 2 | 11 | 80% |

The model found people in 9 of 10 images where a reviewer could see a person, bicycles in 2 of 3 images with a visible bicycle, and traffic lights in 8 of 10 images where a signal was visible. One clear miss is a cyclist near the crosswalk in photo 328330847. Cars appeared in all 13 selected frames and received a car box in all 13; because this sample contains no car-free photo, that result cannot measure false positives or specificity. Precision values are likewise descriptive and should not be read as citywide accuracy estimates.

## What this shows—and what it does not

The pretrained detector can put useful visual pointers on common objects—cars, people, bicycles, buses, trucks, and traffic lights—in these real images. It also misses small or distant objects, as the cyclist example shows. The site's yellow rectangles are model predictions, not confirmed hazards.

The COCO model has no specific class for a **bicyclist**, **bike lane**, **sidewalk**, **crosswalk**, or a vehicle **blocking a bike lane**. A bicycle box only means the model labeled a bicycle-shaped object; it does not establish that a rider is present. Road markings and sidewalks need a suitable street-scene segmentation model or a human audit. A detection does not indicate danger or causation.

Limitations include only 13 hand-picked photos, uneven KartaView coverage, older image dates, one-person reference labels, and no matched photo sample from lower-crash streets. Candidate centroids are approximate cluster centers rather than confirmed crash points. The displayed rates are a transparent spot-check for this small gallery, not a validated street-safety score.

### Proposed street-scene label extension (not run in this analysis)

The current YOLO26n model uses COCO object classes. Its `person` and `bicycle` boxes do not by themselves prove that the person is riding the bicycle, and it has no sidewalk or bike-lane class. To add the requested labels without pretending the COCO model already knows them, the project now includes `run_street_labels.py`. It loads the public `facebook/mask2former-swin-large-mapillary-vistas-semantic` checkpoint and writes pixel masks for Mapillary Vistas class 20 (`Bicyclist`), 7 (`Bike Lane`), and 15 (`Sidewalk`). These are semantic regions, not YOLO bounding boxes.

The public checkpoint is large (about 866 MB), and Transformers was not installed in the analysis environment, so the script has not been run and no NYC mask or result is presented here. A next analysis should run it on the actual KartaView sample, visually review each mask, and compare a hand-labeled subset before discussing corridor patterns. See the [Mask2Former checkpoint](https://huggingface.co/facebook/mask2former-swin-large-mapillary-vistas-semantic), the [Mapillary Vistas dataset paper](https://openaccess.thecvf.com/content_ICCV_2017/html/Neuhold_The_Mapillary_Vistas_ICCV_2017_paper.html), and [script](run_street_labels.py).

## Reproducible project files

- centroid_gallery_13.json: the 13 photo records, GPS coordinates, dates, centroid IDs/distances, and source URLs.
- centroid_image_search.json: saved photo matches from searching all 429 candidate centroids.
- run_centroid_gallery.py: reruns YOLO26n on the frozen 13-photo sample and writes annotated previews/detections.
- centroid_gallery_13_detections.json: raw boxes, model metadata, and annotated-preview paths.
- centroid_gallery_13_manual_review.json: one-reviewer image-level reference labels for person, bicycle, car, and traffic-light presence.
- validate_centroid_gallery.py and centroid_gallery_13_validation.json: reproducible presence metrics and limitations.
- dbscan_primary.geojson and find_centroid_photos.py: strict-screen centroids and the photo-search procedure.

Street photos and derivative box overlays: © Grab and KartaView contributors, CC BY-SA 4.0. YOLO26n model: AGPL-3.0.

