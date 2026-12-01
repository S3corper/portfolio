"""Compare YOLO26 detections with a small, manually reviewed reference set.

This evaluates image-level class presence only. It does not score box overlap,
object counts, or generalize accuracy beyond this small imagery sample.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DETECTIONS = ROOT / "vision_detections.csv"
REFERENCE = ROOT / "vision_manual_review.json"
SUMMARY = ROOT / "vision_validation.json"
MODEL = ROOT / "_models" / "yolo26n.onnx"


def scores(rows: list[dict], label: str) -> dict:
    tp = fp = tn = fn = 0
    for row in rows:
        expected = row["reference"].get(label)
        if expected not in {"yes", "no"}:
            continue
        predicted = label in row["predicted"]
        if expected == "yes" and predicted:
            tp += 1
        elif expected == "no" and predicted:
            fp += 1
        elif expected == "no" and not predicted:
            tn += 1
        else:
            fn += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    accuracy = (tp + tn) / (tp + fp + tn + fn) if tp + fp + tn + fn else None
    return {"class": label, "tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": precision, "recall": recall, "f1": f1, "accuracy": accuracy, "reviewed_frames": tp + fp + tn + fn}


def main() -> None:
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    with DETECTIONS.open(newline="", encoding="utf-8") as stream:
        model_rows = list(csv.DictReader(stream))
    missing_labels = [row["image_id"] for row in model_rows if row["image_id"] not in reference["images"]]
    if missing_labels:
        raise ValueError(f"Add manual reference labels before scoring these sampled images: {', '.join(missing_labels)}")
    rows = []
    for row in model_rows:
        image_id = row["image_id"]
        labels = reference["images"].get(image_id, {})
        detections = json.loads(row["detections_json"])
        predicted = sorted({d["class_name"] for d in detections})
        rows.append({"image_id": image_id, "usable": bool(labels.get("usable")), "reference": labels.get("presence", {}), "predicted": predicted})
        row["manual_quality"] = "usable" if labels.get("usable") else "excluded: " + labels.get("quality_note", "not suitable for reference check")
        row["manual_reference_json"] = json.dumps(labels.get("presence", {}), ensure_ascii=False)
        row["predicted_presence_json"] = json.dumps(predicted, ensure_ascii=False)
        row["validation_status"] = "manual image-level presence reviewed; bounding boxes/counts not independently scored" if labels.get("usable") else "excluded from reference metrics after visual quality screening"

    fieldnames = list(model_rows[0]) if model_rows else []
    for name in ("manual_quality", "predicted_presence_json"):
        if name not in fieldnames:
            fieldnames.append(name)
    with DETECTIONS.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(model_rows)

    usable = [row for row in rows if row["usable"]]
    result = {
        "model": "Ultralytics YOLO26n pretrained on COCO, official ONNX release v8.4.0",
        "model_source": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.onnx",
        "model_sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
        "inference_runtime": "ONNX Runtime 1.32.0 CPUExecutionProvider",
        "sample_size": len(rows),
        "quality_screened_frames": len(usable),
        "excluded_frames": len(rows) - len(usable),
        "evaluation_unit": "Image-level presence/absence for a class; a frame with one or more model boxes is positive. Exact object counts and bounding-box overlap were not independently annotated.",
        "manual_reference": reference["review_method"],
        "screening_rule": reference["screening_rule"],
        "metrics": [scores(usable, "car"), scores(usable, "traffic light"), scores(usable, "person"), scores(usable, "bicycle")],
        "observed_failure": "The cyclist visible in KartaView image 328330847 was not detected as a bicycle. The panoramic roadway frame 2629057865 contains visible cars but returned no target-class detections.",
        "interpretation": "This is a manually checked pilot on 11 usable frames from eight priority corridors in four boroughs. It is not an independent, double-annotated benchmark. It does not show corridor differences, street-wide hazard rates, or validated crosswalk/bike-lane recognition.",
        "limitations": [
            "The 10 sampled priority corridors had imagery within the 100 m screen in eight corridors; both selected Staten Island lines had no nearby image, so the model sample covers four boroughs.",
            "Images are selected for available coverage and capped at two distinct sequences per corridor; this is not representative of all NYC streets.",
            "Most sample images are from 2017–2021; the imagery is historical and cannot describe current conditions.",
            "The COCO detector has no crosswalk or bike-lane class, and a detected person or vehicle is not by itself a safety hazard.",
            "Manual review was done by one reviewer. The small sample and class imbalance make the scores descriptive only.",
            "The underlying crash analysis remains separate and cannot be explained by these images."
        ],
        "attribution": "© Grab and KartaView Contributors (CC BY-SA 4.0)",
        "results_csv": "vision_detections.csv",
        "sample_metadata": "vision_sample.json",
        "manual_labels": "vision_manual_review.json"
    }
    SUMMARY.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
