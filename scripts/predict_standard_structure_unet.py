"""Run a standard U-Net checkpoint on the fixed annotation pack."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import torch
except ImportError as error:  # pragma: no cover - outside inference env
    raise SystemExit(
        "PyTorch is required. Use /home/gty/miniconda3/envs/uav_vision/bin/python."
    ) from error


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.predict_tiny_structure_unet import (  # noqa: E402
    ACCEPTED_STATUSES,
    load_optional_target,
    read_csv,
    resize_mask,
    resolve_pack_path,
    save_mask,
    save_overlay,
)
from scripts.train_standard_structure_unet import (  # noqa: E402
    StandardStructureUNet,
)
from scripts.train_tiny_structure_unet import (  # noqa: E402
    load_image_tensor,
    select_device,
)


PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
CHECKPOINT_PATH = (
    PROJECT_ROOT
    / "output"
    / "standard_structure_unet"
    / "standard_unet.pt"
)
OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "standard_structure_unet"
    / "test_predictions"
)


def predict_standard_unet(
    pack_dir: Path = PACK_DIR,
    checkpoint_path: Path = CHECKPOINT_PATH,
    output_dir: Path = OUTPUT_DIR,
    device: str = "auto",
    threshold: float = 0.5,
) -> dict[str, object]:
    if not 0.0 < threshold < 1.0:
        raise ValueError("threshold must be between 0 and 1")
    pack_dir = pack_dir.resolve()
    checkpoint_path = checkpoint_path.resolve()
    output_dir = output_dir.resolve()
    if not checkpoint_path.is_file():
        raise FileNotFoundError(
            f"Missing standard U-Net checkpoint: {checkpoint_path}"
        )

    rows = read_csv(pack_dir / "annotation_manifest.csv")
    accepted_rows = [
        row
        for row in rows
        if row.get("annotation_status") in ACCEPTED_STATUSES
    ]
    if not accepted_rows:
        raise ValueError("No human-accepted annotation cases are available")

    torch_device = select_device(device)
    checkpoint = load_checkpoint(checkpoint_path, torch_device)
    base_channels = int(checkpoint["base_channels"])
    image_size = int(checkpoint["image_size"])
    normalization = str(checkpoint.get("normalization", "batch"))
    model = StandardStructureUNet(
        base_channels=base_channels,
        normalization=normalization,
    ).to(torch_device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    output_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("*_mask.png", "*_overlay.png"):
        for stale_path in output_dir.glob(pattern):
            stale_path.unlink()

    started = time.perf_counter()
    foreground_pixels = 0
    with torch.no_grad():
        for row in accepted_rows:
            case_id = row["case_id"]
            image_path = resolve_pack_path(pack_dir, row["image_path"])
            with Image.open(image_path) as image:
                original = np.asarray(image.convert("RGB"), dtype=np.uint8)
                original_size = image.size
            image_tensor = load_image_tensor(image_path, image_size)
            logits = model(image_tensor.unsqueeze(0).to(torch_device))
            probability = torch.sigmoid(logits).squeeze().cpu().numpy()
            predicted = resize_mask(
                probability >= threshold,
                original_size,
            )
            foreground_pixels += int(np.count_nonzero(predicted))
            save_mask(output_dir / f"{case_id}_mask.png", predicted)
            save_overlay(
                output_dir / f"{case_id}_overlay.png",
                original,
                predicted,
                load_optional_target(pack_dir, row, original_size),
            )

    elapsed_seconds = time.perf_counter() - started
    summary: dict[str, object] = {
        "model": "StandardStructureUNet",
        "architecture": checkpoint["architecture"],
        "checkpoint": str(checkpoint_path),
        "pack_dir": str(pack_dir),
        "output_dir": str(output_dir),
        "cases": len(accepted_rows),
        "normalization": normalization,
        "device": str(torch_device),
        "threshold": threshold,
        "image_size": image_size,
        "base_channels": base_channels,
        "foreground_pixels": foreground_pixels,
        "elapsed_seconds": elapsed_seconds,
        "milliseconds_per_case": (
            elapsed_seconds * 1000.0 / len(accepted_rows)
        ),
    }
    (output_dir / "prediction_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def load_checkpoint(
    path: Path,
    device: torch.device,
) -> dict[str, object]:
    try:
        checkpoint = torch.load(
            path,
            map_location=device,
            weights_only=True,
        )
    except TypeError:  # pragma: no cover - older PyTorch compatibility
        checkpoint = torch.load(path, map_location=device)
    required = {
        "model_state",
        "model",
        "architecture",
        "base_channels",
        "image_size",
    }
    missing = required - set(checkpoint)
    if missing:
        raise ValueError(
            "Standard U-Net checkpoint is missing: "
            + ", ".join(sorted(missing))
        )
    if checkpoint["model"] != "StandardStructureUNet":
        raise ValueError(
            f"Unexpected checkpoint model: {checkpoint['model']}"
        )
    return checkpoint


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT_PATH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--threshold", type=float, default=0.5)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = predict_standard_unet(
        pack_dir=args.pack_dir,
        checkpoint_path=args.checkpoint,
        output_dir=args.output_dir,
        device=args.device,
        threshold=args.threshold,
    )
    print(
        f"Predicted {summary['cases']} cases on {summary['device']} "
        f"at {summary['milliseconds_per_case']:.2f} ms/case."
    )
    print(f"Output: {summary['output_dir']}")


if __name__ == "__main__":
    main()
