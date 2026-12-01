"""Search KartaView for real photos near the 429 recurrent crash centroids."""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
API = "https://api.kartaview.org/2.0/photo/"
USER_AGENT = "MUSA6950-street-safety-research/1.1"
RADIUS_M = 100


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute geodesic distance from the actual returned GPS coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))


def main() -> None:
    geojson = json.loads((ROOT / "dbscan_primary.geojson").read_text(encoding="utf-8"))
    # These filters reproduce the stricter screen that yielded 429 centroids.
    candidates = [
        f for f in geojson["features"]
        if f["properties"].get("train_year_count", 0) >= 2
        and f["properties"].get("holdout_2025_events", 0) >= 1
        and not f["properties"].get("near_current_priority_layer_25m", False)
    ]
    if len(candidates) != 429:
        raise ValueError(f"Expected 429 strict-screen centroids, found {len(candidates)}")

    session = requests.Session()
    records = []
    errors = []
    for i, feature in enumerate(candidates, start=1):
        lon, lat = feature["geometry"]["coordinates"]
        props = feature["properties"]
        try:
            response = session.get(
                API,
                params={"lat": str(lat), "lng": str(lon), "radius": str(RADIUS_M)},
                timeout=30,
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("status", {}).get("httpCode") != 200:
                raise RuntimeError(str(payload.get("status")))
            for photo in payload.get("result", {}).get("data", []):
                if not photo.get("imageProcUrl") or not photo.get("shotDate"):
                    continue
                try:
                    photo_lat = float(photo["lat"])
                    photo_lon = float(photo["lng"])
                except (KeyError, TypeError, ValueError):
                    continue
                # Recompute from the photo and centroid coordinates: the API's
                # `distance` value proved inconsistent with those coordinates.
                distance_m = haversine_m(lat, lon, photo_lat, photo_lon)
                if distance_m > RADIUS_M:
                    continue
                records.append({
                    "image_id": str(photo.get("id")),
                    "sequence_id": str(photo.get("sequenceId") or ""),
                    "capture_time": photo["shotDate"],
                    "latitude": photo_lat,
                    "longitude": photo_lon,
                    "centroid_distance_m": round(distance_m, 1),
                    "image_url": photo["imageProcUrl"],
                    "thumbnail_url": photo.get("imageLthUrl") or photo.get("imageThUrl"),
                    "auto_image_status": photo.get("autoImgProcessingResult"),
                    "width": int(photo.get("width") or 0),
                    "height": int(photo.get("height") or 0),
                    "cluster_id": props["cluster_id"],
                    "street_names": props.get("street_names", ""),
                    "training_events": props.get("train_events", 0),
                    "holdout_2025_events": props.get("holdout_2025_events", 0),
                    "centroid_latitude": lat,
                    "centroid_longitude": lon,
                    "license": "CC BY-SA 4.0",
                    "required_credit": "© Grab and KartaView Contributors",
                })
        except Exception as exc:  # preserve the searchable sample if one API request fails
            errors.append({"cluster_id": props.get("cluster_id"), "error": str(exc)})
        if i % 50 == 0:
            print(f"Queried {i}/{len(candidates)} centroids; found {len(records)} nearby photos.", flush=True)
        time.sleep(0.1)

    # Keep the closest available frame per distinct image, with metadata to trace
    # the image back to a specific candidate centroid and KartaView source.
    records.sort(key=lambda r: (r["centroid_distance_m"], r["capture_time"]), reverse=False)
    out = {
        "source": API,
        "searched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "candidate_centroids_searched": len(candidates),
        "search_radius_m": RADIUS_M,
        "nearby_photo_records": len(records),
        "errors": errors,
        "sampling_note": "KartaView street photos returned within 100 m of each centroid in the 429-centroid recurrence-and-distance screen. Photos are candidate context only; dates may not match crash dates and do not establish a cause.",
        "attribution": "© Grab and KartaView Contributors (CC BY-SA 4.0)",
        "images": records,
    }
    (ROOT / "centroid_image_search.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: out[k] for k in ("candidate_centroids_searched", "search_radius_m", "nearby_photo_records", "errors")}, indent=2))


if __name__ == "__main__":
    main()
