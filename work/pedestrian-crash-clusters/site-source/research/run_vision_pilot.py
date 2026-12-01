"""Sample real KartaView photos and run the public YOLO26n ONNX detector.

The script samples up to two recent, unblurred, distinct-sequence frames from
each of the ten preselected NYC DOT priority corridors in the coverage pilot.
It records raw model detections; it does not call those detections hazards.
"""
from __future__ import annotations

import csv
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnxruntime as ort
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
SUMMARY_IN = ROOT / "kartaview_coverage_summary.json"
SAMPLE_JSON = ROOT / "vision_sample.json"
OUTPUT_CSV = ROOT / "vision_detections.csv"
OUTPUT_SUMMARY = ROOT / "vision_validation.json"
IMAGE_DIR = ROOT / "_vision_sample_images"
MODEL = ROOT / "_models" / "yolo26n.onnx"
MODEL_URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.onnx"
MODEL_SHA256 = "2e947b787d9e787b93a16772a5f55b1d4d8c4d86f53146149c5d6a642442d6f7"
API = "https://api.kartaview.org/2.0/photo/"
MAX_PER_CORRIDOR = 2
CONFIDENCE = 0.25
IOU_THRESHOLD = 0.45
TARGET_CLASSES = {0, 1, 2, 3, 5, 7, 9, 11}  # COCO: people, bikes, motor vehicles, signals/signs
CLASS_NAMES = {
    0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus",
    7: "truck", 9: "traffic light", 11: "stop sign",
}
ATTRIBUTION = "© Grab and KartaView Contributors (CC BY-SA 4.0)"
SHOWCASE_IDS = {"328330847", "2629057865"}


def get_images() -> list[dict]:
    coverage = json.loads(SUMMARY_IN.read_text(encoding="utf-8"))
    corridors = coverage["corridors"]
    points = coverage["point_queries"]
    output: list[dict] = []
    session = requests.Session()
    for corridor in corridors:
        row_points = [p for p in points if p["corridor_geometry_sha256_12"] == corridor["corridor_geometry_sha256_12"]]
        found: dict[str, dict] = {}
        for point in row_points:
            params = {"lat": str(point["sample_latitude"]), "lng": str(point["sample_longitude"]), "radius": str(point["query_radius_m"])}
            response = session.get(API, params=params, timeout=45, headers={"User-Agent": "MUSA6950-street-safety-research/1.1"})
            response.raise_for_status()
            payload = response.json()
            if payload.get("status", {}).get("httpCode") != 200:
                raise RuntimeError(f"KartaView API error: {payload.get('status')}")
            for item in payload.get("result", {}).get("data", []):
                seq = str(item.get("sequenceId") or "")
                shot_date = item.get("shotDate") or ""
                # KartaView's BLURRED status can mean privacy processing; retain
                # these frames and inspect the image itself for visibility/quality.
                if not seq or not shot_date:
                    continue
                if not item.get("imageProcUrl"):
                    continue
                item = {**item, "borough": corridor["borough"], "corridor_row": corridor["priority_corridor_row_index"], "corridor_hash": corridor["corridor_geometry_sha256_12"]}
                previous = found.get(seq)
                if previous is None or shot_date > (previous.get("shotDate") or ""):
                    found[seq] = item
            time.sleep(0.12)
        # Newest frame per distinct sequence; fixed cap keeps all corridors equally weighted.
        selected = sorted(found.values(), key=lambda x: (x["shotDate"], str(x["id"])), reverse=True)[:6]
        output.extend(selected)
    return output


def download_image(item: dict, path: Path) -> bool:
    urls = [item.get(k) for k in ("imageProcUrl", "imageLthUrl", "imageThUrl")]
    for url in dict.fromkeys(u for u in urls if u):
        try:
            response = requests.get(url, timeout=10, headers={"User-Agent": "MUSA6950-street-safety-research/1.1"})
            response.raise_for_status()
            path.write_bytes(response.content)
            with Image.open(path) as im:
                im.verify()
            return True
        except Exception:
            path.unlink(missing_ok=True)
    return False


def ensure_model() -> None:
    """Download the official model once and check its fixed SHA-256 digest."""
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL.exists():
        response = requests.get(MODEL_URL, timeout=120, headers={"User-Agent": "MUSA6950-street-safety-research/1.1"})
        response.raise_for_status()
        MODEL.write_bytes(response.content)
    digest = hashlib.sha256(MODEL.read_bytes()).hexdigest()
    if digest != MODEL_SHA256:
        raise ValueError(f"Model checksum mismatch for {MODEL.name}: expected {MODEL_SHA256}, received {digest}")


def letterbox(image: Image.Image, size: int = 640) -> tuple[np.ndarray, tuple[float, int, int]]:
    image = image.convert("RGB")
    w, h = image.size
    scale = min(size / w, size / h)
    nw, nh = round(w * scale), round(h * scale)
    resized = image.resize((nw, nh), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    pad_x, pad_y = (size - nw) // 2, (size - nh) // 2
    canvas.paste(resized, (pad_x, pad_y))
    arr = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return arr, (scale, pad_x, pad_y)


def infer(session: ort.InferenceSession, image: Image.Image) -> list[dict]:
    tensor, (scale, pad_x, pad_y) = letterbox(image)
    output = session.run(None, {session.get_inputs()[0].name: tensor})[0][0]
    width, height = image.size
    detections = []
    for x1, y1, x2, y2, score, class_id in output:
        cls = int(class_id)
        if cls not in TARGET_CLASSES or float(score) < CONFIDENCE:
            continue
        box = [
            max(0, min(width, round((float(x1) - pad_x) / scale))),
            max(0, min(height, round((float(y1) - pad_y) / scale))),
            max(0, min(width, round((float(x2) - pad_x) / scale))),
            max(0, min(height, round((float(y2) - pad_y) / scale))),
        ]
        detections.append({"class_id": cls, "class_name": CLASS_NAMES[cls], "confidence": round(float(score), 4), "bbox_xyxy": box})
    return detections


def draw_preview(image: Image.Image, detections: list[dict], image_id: str) -> None:
    if image_id not in SHOWCASE_IDS:
        return
    preview = image.convert("RGB").copy()
    factor = min(1.0, 1800 / max(preview.size))
    if factor < 1:
        preview = preview.resize((round(preview.width * factor), round(preview.height * factor)), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(preview)
    for det in detections:
        box = [round(value * factor) for value in det["bbox_xyxy"]]
        draw.rectangle(box, outline=(242, 179, 0), width=max(3, preview.width // 450))
        label = f"{det['class_name']} {det['confidence']:.2f}"
        draw.text((box[0], max(0, box[1] - 18)), label, fill=(35, 34, 32), stroke_width=3, stroke_fill=(242, 179, 0))
    preview.save(PROJECT_ROOT / "dist" / "images" / f"vision-{image_id}.jpg", quality=85, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-query live KartaView coverage and create a new sample manifest")
    args = parser.parse_args()
    ensure_model()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    (PROJECT_ROOT / "dist" / "images").mkdir(parents=True, exist_ok=True)
    if SAMPLE_JSON.exists() and not args.refresh:
        # Reuse the frozen metadata so this run exactly matches the hand labels.
        manifest = json.loads(SAMPLE_JSON.read_text(encoding="utf-8"))
        sampled = [{
            "id": x["image_id"], "sequenceId": x["sequence_id"], "shotDate": x["capture_time"],
            "lat": x["latitude"], "lng": x["longitude"], "borough": x["borough"],
            "corridor_row": x["corridor_row"], "corridor_hash": x["corridor_hash"],
            "imageProcUrl": x["image_url"],
        } for x in manifest["images"]]
    else:
        candidates = get_images()
        sampled = []
        per_corridor = {}
        for item in candidates:
            key = item["corridor_hash"]
            if per_corridor.get(key, 0) >= MAX_PER_CORRIDOR:
                continue
            image_id = str(item["id"])
            image_path = IMAGE_DIR / f"{image_id}.jpg"
            if not image_path.exists() and not download_image(item, image_path):
                continue
            with Image.open(image_path) as im:
                im.verify()
            sampled.append(item)
            per_corridor[key] = per_corridor.get(key, 0) + 1
        manifest = {
            "source": API,
            "sampled_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "design": "Up to two most recent frames from distinct KartaView sequences per each of ten preselected NYC DOT priority corridors; only corridors with available photos contribute. Equal cap prevents one photo-dense corridor from dominating. This is not a citywide representative sample or matched comparison.",
            "max_per_corridor": MAX_PER_CORRIDOR,
            "attribution": ATTRIBUTION,
            "images": [{"image_id": str(x["id"]), "sequence_id": str(x["sequenceId"]), "capture_time": x["shotDate"], "latitude": float(x["lat"]), "longitude": float(x["lng"]), "borough": x["borough"], "corridor_row": x["corridor_row"], "corridor_hash": x["corridor_hash"], "image_url": x["imageProcUrl"], "license": "CC BY-SA 4.0", "required_credit": ATTRIBUTION} for x in sampled]
        }
        SAMPLE_JSON.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for item in sampled:
        image_path = IMAGE_DIR / f"{item['id']}.jpg"
        if not image_path.exists() and not download_image(item, image_path):
            raise RuntimeError(f"Could not download pinned KartaView image {item['id']}; see source URL in {SAMPLE_JSON.name}.")
        with Image.open(image_path) as im:
            im.verify()

    session = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
    rows = []
    for item in sampled:
        image_id = str(item["id"])
        image_path = IMAGE_DIR / f"{image_id}.jpg"
        with Image.open(image_path) as im:
            im.load()
            image = im.convert("RGB")
        detections = infer(session, image)
        draw_preview(image, detections, image_id)
        rows.append({
            "image_id": image_id, "sequence_id": str(item["sequenceId"]), "borough": item["borough"],
            "corridor_row": item["corridor_row"], "capture_time": item["shotDate"], "width": image.width,
            "height": image.height, "model": "Ultralytics YOLO26n COCO detection ONNX",
            "confidence_threshold": CONFIDENCE, "detection_count": len(detections),
            "detections_json": json.dumps(detections, ensure_ascii=False), "manual_reference_json": "",
            "validation_status": "pending manual reference labels",
        })
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["image_id"])
        writer.writeheader()
        writer.writerows(rows)
    counts = {}
    for r in rows:
        counts[r["borough"]] = counts.get(r["borough"], 0) + 1
    summary = {
        "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
        "model_source": MODEL_URL,
        "model_sha256": MODEL_SHA256,
        "license": "AGPL-3.0",
        "inference_runtime": f"ONNX Runtime {ort.__version__} CPUExecutionProvider",
        "input_size": "640x640 letterboxed, RGB float32 [0,1]",
        "confidence_threshold": CONFIDENCE,
        "sample_images": len(rows),
        "sample_corridors": len({r["corridor_row"] for r in rows}),
        "sample_by_borough": counts,
        "target_classes": [CLASS_NAMES[k] for k in sorted(TARGET_CLASSES)],
        "limitations": ["COCO-pretrained general detector; not trained to recognize crosswalks, bike lanes, or bike-lane obstruction.", "Frames are clustered within a small, coverage-selected priority-corridor pilot.", "Manual reference labels and held-out validation metrics are pending; detections are not yet validated."],
        "result_csv": OUTPUT_CSV.name,
        "attribution": ATTRIBUTION,
    }
    OUTPUT_SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
