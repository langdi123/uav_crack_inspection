"""Stage accepted images for nnU-Net and normalize CrackMamba predictions."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ACCEPTED_STATUSES = {"human_spot_checked", "verified"}
PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
BASELINE_DIR = PROJECT_ROOT / "output" / "crackmamba_short_baseline"
INPUT_DIR = BASELINE_DIR / "nnunet_input"
NATIVE_PREDICTION_DIR = BASELINE_DIR / "nnunet_predictions"
OUTPUT_DIR = BASELINE_DIR / "test_predictions"


def stage_evaluation_inputs(
    pack_dir: Path = PACK_DIR,
    input_dir: Path = INPUT_DIR,
) -> dict[str, object]:
    pack_dir = pack_dir.resolve()
    input_dir = input_dir.resolve()
    rows = accepted_rows(pack_dir)
    input_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in input_dir.glob("*_0000.png"):
        stale_path.unlink()

    case_ids: list[str] = []
    for row in rows:
        case_id = row["case_id"]
        source = resolve_pack_path(pack_dir, row["image_path"])
        shutil.copy2(source, input_dir / f"{case_id}_0000.png")
        case_ids.append(case_id)

    summary: dict[str, object] = {
        "pack_dir": str(pack_dir),
        "input_dir": str(input_dir),
        "cases": len(case_ids),
        "case_ids": case_ids,
    }
    (input_dir / "staging_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def finalize_predictions(
    pack_dir: Path = PACK_DIR,
    native_prediction_dir: Path = NATIVE_PREDICTION_DIR,
    output_dir: Path = OUTPUT_DIR,
    elapsed_seconds: float = 0.0,
    device: str = "cuda",
    checkpoint_path: Path | None = None,
    model_name: str = "CrackMamba",
    trainer_name: str = "nnUNetTrainerCrackMambaThesisShort",
) -> dict[str, object]:
    if elapsed_seconds < 0:
        raise ValueError("elapsed_seconds must not be negative")
    pack_dir = pack_dir.resolve()
    native_prediction_dir = native_prediction_dir.resolve()
    output_dir = output_dir.resolve()
    rows = accepted_rows(pack_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("*_mask.png", "*_overlay.png"):
        for stale_path in output_dir.glob(pattern):
            stale_path.unlink()

    foreground_pixels = 0
    missing: list[str] = []
    for row in rows:
        case_id = row["case_id"]
        native_path = native_prediction_dir / f"{case_id}.png"
        if not native_path.is_file():
            missing.append(case_id)
            continue
        image_path = resolve_pack_path(pack_dir, row["image_path"])
        with Image.open(image_path) as image:
            original = np.asarray(image.convert("RGB"), dtype=np.uint8)
            original_size = image.size
        with Image.open(native_path) as image:
            native_mask = image.convert("L")
            if native_mask.size != original_size:
                native_mask = native_mask.resize(
                    original_size,
                    resample=Image.Resampling.NEAREST,
                )
            prediction = np.asarray(native_mask, dtype=np.uint8) > 0
        foreground_pixels += int(np.count_nonzero(prediction))
        save_mask(output_dir / f"{case_id}_mask.png", prediction)
        save_overlay(
            output_dir / f"{case_id}_overlay.png",
            original,
            prediction,
            load_optional_target(pack_dir, row, original_size),
        )

    if missing:
        raise FileNotFoundError(
            "Missing native CrackMamba predictions: "
            + ", ".join(sorted(missing))
        )
    summary: dict[str, object] = {
        "model": model_name,
        "trainer": trainer_name,
        "checkpoint": (
            str(checkpoint_path.resolve()) if checkpoint_path else ""
        ),
        "pack_dir": str(pack_dir),
        "native_prediction_dir": str(native_prediction_dir),
        "output_dir": str(output_dir),
        "cases": len(rows),
        "device": device,
        "foreground_pixels": foreground_pixels,
        "elapsed_seconds": elapsed_seconds,
        "milliseconds_per_case": elapsed_seconds * 1000.0 / len(rows),
    }
    (output_dir / "prediction_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def accepted_rows(pack_dir: Path) -> list[dict[str, str]]:
    rows = [
        row
        for row in read_csv(pack_dir / "annotation_manifest.csv")
        if row.get("annotation_status") in ACCEPTED_STATUSES
    ]
    if not rows:
        raise ValueError("No human-accepted annotation cases are available")
    return rows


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
