"""Reproducible, token-free pilot coverage check for NYC Vision Zero corridors.

This script samples real NYC DOT corridor geometries, places three equally spaced
sample points on each selected corridor, and asks the public KartaView nearby-photo
API for real image metadata. It does not download images or claim computer-vision
predictions. Requests are deliberately limited to 30 pilot points (six corridors).
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parent
OUT_CSV = ROOT / "kartaview_coverage_points.csv"
OUT_JSON = ROOT / "kartaview_coverage_summary.json"
CORRIDORS_URL = "https://data.cityofnewyork.us/api/geospatial/36nr-7fbp?method=export&format=GeoJSON"
BOROUGHS_URL = "https://data.cityofnewyork.us/api/geospatial/gthc-hcne?method=export&format=GeoJSON"
KARTAVIEW_URL = "https://api.kartaview.org/2.0/photo/"
RADIUS_METERS = 100
POINT_FRACTIONS = (0.20, 0.50, 0.80)
SAMPLE_SEED = 6950
CORRIDORS_PER_BOROUGH = 2


def fetch_geojson(url: str) -> dict:
    response = requests.get(url, timeout=60, headers={"User-Agent": "MUSA6950-street-safety-research/1.0"})
    response.raise_for_status()
    return response.json()


def projected_midpoint(geometry):
    to_local = Transformer.from_crs("EPSG:4326", "EPSG:2263", always_xy=True).transform
    to_wgs84 = Transformer.from_crs("EPSG:2263", "EPSG:4326", always_xy=True).transform
    local = transform(to_local, geometry)
    midpoint = local.interpolate(0.5, normalized=True)
    return Point(*to_wgs84(midpoint.x, midpoint.y))


def main() -> None:
    downloaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    corridor_data = fetch_geojson(CORRIDORS_URL)
    borough_data = fetch_geojson(BOROUGHS_URL)
    boro_geometries = {
        feature["properties"]["boroname"]: shape(feature["geometry"])
        for feature in borough_data["features"]
    }

    grouped = defaultdict(list)
    for row_index, feature in enumerate(corridor_data["features"]):
        geom = shape(feature["geometry"])
        mid = projected_midpoint(geom)
        borough = next((name for name, polygon in boro_geometries.items() if polygon.covers(mid)), None)
        if borough:
            digest = hashlib.sha256(json.dumps(feature["geometry"], sort_keys=True).encode()).hexdigest()[:12]
            grouped[borough].append({"row_index": row_index, "geometry": geom, "midpoint": mid, "shape_hash": digest})

    rng = random.Random(SAMPLE_SEED)
    selected = []
    for borough in sorted(boro_geometries):
        candidates = grouped[borough]
        if len(candidates) < CORRIDORS_PER_BOROUGH:
            raise RuntimeError(f"Only {len(candidates)} priority corridors mapped to {borough}.")
        # Sampling over a length-sorted list spreads each borough's selected lines
        # across the dataset instead of favoring the same part of a single boro.
        candidates = sorted(candidates, key=lambda item: item["geometry"].length)
        bins = [candidates[i::CORRIDORS_PER_BOROUGH] for i in range(CORRIDORS_PER_BOROUGH)]
        for bucket in bins:
            selected.append((borough, rng.choice(bucket)))

    client = requests.Session()
    point_rows = []
    corridor_rollups = []
    for borough, corridor in selected:
        geom = corridor["geometry"]
        local_geom = transform(
            Transformer.from_crs("EPSG:4326", "EPSG:2263", always_xy=True).transform,
            geom,
        )
        seen = {}
        for fraction in POINT_FRACTIONS:
            sample_local = local_geom.interpolate(fraction, normalized=True)
            lon, lat = Transformer.from_crs("EPSG:2263", "EPSG:4326", always_xy=True).transform(sample_local.x, sample_local.y)
            params = {"lat": f"{lat:.7f}", "lng": f"{lon:.7f}", "radius": str(RADIUS_METERS)}
            response = client.get(KARTAVIEW_URL, params=params, timeout=45, headers={"User-Agent": "MUSA6950-street-safety-research/1.0"})
            response.raise_for_status()
            payload = response.json()
            records = payload.get("result", {}).get("data", [])
            if payload.get("status", {}).get("httpCode") != 200:
                raise RuntimeError(f"KartaView response error: {payload.get('status')}")
            dates = []
            for item in records:
                image_id = str(item.get("id", ""))
                shot_date = item.get("shotDate", "")
                if image_id:
                    seen[image_id] = item
                if shot_date:
                    dates.append(shot_date)
            point_rows.append({
                "borough": borough,
                "priority_corridor_row_index": corridor["row_index"],
                "corridor_geometry_sha256_12": corridor["shape_hash"],
                "position_along_line": fraction,
                "sample_latitude": round(lat, 7),
                "sample_longitude": round(lon, 7),
                "query_radius_m": RADIUS_METERS,
                "returned_image_records": len(records),
                "unique_sequence_ids": len({str(item.get("sequenceId")) for item in records if item.get("sequenceId")}),
                "earliest_capture": min(dates) if dates else "",
                "latest_capture": max(dates) if dates else "",
                "api_has_more_data": payload.get("result", {}).get("hasMoreData", False),
            })
            time.sleep(0.15)
        captures = [item.get("shotDate", "") for item in seen.values() if item.get("shotDate")]
        corridor_rollups.append({
            "borough": borough,
            "priority_corridor_row_index": corridor["row_index"],
            "corridor_geometry_sha256_12": corridor["shape_hash"],
            "sample_points": len(POINT_FRACTIONS),
            "radius_m_each": RADIUS_METERS,
            "unique_image_ids_across_sample_points": len(seen),
            "unique_sequence_ids_across_sample_points": len({str(item.get("sequenceId")) for item in seen.values() if item.get("sequenceId")}),
            "earliest_capture": min(captures) if captures else None,
            "latest_capture": max(captures) if captures else None,
        })

    with OUT_CSV.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(point_rows[0]))
        writer.writeheader()
        writer.writerows(point_rows)

    summary = {
        "study": "KartaView image-coverage pilot on NYC DOT VZV Priority Corridors",
        "downloaded_at_utc": downloaded_at,
        "sources": {
            "priority_corridors": CORRIDORS_URL,
            "borough_boundaries": BOROUGHS_URL,
            "karta_view_api": KARTAVIEW_URL,
            "terms": "https://kartaview.org/terms",
        },
        "source_feature_counts": {
            "priority_corridors": len(corridor_data["features"]),
            "boroughs": len(borough_data["features"]),
        },
        "sampling": {
            "seed": SAMPLE_SEED,
            "corridors_per_borough": CORRIDORS_PER_BOROUGH,
            "sample_positions_along_each_line": list(POINT_FRACTIONS),
            "query_radius_m": RADIUS_METERS,
            "total_api_points": len(point_rows),
            "note": "Pilot coverage check only; selected corridor lines are stratified within borough by geometry-length order. Each image query is local to its sample point; this is not a census of the full corridor network.",
        },
        "license_credit": "© Grab and KartaView Contributors (CC BY-SA 4.0)",
        "corridors": corridor_rollups,
        "point_queries": point_rows,
        "model_status": "No computer-vision model was run in this pilot; image availability is not a feature-detection result.",
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    total_unique = sum(row["unique_image_ids_across_sample_points"] for row in corridor_rollups)
    covered = sum(row["unique_image_ids_across_sample_points"] > 0 for row in corridor_rollups)
    print(f"Downloaded {len(corridor_data['features'])} official priority lines; sampled {len(corridor_rollups)} corridors, {len(point_rows)} points.")
    print(f"Corridors with at least one nearby image: {covered}/{len(corridor_rollups)}")
    print(f"Sum of per-corridor unique image IDs (possible cross-corridor duplicate IDs not removed): {total_unique}")
    for row in corridor_rollups:
        print(f"{row['borough']}: corridor row {row['priority_corridor_row_index']}, {row['unique_image_ids_across_sample_points']} images, {row['earliest_capture']} to {row['latest_capture']}")
    print(f"Wrote {OUT_CSV.name} and {OUT_JSON.name}")


if __name__ == "__main__":
    main()
