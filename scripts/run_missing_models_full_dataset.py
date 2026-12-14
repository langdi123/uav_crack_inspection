"""Train the four added comparison models on the complete Dataset502 split.

Protocol: imagesTr=480, imagesVal=60, fixed test pack=60, 256x256 input,
batch=1, 20 epochs. Results are kept separate from the earlier 64/8/60
controlled runs.
"""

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
    from torch.utils.data import DataLoader
except ImportError as error:  # pragma: no cover
    raise SystemExit("PyTorch is required. Activate the uav_vision environment.") from error

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_segmentation_predictions import PACK_DIR, evaluate_predictions  # noqa: E402
from scripts.predict_standard_structure_unet import ACCEPTED_STATUSES, load_optional_target, read_csv, resolve_pack_path, save_mask, save_overlay  # noqa: E402
from scripts.run_deeplabv3_lite_controlled import DeepLabV3Lite  # noqa: E402
from scripts.run_missing_models_controlled import MODELS  # noqa: E402
from scripts.train_standard_structure_unet import DATASET_DIR  # noqa: E402
from scripts.train_tiny_structure_unet import BCEWithDiceLoss, NnUNetPngDataset, evaluate, load_image_tensor, select_device, set_seed, train_one_epoch  # noqa: E402


FULL_PROTOCOL = {
    "name": "dataset502_full_480_60_60_v1",
    "train_cases": 480,
    "val_cases": 60,
    "test_cases": 60,
    "train_split": "train",
    "val_split": "val",
    "image_size": 256,
    "batch_size": 1,
    "epochs": 20,
    "optimizer_updates": 9600,
    "seed": 42,
    "threshold": 0.5,
    "label_scope": "human_spot_checked_ai_refined_weak_labels",
}


def load_state(path: Path, device: torch.device):
    try:
        return torch.load(path, map_location=device, weights_only=True)
    except TypeError:
        return torch.load(path, map_location=device)


def train_one_model(key: str, name: str, factory, device_name: str) -> dict[str, object]:
    output_dir = PROJECT_ROOT / "output" / f"{key}_full_dataset"
    eval_dir = PROJECT_ROOT / "output" / "segmentation_evaluation" / f"{key}_full_dataset"
    prediction_dir = output_dir / "test_predictions"
    output_dir.mkdir(parents=True, exist_ok=True)
    set_seed(42)
    device = select_device(device_name)
    train_ds = NnUNetPngDataset(DATASET_DIR, "train", 256, limit=480, offset=0)
    val_ds = NnUNetPngDataset(DATASET_DIR, "val", 256, limit=60, offset=0)
    train_loader = DataLoader(train_ds, batch_size=1, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=1, shuffle=False, num_workers=0)
    model = factory().to(device)
    parameter_count = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = BCEWithDiceLoss()
    best_val = float("inf")
    best_epoch = 0
    history = []
    started = time.perf_counter()
    for epoch in range(1, 21):
        train_loss = train_one_epoch(model, train_loader, optimizer, loss_fn, device)
        val_loss = evaluate(model, val_loader, loss_fn, device)
        history.append({"epoch": epoch, "train_loss": train_loss, "val_loss": val_loss})
        print(f"[{name} full] epoch={epoch:02d} train={train_loss:.4f} val={val_loss:.4f}", flush=True)
        if val_loss < best_val:
            best_val = val_loss
            best_epoch = epoch
            torch.save({
                "model": name,
                "architecture": key,
                "base_channels": 16,
                "image_size": 256,
                "model_state": model.state_dict(),
                "parameter_count": parameter_count,
                "protocol": FULL_PROTOCOL,
            }, output_dir / "model.pt")
    train_seconds = time.perf_counter() - started

    checkpoint = load_state(output_dir / "model.pt", device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    rows = [row for row in read_csv(PACK_DIR / "annotation_manifest.csv") if row.get("annotation_status") in ACCEPTED_STATUSES]
    prediction_dir.mkdir(parents=True, exist_ok=True)
    for path in prediction_dir.glob("*_mask.png"):
        path.unlink()
    for path in prediction_dir.glob("*_overlay.png"):
        path.unlink()
    pred_started = time.perf_counter()
    with torch.no_grad():
        for row in rows:
            case_id = row["case_id"]
            image_path = resolve_pack_path(PACK_DIR, row["image_path"])
            with Image.open(image_path) as image:
                original = np.asarray(image.convert("RGB"), dtype=np.uint8)
                original_size = image.size
            probability = torch.sigmoid(model(load_image_tensor(image_path, 256).unsqueeze(0).to(device))).squeeze().cpu().numpy()
            predicted = np.asarray(Image.fromarray((probability >= 0.5).astype(np.uint8) * 255).resize(original_size, Image.Resampling.NEAREST)) > 0
            save_mask(prediction_dir / f"{case_id}_mask.png", predicted)
            save_overlay(prediction_dir / f"{case_id}_overlay.png", original, predicted, load_optional_target(PACK_DIR, row, original_size))
    pred_seconds = time.perf_counter() - pred_started
    prediction_summary = {
        "model": name,
        "architecture": key,
        "cases": len(rows),
        "device": str(device),
        "threshold": 0.5,
        "image_size": 256,
        "elapsed_seconds": pred_seconds,
        "milliseconds_per_case": pred_seconds * 1000.0 / len(rows),
    }
    (prediction_dir / "prediction_summary.json").write_text(json.dumps(prediction_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    evaluation = evaluate_predictions(pack_dir=PACK_DIR, prediction_dir=prediction_dir, output_dir=eval_dir, source_model=f"{name} (full Dataset502)", strict=True)
    summary = {
        "model": name,
        "architecture": key,
        "parameter_count": parameter_count,
        "protocol": FULL_PROTOCOL,
        "best_epoch": best_epoch,
        "best_val_loss": best_val,
        "training_seconds": train_seconds,
        "prediction_seconds": pred_seconds,
        "milliseconds_per_case": prediction_summary["milliseconds_per_case"],
        "evaluation": evaluation,
        "reproduction_note": "Project-local lightweight reproduction trained on complete Dataset502 split; not official upstream implementation.",
        "history": history,
    }
    (output_dir / "run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--model", choices=["all", *MODELS.keys(), "deeplabv3_lite"], default="all")
    args = parser.parse_args()
    factories = {"deeplabv3_lite": ("DeepLabV3+ Lite", DeepLabV3Lite)}
    factories.update({key: (name, cls) for key, (name, cls) in MODELS.items()})
    selected = factories.items() if args.model == "all" else [(args.model, factories[args.model])]
    result = {key: train_one_model(key, name, cls, args.device) for key, (name, cls) in selected}
    (PROJECT_ROOT / "output" / "missing_models_full_dataset_run_summary.json").write_text(json.dumps({"protocol": FULL_PROTOCOL, "models": result}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
