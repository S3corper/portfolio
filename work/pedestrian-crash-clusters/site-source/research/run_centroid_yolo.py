"""Run the same YOLO26n model on two real frames near 429-screen centroids.

The selected image metadata lives in selected_centroid_images.json. These extra
examples illustrate local image context; they are kept outside the 13-frame
validation sample and do not change its reported scores.
"""
from __future__ import annotations

import json
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from run_vision_pilot import ATTRIBUTION, MODEL_URL, CONFIDENCE, ensure_model, infer
import onnxruntime as ort

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
INPUT_JSON = ROOT / "selected_centroid_images.json"
OUTPUT_JSON = ROOT / "centroid_yolo_examples.json"
IMAGE_DIR = ROOT / "_centroid_images"
TARGET_DIR = PROJECT_ROOT / "dist" / "images"


def draw_boxes(image: Image.Image, detections: list[dict], output: Path) -> None:
    preview = image.convert("RGB").copy()
    factor = min(1.0, 1800 / max(preview.size))
    if factor < 1:
        preview = preview.resize((round(preview.width * factor), round(preview.height * factor)), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(preview)
    width = max(3, preview.width // 450)
    for detection in detections:
        box = [round(value * factor) for value in detection["bbox_xyxy"]]
        draw.rectangle(box, outline=(242, 179, 0), width=width)
        label = f"{detection['class_name']} {detection['confidence']:.2f}"
        draw.text((box[0], max(0, box[1] - 18)), label, fill=(35, 34, 32), stroke_width=3, stroke_fill=(242, 179, 0))
    preview.save(output, quality=86, optimize=True)


def main() -> None:
    selected = json.loads(INPUT_JSON.read_text(encoding="utf-8"))
    if len(selected) != 2:
        raise ValueError("Exactly two centroid-linked photos must be selected")
    ensure_model()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    session = ort.InferenceSession(str(ROOT / "_models" / "yolo26n.onnx"), providers=["CPUExecutionProvider"])
    results = []
    for item in selected:
        image_id = str(item["image_id"])
        local = IMAGE_DIR / f"{image_id}.jpg"
        if not local.exists():
            response = requests.get(item["image_url"], timeout=45, headers={"User-Agent": "MUSA6950-street-safety-research/1.1"})
            response.raise_for_status()
            local.write_bytes(response.content)
        with Image.open(local) as raw:
            raw.verify()
        with Image.open(local) as raw:
            raw.load()
            image = raw.convert("RGB")
        detections = infer(session, image)
        preview = f"vision-centroid-{image_id}.jpg"
        draw_boxes(image, detections, TARGET_DIR / preview)
        results.append({
            **item,
            "preview": f"images/{preview}",
            "image_width": image.width,
            "image_height": image.height,
            "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
            "model_source": MODEL_URL,
            "model_license": "AGPL-3.0",
            "confidence_threshold": CONFIDENCE,
            "detections": detections,
            "interpretation": "Raw pretrained object detections for illustrative review; not a hazard classification or a validation metric.",
            "required_credit": ATTRIBUTION,
        })
    OUTPUT_JSON.write_text(json.dumps({
        "sample_count": 2,
        "sample_note": "Two additional real KartaView frames near distinct centroids from the 429-candidate recurrence-and-distance screen. These examples are not included in the original 13-frame validation tallies.",
        "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
        "model_source": MODEL_URL,
        "model_license": "AGPL-3.0",
        "runtime": f"ONNX Runtime {ort.__version__} CPUExecutionProvider",
        "confidence_threshold": CONFIDENCE,
        "attribution": ATTRIBUTION,
        "images": results,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"sample_count": len(results), "output": OUTPUT_JSON.name, "images": [{"id": x["image_id"], "cluster_id": x["cluster_id"], "distance_m": x["centroid_distance_m"], "detections": x["detections"]} for x in results]}, indent=2))


if __name__ == "__main__":
    main()
