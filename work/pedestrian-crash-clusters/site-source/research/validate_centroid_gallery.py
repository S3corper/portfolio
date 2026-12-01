"""Calculate image-level class-presence metrics for the hand-reviewed gallery."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DETECTIONS = ROOT / "centroid_gallery_13_detections.json"
REVIEW = ROOT / "centroid_gallery_13_manual_review.json"
OUTPUT = ROOT / "centroid_gallery_13_validation.json"


def metric_row(name: str, pairs: list[tuple[bool, bool]]) -> dict:
    tp = sum(expected and predicted for expected, predicted in pairs)
    fp = sum(not expected and predicted for expected, predicted in pairs)
    tn = sum(not expected and not predicted for expected, predicted in pairs)
    fn = sum(expected and not predicted for expected, predicted in pairs)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0 if precision == 0 or recall == 0 else None)
    return {
        "class": name,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "reviewed_images": len(pairs),
    }


def main() -> None:
    detections = json.loads(DETECTIONS.read_text(encoding="utf-8"))
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    rows = []
    for cls in review["review_scope"]:
        pairs = []
        for image in detections["images"]:
            label = review["labels"][image["image_id"]][cls]
            if label == "unclear":
                continue
            predicted = any(d["class_name"] == cls for d in image["detections"])
            pairs.append((label == "yes", predicted))
        rows.append(metric_row(cls, pairs))
    output = {
        "sample_size": len(detections["images"]),
        "candidate_centroid_count": len({x["cluster_id"] for x in detections["images"]}),
        "evaluation_unit": "Image-level class presence/absence. A predicted class is positive when YOLO returns one or more boxes. Manual labels use yes/no/unclear; unclear labels are excluded for that class.",
        "manual_review": "Single-reviewer visual labels on the unannotated source frames. No object counts or bounding-box IoU were scored.",
        "model": detections["model"],
        "model_source": detections["model_source"],
        "model_license": detections["model_license"],
        "confidence_threshold": detections["confidence_threshold"],
        "metrics": rows,
        "limitations": [
            "Purposive, convenience-selected gallery of 13 photos at 13 crash-candidate centroids; not a random sample or representative of all NYC streets.",
            "All 13 selected images contain a visible car, so car presence has no negative examples and its precision/recall cannot measure specificity or false-positive rate.",
            "The classes and frames are few; these image-level metrics are a descriptive spot-check, not a validated citywide model performance estimate.",
            "Manual labels were made by one reviewer; exact object counts and box overlap were not evaluated.",
            "Photos span 2018–2026 and may not reflect conditions when crashes occurred.",
            "COCO YOLO26n does not have sidewalk, bike-lane, crosswalk, obstruction, or bicyclist-specific classes.",
        ],
        "source_data": "centroid_gallery_13.json",
        "detection_data": "centroid_gallery_13_detections.json",
        "manual_labels": "centroid_gallery_13_manual_review.json",
        "attribution": detections["attribution"],
    }
    OUTPUT.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"sample_size": output["sample_size"], "candidate_centroids": output["candidate_centroid_count"], "metrics": rows}, indent=2))


if __name__ == "__main__":
    main()
