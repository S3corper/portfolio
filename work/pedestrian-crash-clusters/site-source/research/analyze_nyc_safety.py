"""Reproduce a descriptive four-year NYC pedestrian-crash/corridor comparison.

All records are fetched from NYC Open Data. This script intentionally does not
create synthetic observations. It compares police-reported crash locations to
official DOT priority-corridor lines and uses the current constructed-street
centerline mileage as a simple exposure denominator.
"""
from __future__ import annotations

import json
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from shapely.geometry import Point, shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research"
RAW = OUT / "raw"
START_DATE = "2022-01-01"
END_EXCLUSIVE = "2026-01-01"
QUERY_DATE = date.today().isoformat()
CRASH_ID = "h9gi-nx95"
CORRIDOR_ID = "36nr-7fbp"
STREET_ID = "inkn-q76z"
BUFFER_M = 10.0
MILES_PER_FOOT = 1 / 5280


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=7,
        connect=7,
        read=7,
        status=7,
        backoff_factor=1.2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.headers.update({"Accept": "application/json", "User-Agent": "MUSA6950-NYC-street-safety-research/1.0"})
    return session


def fetch_all(session: requests.Session, resource: str, params: dict, limit: int = 50000) -> list[dict]:
    """Fetch all rows with stable ID order, paging around the API row cap."""
    rows: list[dict] = []
    offset = 0
    while True:
        query = dict(params)
        query["$limit"] = limit
        query["$offset"] = offset
        response = session.get(f"https://data.cityofnewyork.us/resource/{resource}.json", params=query, timeout=(20, 180))
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, list):
            raise RuntimeError(f"Unexpected API response for {resource}: {page}")
        rows.extend(page)
        print(f"Fetched {resource}: {len(rows):,} rows", flush=True)
        if len(page) < limit:
            break
        offset += limit
        time.sleep(0.25)
    return rows


def fetch_geojson(session: requests.Session, url: str) -> dict:
    response = session.get(url, timeout=(20, 180))
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise RuntimeError(f"Unexpected GeoJSON response from {url}")
    return data


def dump_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    session = make_session()
    query_time = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Use only police-reported collisions with at least one pedestrian injured
    # or killed, valid NYC coordinates, and the fixed 2022–2025 window.
    crash_where = (
        f"crash_date >= '{START_DATE}T00:00:00' AND crash_date < '{END_EXCLUSIVE}T00:00:00' "
        "AND latitude IS NOT NULL AND longitude IS NOT NULL "
        "AND latitude != '0' AND longitude != '0' "
        "AND (number_of_pedestrians_injured > 0 OR number_of_pedestrians_killed > 0)"
    )
    crash_params = {
        "$select": "collision_id,crash_date,borough,latitude,longitude,number_of_pedestrians_injured,number_of_pedestrians_killed",
        "$where": crash_where,
        "$order": "collision_id",
    }
    crash_cache = RAW / "pedestrian_harm_crashes.json"
    if crash_cache.exists():
        crashes = json.loads(crash_cache.read_text(encoding="utf-8"))
        print(f"Using cached real crash rows: {len(crashes):,}", flush=True)
    else:
        crashes = fetch_all(session, CRASH_ID, crash_params)
        dump_json(crash_cache, crashes)

    corridor_cache = RAW / "priority_corridors.geojson"
    if corridor_cache.exists():
        corridors_geojson = json.loads(corridor_cache.read_text(encoding="utf-8"))
    else:
        corridors_geojson = fetch_geojson(
            session,
            f"https://data.cityofnewyork.us/resource/{CORRIDOR_ID}.geojson?$limit=250",
        )
        dump_json(corridor_cache, corridors_geojson)

    # Current centerline network used only as a mileage denominator. Restrict
    # to constructed streets (not paper streets, highways, ramps, paths, etc.).
    street_params = {
        "$select": "the_geom,physicalid,boroughcode,posted_speed,bike_lane,segmentlength,status,rw_type",
        "$where": "status = '2' AND rw_type = '1'",
        "$order": "physicalid",
    }
    street_cache = RAW / "constructed_street_centerlines.json"
    if street_cache.exists():
        streets = json.loads(street_cache.read_text(encoding="utf-8"))
        print(f"Using cached real centerline rows: {len(streets):,}", flush=True)
    else:
        streets = fetch_all(session, STREET_ID, street_params)
        dump_json(street_cache, streets)

    # Cached crash rows may have been collected on a wider interval for the
    # public map. Filter them to the post-plan comparison window here.
    crashes = [
        row for row in crashes
        if START_DATE <= str(row.get("crash_date", ""))[:10] < END_EXCLUSIVE
        and row.get("latitude") not in (None, "", "0")
        and row.get("longitude") not in (None, "", "0")
        and (float(row.get("number_of_pedestrians_injured") or 0) > 0
             or float(row.get("number_of_pedestrians_killed") or 0) > 0)
    ]

    # Convert the GeoJSON geometries to NYC State Plane feet (EPSG:2263) for
    # a transparent metric buffer and centerline-mile calculation.
    corridor_gdf = gpd.GeoDataFrame(
        {"geometry": [shape(f["geometry"]) for f in corridors_geojson["features"]]},
        crs="EPSG:4326",
    ).to_crs("EPSG:2263")
    street_gdf = gpd.GeoDataFrame(
        [{**row, "geometry": shape(row.pop("the_geom"))} for row in streets],
        crs="EPSG:4326",
    ).to_crs("EPSG:2263")
    crash_gdf = gpd.GeoDataFrame(
        crashes,
        geometry=[Point(float(r["longitude"]), float(r["latitude"])) for r in crashes],
        crs="EPSG:4326",
    ).to_crs("EPSG:2263")

    # The crash dataset geocodes events to a reported point. A 10 m corridor
    # buffer is the project’s explicit proximity rule; it can include nearby
    # intersections, so findings are described as corridor-adjacent.
    buffer_ft = BUFFER_M * 3.280839895
    corridor_buffers = corridor_gdf.geometry.buffer(buffer_ft)
    street_lengths_ft = street_gdf.geometry.length
    total_miles = float(street_lengths_ft.sum() * MILES_PER_FOOT)

    # Query each small corridor buffer against spatial indexes. This avoids
    # testing every one of the 99k roadway segments against one city-sized
    # MultiPolygon and makes the overlay practical on a student laptop.
    street_pairs = street_gdf.sindex.query(corridor_buffers.to_numpy(), predicate="intersects")
    buffer_to_street: dict[int, list[int]] = {}
    for buffer_index, street_index in zip(street_pairs[0], street_pairs[1]):
        buffer_to_street.setdefault(int(street_index), []).append(int(buffer_index))
    priority_lengths_ft = pd.Series(0.0, index=street_gdf.index)
    candidate_count = len(buffer_to_street)
    print(f"Spatial index found {candidate_count:,} nearby centerlines; clipping candidates…", flush=True)
    for n, (street_index, buffer_indices) in enumerate(buffer_to_street.items(), start=1):
        # Merge only the few corridor buffers touching this street segment.
        local_buffer = unary_union([corridor_buffers.iloc[i] for i in sorted(set(buffer_indices))])
        priority_lengths_ft.loc[street_index] = street_gdf.geometry.iloc[street_index].intersection(local_buffer).length
        if n % 5000 == 0:
            print(f"Clipped {n:,}/{candidate_count:,} centerlines", flush=True)
    priority_lengths_ft = priority_lengths_ft.clip(lower=0).clip(upper=street_lengths_ft)
    priority_miles = float(priority_lengths_ft.sum() * MILES_PER_FOOT)
    comparison_miles = max(0.0, total_miles - priority_miles)

    # Query points against individual buffers too, then unique crash rows so
    # overlapping line buffers do not double-count an event.
    crash_pairs = crash_gdf.sindex.query(corridor_buffers.to_numpy(), predicate="contains")
    priority_point_indices = set(map(int, crash_pairs[1]))
    crash_is_priority = pd.Series(crash_gdf.index.isin(priority_point_indices), index=crash_gdf.index)
    crash_priority = crash_gdf.loc[crash_is_priority]
    crash_comparison = crash_gdf.loc[~crash_is_priority]

    def summary(frame: gpd.GeoDataFrame, miles: float) -> dict:
        crash_n = int(len(frame))
        injured = int(pd.to_numeric(frame["number_of_pedestrians_injured"], errors="coerce").fillna(0).sum())
        killed = int(pd.to_numeric(frame["number_of_pedestrians_killed"], errors="coerce").fillna(0).sum())
        casualties = injured + killed
        return {
            "crash_events": crash_n,
            "pedestrians_injured": injured,
            "pedestrians_killed": killed,
            "pedestrian_casualties": casualties,
            "current_centerline_miles": round(miles, 1),
            "injury_crashes_per_100_centerline_miles_4yr": round(crash_n / miles * 100, 1) if miles else None,
            "pedestrian_casualties_per_100_centerline_miles_4yr": round(casualties / miles * 100, 1) if miles else None,
        }

    priority_result = summary(crash_priority, priority_miles)
    comparison_result = summary(crash_comparison, comparison_miles)
    total_result = summary(crash_gdf, total_miles)
    ratio = None
    if priority_result["pedestrian_casualties_per_100_centerline_miles_4yr"] and comparison_result["pedestrian_casualties_per_100_centerline_miles_4yr"]:
        ratio = round(
            priority_result["pedestrian_casualties_per_100_centerline_miles_4yr"]
            / comparison_result["pedestrian_casualties_per_100_centerline_miles_4yr"],
            2,
        )

    source_info = {
        "query_timestamp_utc": query_time,
        "query_date": QUERY_DATE,
        "study_period_start_inclusive": START_DATE,
        "study_period_end_exclusive": END_EXCLUSIVE,
        "crashes_dataset": f"https://data.cityofnewyork.us/resource/{CRASH_ID}.json",
        "priority_corridors_dataset": f"https://data.cityofnewyork.us/resource/{CORRIDOR_ID}.geojson",
        "street_centerline_dataset": f"https://data.cityofnewyork.us/resource/{STREET_ID}.json",
        "crash_filter": crash_where,
        "street_filter": "status = '2' AND rw_type = '1' (constructed streets only)",
        "proximity_rule": f"Crash point or street-centerline length within {BUFFER_M:g} m of an official priority-corridor geometry counts as priority/corridor-adjacent.",
        "corridor_features": len(corridors_geojson["features"]),
        "crash_rows_downloaded": len(crashes),
        "constructed_street_segments_downloaded": len(streets),
        "valid_crash_points": len(crash_gdf),
        "invalid_coordinates_dropped": len(crashes) - len(crash_gdf),
    }
    result = {
        "study_period": {"start_date": START_DATE, "end_date": "2025-12-31", "query_date": QUERY_DATE},
        "classification": "Priority corridors are the current official NYC DOT VZV pedestrian KSI lines. NYC DOT's 2023 plan reports 2017–2021 as its KSI reference period; crashes here are an independent 2022–2025 follow-up. Crash events are classified by point-in-buffer; centerline mileage is clipped inside/outside the same buffer. Crash points are not snapped or joined to individual street segments, so this is not a matched crash-to-street comparison.",
        "buffer_meters": BUFFER_M,
        "priority_corridors": priority_result,
        "other_constructed_streets": comparison_result,
        "all_constructed_streets": total_result,
        "priority_to_comparison_casualty_rate_ratio": ratio,
        "source_info": source_info,
        "interpretation": "A descriptive proximity comparison of police-reported pedestrian-injury crashes against current street-centerline length. It is not an image-based feature audit, traffic-exposure-adjusted risk estimate, matched comparison, or causal analysis.",
    }
    dump_json(OUT / "findings_raw.json", result)

    # This is a defensible result on real police/roadway data, but it is not a
    # CV result. Preserve that distinction in the browser-facing data contract.
    findings = {
        "study_period": {"start_date": START_DATE, "end_date": "2025-12-31", "query_date": QUERY_DATE},
        "answer": f"In 2022–2025, {priority_result['crash_events']:,} of {len(crashes):,} geocoded police-reported pedestrian-injury/death crash events ({priority_result['crash_events']/len(crashes)*100:.1f}%) had a crash point within 10 m of a current NYC DOT Priority Corridor line. The buffers intersect {priority_miles/total_miles*100:.1f}% of constructed centerline mileage and contain {priority_result['pedestrian_casualties']:,} of {total_result['pedestrian_casualties']:,} recorded pedestrian casualties ({priority_result['pedestrian_casualties']/total_result['pedestrian_casualties']*100:.1f}%). Casualties per 100 miles of centerline are {priority_result['pedestrian_casualties_per_100_centerline_miles_4yr']:.1f} inside the buffers and {comparison_result['pedestrian_casualties_per_100_centerline_miles_4yr']:.1f} outside (crude {ratio:.2f}× ratio). Crash points are not snapped or joined to street segments, so this descriptive proximity comparison is not a street-level or causal rate.",
        "scope": "Descriptive 10 m proximity comparison over 2022–2025, following NYC DOT's 2017–2021 KSI reference period. Crash events are grouped by point-in-buffer; mileage is grouped by centerline length inside or outside the same buffers. Crash points are not joined to centerlines, so groups are not matched crash-to-street denominators. No borough, speed, road-type, or traffic-volume matching; no causal or visual-feature conclusion.",
        "metrics": [
            {"label": "Pedestrian-injury/death crash events", "priority_value": priority_result["crash_events"], "comparison_value": comparison_result["crash_events"], "unit": "events (four years)", "caveat": "Crash points within 10 m of official corridor lines versus outside; points are not snapped to street centerlines."},
            {"label": "Pedestrians injured or killed", "priority_value": priority_result["pedestrian_casualties"], "comparison_value": comparison_result["pedestrian_casualties"], "unit": "people (four years)", "caveat": "Police-reported totals; records can be revised."},
            {"label": "Share of four-year pedestrian-harm crash events", "priority_value": round(priority_result["crash_events"] / len(crashes) * 100, 1), "comparison_value": round(comparison_result["crash_events"] / len(crashes) * 100, 1), "unit": "percent", "caveat": "Events are classified by 10 m proximity to corridor lines; these are counts, not exposure-adjusted rates."},
            {"label": "Share of four-year pedestrian casualties", "priority_value": round(priority_result["pedestrian_casualties"] / total_result["pedestrian_casualties"] * 100, 1), "comparison_value": round(comparison_result["pedestrian_casualties"] / total_result["pedestrian_casualties"] * 100, 1), "unit": "percent", "caveat": "Counts reflect geocoded police-reported events; no travel-exposure denominator."},
            {"label": "Casualties per 100 centerline miles", "priority_value": priority_result["pedestrian_casualties_per_100_centerline_miles_4yr"], "comparison_value": comparison_result["pedestrian_casualties_per_100_centerline_miles_4yr"], "unit": "people per 100 centerline miles over four years", "caveat": "Crash points are grouped inside/outside buffers; centerline lengths are clipped inside/outside those buffers. Crash events are not joined to individual streets. Not exposure-adjusted or matched."},
        ],
        "sources": [
            {"name": "NYPD Motor Vehicle Collisions — Crashes", "url": f"https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/{CRASH_ID}"},
            {"name": "NYC DOT VZV Priority Corridors", "url": f"https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/{CORRIDOR_ID}"},
            {"name": "NYC Street Centerline (CSCL)", "url": f"https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/{STREET_ID}"},
            {"name": "NYC DOT 2023 Borough Pedestrian Safety Action Plan update", "url": "https://www.nyc.gov/html/dot/downloads/pdf/ped-safety-action-plan-update-2023.pdf"},
        ],
        "visual_result": {
            "answer": "A small YOLO26n model pilot ran on 13 real street photos. The comparison of visible features between priority and lower-crash streets remains inconclusive because there is no matched comparison-photo sample.",
            "method": "The separate imagery study screened coverage in 10 priority corridors, selected up to two recent frames from distinct KartaView sequences per covered corridor, ran official YOLO26n ONNX on 13 frames, and manually checked class presence in 11 readable frames.",
            "coverage": "13 frames from 8 of 10 sampled priority corridors, covering the Bronx, Brooklyn, Manhattan, and Queens. Both selected Staten Island lines had no nearby image. Two frames with severe glare or blur were excluded from the manual reference check.",
            "limitations": "Manual image-level checks found cars in 10/11 readable frames and traffic lights in 6/7 frames where present; one cyclist was missed. These small, single-reviewer checks do not verify counts or box overlap. Images are mostly historical; there is no matched lower-crash image sample. YOLO's COCO model cannot label crosswalks, bike lanes, or blocked bike lanes. No visual-feature difference between corridor groups can be concluded.",
            "source": "KartaView",
            "url": "https://kartaview.org/",
        },
    }
    dump_json(OUT / "findings.json", findings)

    report = f"""# NYC pedestrian-harm and corridor comparison

**Query date:** {QUERY_DATE}  
**Study period:** {START_DATE} through 2025-12-31 (four complete calendar years; end bound exclusive at {END_EXCLUSIVE}).

## Question and answer

The original question asks whether *visible* street features differ between high-crash and comparison corridors. NYC DOT’s 2023 Borough Pedestrian Safety Action Plans report 2017–2021 KSI as the designation reference period. This follow-up window (2022–2025) is after that period. Crash and roadway records alone do not contain imagery, so this analysis cannot answer the visual question or report computer-vision findings. It does answer a narrower, verified question: how do police-reported pedestrian-injury/death crash counts compare inside versus outside a 10 m buffer around current NYC DOT pedestrian-KSI priority lines, and how do those counts compare with the constructed centerline mileage inside versus outside the same buffers?

**Observed result:** among {len(crashes):,} geocoded police-reported crash events involving at least one pedestrian injury or death, {priority_result['crash_events']:,} ({priority_result['crash_events']/len(crashes)*100:.1f}%) had a crash point within {BUFFER_M:g} m of a current official priority-corridor line. The buffers intersected {priority_miles:,.1f} of {total_miles:,.1f} constructed street-centerline miles ({priority_miles/total_miles*100:.1f}%). Casualties per 100 miles of centerline are {priority_result['pedestrian_casualties_per_100_centerline_miles_4yr']} inside the buffers and {comparison_result['pedestrian_casualties_per_100_centerline_miles_4yr']} outside; the crude ratio is {ratio}. Crash points were not snapped to or joined to street centerlines, so this is not a street-level or causal rate.

Of the {total_result['pedestrian_casualties']:,} pedestrian casualties (people injured or killed), {priority_result['pedestrian_casualties']:,} ({priority_result['pedestrian_casualties']/total_result['pedestrian_casualties']*100:.1f}%) were in the priority-adjacent group. The 42.2% figure is the share of crash events; the casualty share is 42.1%.

## Method

1. Download NYPD crash rows from `h9gi-nx95` for complete calendar years 2022–2025 where coordinates are present and nonzero, and at least one pedestrian was reported injured or killed. This is a post-2017–2021 follow-up window.
2. Download all current NYC DOT VZV Priority Corridor line features (`36nr-7fbp`). NYC DOT describes these as corridors selected by pedestrian killed-or-severely-injured cases per mile until they account for half of each borough’s pedestrian KSI.
3. Download current NYC Street Centerline records (`inkn-q76z`) filtered to constructed streets (`status = 2`, `rw_type = 1`). Convert geometries to EPSG:2263 and calculate length in U.S. survey feet, then miles.
4. Buffer the official corridor network by 10 m. Count each qualifying crash event and its recorded pedestrian casualties once if its location falls inside the buffer. Clip centerline lengths to the same buffer to calculate the corridor-adjacent mileage denominator; all remaining constructed street mileage is the comparison denominator.
5. Report descriptive four-year counts and casualties per 100 current centerline miles. No inferential model or causal claim is made.

## Results

| Measure | Crash points / centerline mileage within buffers | Crash points / centerline mileage outside buffers |
|---|---:|---:|
| Qualifying crash events | {priority_result['crash_events']:,} | {comparison_result['crash_events']:,} |
| Share of geocoded crash events | {priority_result['crash_events']/len(crashes)*100:.1f}% | {comparison_result['crash_events']/len(crashes)*100:.1f}% |
| Pedestrians injured | {priority_result['pedestrians_injured']:,} | {comparison_result['pedestrians_injured']:,} |
| Pedestrians killed | {priority_result['pedestrians_killed']:,} | {comparison_result['pedestrians_killed']:,} |
| Share of pedestrian casualties | {priority_result['pedestrian_casualties']/total_result['pedestrian_casualties']*100:.1f}% | {comparison_result['pedestrian_casualties']/total_result['pedestrian_casualties']*100:.1f}% |
| Current centerline miles | {priority_miles:,.1f} | {comparison_miles:,.1f} |
| Injured or killed per 100 centerline miles (four years) | {priority_result['pedestrian_casualties_per_100_centerline_miles_4yr']} | {comparison_result['pedestrian_casualties_per_100_centerline_miles_4yr']} |

## Limits

- Crash locations are classified only by whether each point falls within 10 m of any priority line; they are not snapped or joined to an individual street segment. A point outside the buffers is not necessarily located on a centerline street.
- The denominator is constructed centerline length clipped inside or outside the buffers. The crash-point group and mileage group are not a matched crash-to-street dataset. These are not "priority streets" versus "other streets" rates.
- This is not a matched comparison: the outside-buffer geography includes all other constructed street mileage. Groups are not matched by borough, posted speed, functional road class, or traffic volume.
- No vehicle or pedestrian exposure denominator is available here; the rate is per current centerline mile, not per person, trip, or vehicle-mile.
- Ten-meter proximity can count crashes at an intersection beside a priority corridor as corridor-adjacent. Crash coordinates are police-reported and may be revised.
- Current roadway length is used as the denominator for the whole historical window; network changes during the four-year period are not modeled.
- The NYPD dataset flags pedestrian injury or death; it does not provide the official DOT severe-injury KSI classification used to select the priority corridors.
- No street images, image labels, AI detections, or manually rated design features were used in this crash calculation. The separate image pilot does not change the crash rates or explain why any crash occurred.

## Separate visual-imagery pilot conclusion

The visual-feature comparison remains **inconclusive** because no matched comparison-corridor photo sample is available. A separate study ran YOLO26n on 13 real KartaView frames from eight priority corridors in four boroughs and manually checked 11 readable frames. It found cars in 10/11 frames where cars were visible and traffic lights in 6/7 frames with a visible signal; it missed one visible cyclist. These are small, single-reviewer image-level checks, not validated object counts or bounding-box overlap. Most images are historical, and the COCO model cannot detect crosswalks or bike lanes. See `imagery-results.md` and `vision_validation.json` for the full separate study.

## Sources

- [NYPD Motor Vehicle Collisions — Crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/{CRASH_ID}) — police-reported events; preliminary and subject to revision.
- [NYC DOT VZV Priority Corridors](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/{CORRIDOR_ID}) — current official corridor line features, monthly updated; the [2023 Borough Pedestrian Safety Action Plan update](https://www.nyc.gov/html/dot/downloads/pdf/ped-safety-action-plan-update-2023.pdf) reports the 2017–2021 designation reference period.
- [NYC Street Centerline (CSCL)](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/{STREET_ID}) — constructed roadway centerline geometry and road attributes.
- [NYC DOT 2023 Borough Pedestrian Safety Action Plans](https://www.nyc.gov/html/dot/downloads/pdf/ped-safety-action-plan-update-2023.pdf) — lists 2017–2021 pedestrian KSI for the corridor plan update.

Reproduce with `python research/analyze_nyc_safety.py` in an environment with requests, pandas, GeoPandas, and Shapely. Raw source responses are cached under `research/raw/` and should not be committed; the script fetches them again when rerun.
"""
    (OUT / "results.md").write_text(report, encoding="utf-8")
    print(json.dumps({"priority": priority_result, "other": comparison_result, "all": total_result, "ratio": ratio, "sources": source_info}, indent=2))


if __name__ == "__main__":
    main()
