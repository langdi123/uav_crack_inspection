"""Run an existing Tiny U-Net checkpoint on the fixed annotation pack."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import torch
except ImportError as error:  # pragma: no cover - only outside inference env
    raise SystemExit(
        "PyTorch is required. Use /home/gty/miniconda3/envs/uav_vision/bin/python."
    ) from error

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.train_tiny_structure_unet import (
    TinyStructureUNet,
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
CHECKPOINT_PATH = PROJECT_ROOT / "output" / "tiny_structure_unet" / "tiny_unet.pt"
OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "tiny_structure_unet"
    / "test_predictions"
)
ACCEPTED_STATUSES = {"human_spot_checked", "verified"}


def predict_tiny_unet(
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
        raise FileNotFoundError(f"Missing Tiny U-Net checkpoint: {checkpoint_path}")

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
    model = TinyStructureUNet(base_channels=base_channels).to(torch_device)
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
            predicted_small = probability >= threshold
            predicted = resize_mask(predicted_small, original_size)
            foreground_pixels += int(np.count_nonzero(predicted))
            save_mask(output_dir / f"{case_id}_mask.png", predicted)

            target = load_optional_target(pack_dir, row, original_size)
            save_overlay(
                output_dir / f"{case_id}_overlay.png",
                original,
                predicted,
                target,
            )

    elapsed_seconds = time.perf_counter() - started
    summary: dict[str, object] = {
        "model": "TinyStructureUNet",
        "checkpoint": str(checkpoint_path),
        "pack_dir": str(pack_dir),
        "output_dir": str(output_dir),
        "cases": len(accepted_rows),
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
    except TypeError:  # pragma: no cover - compatibility with older PyTorch
        checkpoint = torch.load(path, map_location=device)
    required = {"model_state", "base_channels", "image_size"}
    missing = required - set(checkpoint)
    if missing:
        raise ValueError(
            "Tiny U-Net checkpoint is missing: " + ", ".join(sorted(missing))
        )
    return checkpoint


def resize_mask(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255, mode="L")
    resized = image.resize(size, resample=Image.Resampling.NEAREST)
    return np.asarray(resized, dtype=np.uint8) == 255


def load_optional_target(
    pack_dir: Path,
    row: dict[str, str],
    size: tuple[int, int],
) -> np.ndarray | None:
    value = row.get("draft_mask_path", "")
    if not value:
        return None
    path = resolve_pack_path(pack_dir, value)
    with Image.open(path) as image:
        target = image.convert("L")
        if target.size != size:
            target = target.resize(size, resample=Image.Resampling.NEAREST)
        return np.asarray(target, dtype=np.uint8) > 0


def save_mask(path: Path, mask: np.ndarray) -> None:
    Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(path)


def save_overlay(
    path: Path,
    original: np.ndarray,
    prediction: np.ndarray,
    target: np.ndarray | None,
) -> None:
    overlay = original.astype(np.float32)
    if target is not None:
        overlay[target] = overlay[target] * 0.45 + np.array(
            [37, 99, 235],
            dtype=np.float32,
        ) * 0.55
    overlay[prediction] = overlay[prediction] * 0.35 + np.array(
        [239, 68, 68],
        dtype=np.float32,
    ) * 0.65
    Image.fromarray(
        np.clip(overlay, 0, 255).astype(np.uint8),
        mode="RGB",
    ).save(path)


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def resolve_pack_path(pack_dir: Path, value: str) -> Path:
    path = Path(value)
    path = path if path.is_absolute() else pack_dir / path
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation image: {path}")
    return path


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
    summary = predict_tiny_unet(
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
