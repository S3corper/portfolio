"""Create street-scene masks for bicyclist, bike lane, and sidewalk.

This uses the public Mask2Former semantic-segmentation checkpoint trained on
Mapillary Vistas. Its output is a pixel mask, not YOLO-style object boxes.
Example:
    python run_street_labels.py ../dist/images/vision-centroid-2633535896.jpg

The model is large (about 866 MB of weights). Results still need human review
on NYC images before they can support a local safety conclusion.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image
import torch
from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation


MODEL_ID = "facebook/mask2former-swin-large-mapillary-vistas-semantic"
# These IDs are the published Mapillary Vistas semantic class IDs.
TARGET_IDS = {"bike_lane": 7, "sidewalk": 15, "bicyclist": 20}
COLORS = {
    "bike_lane": (242, 173, 45),
    "sidewalk": (57, 143, 117),
    "bicyclist": (210, 91, 69),
}


def slug(text: str) -> str:
    """Make a filesystem-friendly name from a model class label."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Path to one real street-scene image")
    parser.add_argument("--output-dir", type=Path, default=None, help="Folder for masks and overlays")
    args = parser.parse_args()

    image_path = args.image.expanduser().resolve()
    if not image_path.is_file():
        parser.error(f"Image does not exist: {image_path}")
    output_dir = args.output_dir or image_path.parent / "street_label_outputs"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load the public checkpoint; the first run downloads its large weights.
    processor = AutoImageProcessor.from_pretrained(MODEL_ID)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(MODEL_ID)
    model.eval()

    image = Image.open(image_path).convert("RGB")
    inputs = processor(images=image, return_tensors="pt")
    with torch.inference_mode():
        outputs = model(**inputs)

    # Decode a single semantic class value for every original image pixel.
    segmentation = processor.post_process_semantic_segmentation(
        outputs, target_sizes=[(image.height, image.width)]
    )[0].cpu().numpy()
    labels = {int(key): value for key, value in model.config.id2label.items()}

    expected_labels = {7: "Bike Lane", 15: "Sidewalk", 20: "Bicyclist"}
    for class_id, expected in expected_labels.items():
        actual = labels.get(class_id, "")
        if actual.casefold() != expected.casefold():
            raise ValueError(f"Checkpoint class {class_id} is {actual!r}, expected {expected!r}")

    base = np.asarray(image, dtype=np.uint8)
    manifest: dict[str, object] = {
        "source_image": str(image_path),
        "model": MODEL_ID,
        "task": "semantic segmentation; outputs are pixel masks, not object boxes",
        "outputs": [],
    }
    for name, class_id in TARGET_IDS.items():
        # Keep both the simple binary mask and an easy-to-read tinted overlay.
        binary = (segmentation == class_id).astype(np.uint8) * 255
        tint = np.zeros_like(base)
        tint[binary > 0] = COLORS[name]
        overlay = base.copy()
        selected = binary > 0
        overlay[selected] = (
            0.45 * base[selected] + 0.55 * tint[selected]
        ).astype(np.uint8)

        mask_path = output_dir / f"mask_{name}.png"
        overlay_path = output_dir / f"overlay_{name}.png"
        Image.fromarray(binary, mode="L").save(mask_path)
        Image.fromarray(overlay, mode="RGB").save(overlay_path)
        manifest["outputs"].append({
            "label": expected_labels[class_id],
            "class_id": class_id,
            "mask": mask_path.name,
            "overlay": overlay_path.name,
            "pixels_labeled": int(selected.sum()),
        })

    manifest_path = output_dir / "street_label_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved three real model masks and overlays to {output_dir}")
    print("Review these outputs by eye; they are not validated NYC findings.")


if __name__ == "__main__":
    main()
