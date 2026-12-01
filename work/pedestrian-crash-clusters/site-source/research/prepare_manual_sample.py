"""Fetch a small real KartaView imagery sample for manual visual audit.

All saved pictures are temporary and intentionally excluded from the commit.
Only their public metadata, source URLs, and manual audit labels are retained.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
tag = sys.argv[1] if len(sys.argv) > 1 else "queens"
lat = sys.argv[2] if len(sys.argv) > 2 else "40.7515075"
lng = sys.argv[3] if len(sys.argv) > 3 else "-73.9428448"
IMAGE_DIR = HERE / f"_sample_images_{tag}"
IMAGE_DIR.mkdir(exist_ok=True)
LOCATION = {"lat": lat, "lng": lng, "radius": "100"}
API = "https://api.kartaview.org/2.0/photo/"

response = requests.get(API, params=LOCATION, timeout=45, headers={"User-Agent": "MUSA6950-street-safety-research/1.0"})
response.raise_for_status()
payload = response.json()
records = payload.get("result", {}).get("data", [])
if payload.get("status", {}).get("httpCode") != 200:
    raise RuntimeError(payload.get("status"))

# Keep the newest frames, avoid filling the sample with consecutive frames from
# one camera run when there are multiple independent sequences to inspect.
records = sorted(records, key=lambda row: row.get("shotDate", ""), reverse=True)
picked = []
seen_sequences = set()
for record in records:
    sequence_id = str(record.get("sequenceId", ""))
    if sequence_id in seen_sequences:
        continue
    seen_sequences.add(sequence_id)
    picked.append(record)
    if len(picked) == 6:
        break

metadata = []
for index, record in enumerate(picked, start=1):
    image_urls = [record.get(key) for key in ("imageThUrl", "imageLthUrl", "fileurlTh", "fileurlLTh") if record.get(key)]
    if not image_urls:
        continue
    image = None
    image_url = ""
    for candidate_url in image_urls:
        attempt = requests.get(candidate_url, timeout=45, headers={"User-Agent": "MUSA6950-street-safety-research/1.0"})
        if attempt.status_code == 200 and attempt.headers.get("content-type", "").startswith("image/"):
            image, image_url = attempt, candidate_url
            break
    if image is None:
        print(f"Skipping image {record.get('id')}: all thumbnail URLs failed.")
        continue
    path = IMAGE_DIR / f"sample_{index:02d}_{record['id']}.jpg"
    path.write_bytes(image.content)
    metadata.append({
        "sample_number": index,
        "image_id": str(record.get("id")),
        "sequence_id": str(record.get("sequenceId")),
        "capture_time": record.get("shotDate"),
        "latitude": float(record.get("lat")),
        "longitude": float(record.get("lng")),
        "image_url": image_url,
        "temporary_local_path": str(path),
        "license": "CC BY-SA 4.0",
        "required_credit": "© Grab and KartaView Contributors",
        "manual_labels": {
            "marked_crosswalk_visible": None,
            "bike_lane_visible": None,
            "vehicle_blocking_bike_lane": None,
            "image_quality_usable": None,
            "notes": "To be filled only after visual inspection.",
        },
    })

out = HERE / f"kartaview_manual_sample_{tag}.json"
out.write_text(json.dumps({
    "source": API,
    "query": LOCATION,
    "query_has_more_data": payload.get("result", {}).get("hasMoreData", False),
    "source_credit": "© Grab and KartaView Contributors (CC BY-SA 4.0)",
    "images": metadata,
}, indent=2) + "\n", encoding="utf-8")
print(f"Retrieved {len(records)} real records; saved {len(metadata)} distinct-sequence thumbnails and metadata to {out.name}.")
for item in metadata:
    print(item["sample_number"], item["image_id"], item["capture_time"], item["latitude"], item["longitude"], item["temporary_local_path"])
