# NYC pedestrian-harm and corridor comparison

**Query date:** 2026-11-30  
**Study period:** 2022-01-01 through 2025-12-31 (four complete calendar years; end bound exclusive at 2026-01-01).

## Question and answer

The original question asks whether *visible* street features differ between high-crash and comparison corridors. NYC DOT’s 2023 Borough Pedestrian Safety Action Plans report 2017–2021 KSI as the designation reference period. This follow-up window (2022–2025) is after that period. Crash and roadway records alone do not contain imagery, so the crash analysis cannot answer the visual question. A separate, small KartaView/YOLO image pilot is now reported in `imagery-results.md`; it does not contain matched images from comparison streets and cannot establish a visual difference between corridor groups. The crash analysis answers a narrower, verified question: how do police-reported pedestrian-injury/death crash counts compare inside versus outside a 10 m buffer around current NYC DOT pedestrian-KSI priority lines, and how do those counts compare with the constructed centerline mileage inside versus outside the same buffers?

**Observed result:** among 33,844 geocoded police-reported crash events involving at least one pedestrian injury or death, 14,267 (42.2%) had a crash point within 10 m of a current official priority-corridor line. The 10 m buffers intersected 669.6 of 6,435.8 constructed street-centerline miles (10.4%). Dividing casualties in each crash-point group by centerline mileage in the corresponding buffer group gives 2,221.8 casualties per 100 miles inside the buffers and 354.8 outside; the crude ratio is 6.26. Crash points were not snapped to or joined to individual street centerlines, so the outside-buffer crash group should not be read as observed crashes on the mileage in the outside-buffer denominator. This is a descriptive proximity comparison, not a street-level or causal rate.

The 14,876 casualties (people injured or killed) near priority lines are 42.1% of the 35,337 casualties in all included crash events. The 42.2% figure above is the share of crash events, a distinct measure.

## Method

1. Download NYPD crash rows from `h9gi-nx95` for complete calendar years 2022–2025 where coordinates are present and nonzero, and at least one pedestrian was reported injured or killed. This is a post-2017–2021 follow-up window.
2. Download all current NYC DOT VZV Priority Corridor line features (`36nr-7fbp`). NYC DOT describes these as corridors selected by pedestrian killed-or-severely-injured cases per mile until they account for half of each borough’s pedestrian KSI.
3. Download current NYC Street Centerline records (`inkn-q76z`) filtered to constructed streets (`status = 2`, `rw_type = 1`). Convert geometries to EPSG:2263 and calculate length in U.S. survey feet, then miles.
4. Buffer the official corridor network by 10 m. Count each qualifying crash event and its recorded pedestrian casualties once if its location falls inside the buffer. Clip centerline lengths to the same buffer to calculate the corridor-adjacent mileage denominator; all remaining constructed street mileage is the comparison denominator.
5. Report descriptive four-year counts and casualties per 100 current centerline miles. No inferential model or causal claim is made.

## Results

| Measure | Crash points / centerline mileage within buffers | Crash points / centerline mileage outside buffers |
|---|---:|---:|
| Qualifying crash events | 14,267 | 19,577 |
| Share of all geocoded crash events | 42.2% | 57.8% |
| Pedestrians injured | 14,684 | 20,212 |
| Pedestrians killed | 192 | 249 |
| Share of all pedestrian casualties | 42.1% | 57.9% |
| Current centerline miles | 669.6 | 5,766.2 |
| Injured or killed per 100 centerline miles (four years) | 2221.8 | 354.8 |

## Limits

- Crash locations are classified only by whether each crash point falls within 10 m of any priority line; they are not snapped or joined to an individual street segment. A point outside the buffers is not necessarily located on a centerline street.
- The denominator is constructed centerline length clipped inside or outside the buffers. The crash-point group and mileage group are spatially related by buffer classification but are not a crash-to-street matched dataset. These are not "priority streets" versus "other streets" rates.
- This is not a matched comparison: the outside-buffer geography includes all other constructed street mileage, with different boroughs, road types, speeds, uses and traffic volumes.
- No vehicle or pedestrian exposure denominator is available here; the rate is per current centerline mile, not per person, trip, or vehicle-mile.
- Ten-meter proximity can count crashes at an intersection beside a priority corridor as corridor-adjacent. Crash coordinates are police-reported and may be revised.
- Current roadway length is used as the denominator for the whole historical window; network changes during the four-year period are not modeled.
- The NYPD dataset flags pedestrian injury or death; it does not provide the official DOT severe-injury KSI classification used to select the priority corridors.
- A separate image pilot ran YOLO26n on 13 real KartaView frames from eight priority corridors in four boroughs; 11 readable frames received manual class-presence checks. It found cars in 10/11 frames with visible cars and traffic lights in 6/7 frames with visible signals, but missed a cyclist. These are small, single-reviewer checks, not validated object counts or box accuracy. No matched comparison-corridor images were available, so the visual-feature difference remains **inconclusive**. See `imagery-results.md` and `vision_validation.json` for methods, labels, and limits.

## Sources

- [NYPD Motor Vehicle Collisions — Crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95) — police-reported events; preliminary and subject to revision.
- [NYC DOT VZV Priority Corridors](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp) — current official corridor line features, monthly updated; the [2023 Borough Pedestrian Safety Action Plan update](https://www.nyc.gov/html/dot/downloads/pdf/ped-safety-action-plan-update-2023.pdf) reports the 2017–2021 designation reference period.
- [NYC Street Centerline (CSCL)](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z) — constructed roadway centerline geometry and road attributes.
- [CSCL roadway type metadata](https://data.cityofnewyork.us/api/views/exjm-f27b/files/cba8af99-6cd5-49fd-9019-b4a6c2d9dff7?download=true&filename=Centerline.pdf) — `RW_TYPE=1` means street.

Reproduce with `python research/analyze_nyc_safety.py` in an environment with requests, pandas, GeoPandas, and Shapely. Raw source responses are cached under `research/raw/` and should not be committed; the script fetches them again when rerun.
