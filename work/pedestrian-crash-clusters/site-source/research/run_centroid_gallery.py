"""Run the existing YOLO26n model on the frozen 13-photo centroid gallery.

The photos come from KartaView and are linked to the 429 strict-screen crash
candidate centroids. This is a small illustrative audit, not a representative
sample or a new model-validation set.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "_vision_runtime"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from run_vision_pilot import (  # noqa: E402
    ATTRIBUTION,
    CONFIDENCE,
    MODEL_URL,
    ensure_model,
    infer,
)
import onnxruntime as ort  # noqa: E402

INPUT = ROOT / "centroid_gallery_13.json"
RAW_DIR = ROOT / "_centroid_gallery_13"
OUTPUT_DIR = PROJECT_ROOT / "dist" / "images" / "centroid-gallery-13"
OUTPUT_JSON = ROOT / "centroid_gallery_13_detections.json"


def make_preview(image: Image.Image, detections: list[dict], output: Path) -> None:
    preview = image.convert("RGB").copy()
    factor = min(1.0, 1800 / max(preview.size))
    if factor < 1:
        preview = preview.resize(
            (round(preview.width * factor), round(preview.height * factor)),
            Image.Resampling.LANCZOS,
        )
    draw = ImageDraw.Draw(preview)
    stroke = max(3, preview.width // 450)
    for det in detections:
        box = [round(value * factor) for value in det["bbox_xyxy"]]
        draw.rectangle(box, outline=(242, 179, 0), width=stroke)
        label = f"{det['class_name']} {det['confidence']:.2f}"
        draw.text(
            (box[0], max(0, box[1] - 18)),
            label,
            fill=(35, 34, 32),
            stroke_width=3,
            stroke_fill=(242, 179, 0),
        )
    preview.save(output, quality=82, optimize=True)


def main() -> None:
    items = json.loads(INPUT.read_text(encoding="utf-8"))["images"]
    if len(items) != 13:
        raise ValueError(f"Expected 13 frozen gallery images, found {len(items)}")
    ensure_model()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    keep_previews = {f"{item['image_id']}.jpg" for item in items}
    for previous in OUTPUT_DIR.glob("*.jpg"):
        if previous.name not in keep_previews:
            previous.unlink()
    session = ort.InferenceSession(
        str(ROOT / "_models" / "yolo26n.onnx"), providers=["CPUExecutionProvider"]
    )
    output = []
    for item in items:
        image_id = str(item["image_id"])
        raw_path = RAW_DIR / f"{image_id}.jpg"
        if not raw_path.exists():
            response = requests.get(
                item["image_url"],
                timeout=45,
                headers={"User-Agent": "MUSA6950-street-safety-research/1.1"},
            )
            response.raise_for_status()
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_bytes(response.content)
        with Image.open(raw_path) as source:
            source.load()
            image = source.convert("RGB")
        detections = infer(session, image)
        preview = f"{image_id}.jpg"
        make_preview(image, detections, OUTPUT_DIR / preview)
        output.append(
            {
                **item,
                "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
                "model_source": MODEL_URL,
                "model_license": "AGPL-3.0",
                "confidence_threshold": CONFIDENCE,
                "image_width": image.width,
                "image_height": image.height,
                "detections": detections,
                "preview": f"images/centroid-gallery-13/{preview}",
                "interpretation": "Raw general-purpose COCO detections for candidate-location context. Detected objects are not hazard findings; no exact bounding-box accuracy is claimed.",
                "required_credit": ATTRIBUTION,
            }
        )
    result = {
        "image_count": len(output),
        "candidate_centroid_count": len({x["cluster_id"] for x in output}),
        "sampling_note": "A convenience sample of 13 KartaView street images from 13 of the 429 strict-screen recurrent-crash candidate centroids. Each photo is at most 100 m from its linked centroid. Capture dates and imagery availability vary. This gallery is not a citywide representative sample, a safe-street comparison, or a validation set.",
        "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
        "model_source": MODEL_URL,
        "model_license": "AGPL-3.0",
        "runtime": f"ONNX Runtime {ort.__version__} CPUExecutionProvider",
        "confidence_threshold": CONFIDENCE,
        "attribution": ATTRIBUTION,
        "limitations": [
            "This pretrained COCO detector can identify common objects such as people, bicycles, cars, buses, trucks, traffic lights, and stop signs.",
            "It does not detect sidewalks, bike lanes, or crosswalk markings as classes.",
            "A detection is not proof of a hazard, and a missing detection does not prove that a feature is absent.",
            "Bounding boxes were not independently annotated or scored for this illustrative gallery.",
            "Images are uneven in date and visual quality and do not establish conditions at crash time or causation.",
        ],
        "images": output,
    }
    OUTPUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"images": len(output), "clusters": len({x['cluster_id'] for x in output}), "detections": [{"image_id": x["image_id"], "cluster_id": x["cluster_id"], "distance_m": x["centroid_distance_m"], "count": len(x["detections"])} for x in output]}, indent=2))


if __name__ == "__main__":
    main()
