"""Train and evaluate a resource-controlled DeepLabV3+ style baseline.

This is a lightweight, from-scratch DeepLabV3+ style network for one fair
comparison run. It intentionally reuses the existing 64/8/256/20-epoch
protocol and the fixed 60-image human-spot-checked evaluation pack.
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
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader
except ImportError as error:  # pragma: no cover
    raise SystemExit("PyTorch is required. Activate the uav_vision environment.") from error

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_segmentation_predictions import (  # noqa: E402
    PACK_DIR,
    evaluate_predictions,
)
from scripts.predict_standard_structure_unet import (  # noqa: E402
    ACCEPTED_STATUSES,
    load_optional_target,
    read_csv,
    resolve_pack_path,
    save_mask,
    save_overlay,
)
from scripts.train_standard_structure_unet import DATASET_DIR  # noqa: E402
from scripts.train_tiny_structure_unet import (  # noqa: E402
    BCEWithDiceLoss,
    NnUNetPngDataset,
    load_image_tensor,
    select_device,
    set_seed,
    train_one_epoch,
    evaluate,
)


TRAIN_OUTPUT_DIR = PROJECT_ROOT / "output" / "deeplabv3_lite_structure"
EVALUATION_OUTPUT_DIR = PROJECT_ROOT / "output" / "segmentation_evaluation" / "deeplabv3_lite"
PROTOCOL = {
    "name": "compute_matched_crackmamba_64_8_256_v1",
    "train_cases": 64,
    "val_cases": 8,
    "train_split": "train",
    "train_offset": 0,
    "val_split": "train",
    "val_offset": 64,
    "image_size": 256,
    "batch_size": 1,
    "epochs": 20,
    "train_iterations_per_epoch": 8,
    "optimizer_updates": 160,
    "base_channels": 16,
    "seed": 42,
    "threshold": 0.5,
    "label_scope": "human_spot_checked_ai_refined_weak_labels",
}


class ConvBNAct(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, stride: int = 1, dilation: int = 1):
        super().__init__()
        padding = dilation
        self.block = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, 3, stride=stride, padding=padding, dilation=dilation, bias=False),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class DepthwiseSeparableConv(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, dilation: int = 1):
        super().__init__()
        padding = dilation
        self.block = nn.Sequential(
            nn.Conv2d(in_channels, in_channels, 3, padding=padding, dilation=dilation, groups=in_channels, bias=False),
            nn.BatchNorm2d(in_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(in_channels, out_channels, 1, bias=False),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class ASPP(nn.Module):
    def __init__(self, channels: int, out_channels: int):
        super().__init__()
        self.branches = nn.ModuleList([
            ConvBNAct(channels, out_channels, dilation=1),
            ConvBNAct(channels, out_channels, dilation=2),
            ConvBNAct(channels, out_channels, dilation=4),
        ])
        self.pool = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Conv2d(channels, out_channels, 1, bias=True),
            nn.ReLU(inplace=True),
        )
        self.project = nn.Sequential(
            nn.Conv2d(out_channels * 4, out_channels, 1, bias=False),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
            nn.Dropout2d(0.1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        size = x.shape[-2:]
        features = [branch(x) for branch in self.branches]
        pooled = self.pool(x)
        pooled = F.interpolate(pooled, size=size, mode="bilinear", align_corners=False)
        return self.project(torch.cat(features + [pooled], dim=1))


class DeepLabV3Lite(nn.Module):
    """Lightweight DeepLabV3+ style encoder, ASPP and low-level decoder."""

    def __init__(self, base_channels: int = 16):
        super().__init__()
        self.stem = ConvBNAct(3, base_channels, stride=2)
        self.low = ConvBNAct(base_channels, base_channels * 2, stride=2)
        self.mid = ConvBNAct(base_channels * 2, base_channels * 4, stride=2)
        self.high = nn.Sequential(
            ConvBNAct(base_channels * 4, base_channels * 8, stride=2),
            DepthwiseSeparableConv(base_channels * 8, base_channels * 8, dilation=2),
        )
        self.aspp = ASPP(base_channels * 8, base_channels * 4)
        self.low_project = nn.Sequential(
            nn.Conv2d(base_channels * 2, base_channels, 1, bias=False),
            nn.BatchNorm2d(base_channels),
            nn.ReLU(inplace=True),
        )
        self.decoder = nn.Sequential(
            DepthwiseSeparableConv(base_channels * 5, base_channels * 4),
            DepthwiseSeparableConv(base_channels * 4, base_channels * 2),
            nn.Conv2d(base_channels * 2, 1, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        input_size = x.shape[-2:]
        x = self.stem(x)
        low = self.low(x)
        x = self.mid(low)
        x = self.high(x)
        x = self.aspp(x)
        x = F.interpolate(x, size=low.shape[-2:], mode="bilinear", align_corners=False)
        x = torch.cat([x, self.low_project(low)], dim=1)
        x = self.decoder(x)
        return F.interpolate(x, size=input_size, mode="bilinear", align_corners=False)


def train_model(dataset_dir: Path, output_dir: Path, device: str) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    set_seed(int(PROTOCOL["seed"]))
    torch_device = select_device(device)
    train_dataset = NnUNetPngDataset(dataset_dir, "train", 256, limit=64, offset=0)
    val_dataset = NnUNetPngDataset(dataset_dir, "train", 256, limit=8, offset=64)
    train_loader = DataLoader(train_dataset, batch_size=1, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_dataset, batch_size=1, shuffle=False, num_workers=0)
    model = DeepLabV3Lite(base_channels=16).to(torch_device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = BCEWithDiceLoss()
    best_val_loss = float("inf")
    best_epoch = 0
    final_train_loss = 0.0
    final_val_loss = 0.0
    history = []
    started = time.perf_counter()
    for epoch in range(1, 21):
        final_train_loss = train_one_epoch(model, train_loader, optimizer, loss_fn, torch_device, max_batches=8)
        final_val_loss = evaluate(model, val_loader, loss_fn, torch_device)
        history.append({"epoch": epoch, "train_loss": final_train_loss, "val_loss": final_val_loss})
        print(f"[DeepLabV3Lite] epoch={epoch:02d} train={final_train_loss:.4f} val={final_val_loss:.4f}", flush=True)
        if final_val_loss < best_val_loss:
            best_val_loss = final_val_loss
            best_epoch = epoch
            torch.save({
                "model": "DeepLabV3Lite",
                "architecture": "lightweight_deeplabv3plus_style",
                "base_channels": 16,
                "image_size": 256,
                "model_state": model.state_dict(),
                "parameter_count": sum(p.numel() for p in model.parameters()),
                "protocol": PROTOCOL,
            }, output_dir / "deeplabv3_lite.pt")
    elapsed = time.perf_counter() - started
    summary = {
        "model": "DeepLabV3Lite",
        "architecture": "lightweight_deeplabv3plus_style",
        "parameter_count": sum(p.numel() for p in model.parameters()),
        "train_cases": 64,
        "val_cases": 8,
        "epochs": 20,
        "optimizer_updates": 160,
        "image_size": 256,
        "device": str(torch_device),
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "final_train_loss": final_train_loss,
        "final_val_loss": final_val_loss,
        "elapsed_seconds": elapsed,
        "history": history,
        "protocol": PROTOCOL,
    }
    (output_dir / "training_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def load_checkpoint(path: Path, device: torch.device) -> dict[str, object]:
    try:
        return torch.load(path, map_location=device, weights_only=True)
    except TypeError:
        return torch.load(path, map_location=device)


def predict_model(pack_dir: Path, checkpoint_path: Path, output_dir: Path, device: str) -> dict[str, object]:
    torch_device = select_device(device)
    checkpoint = load_checkpoint(checkpoint_path, torch_device)
    model = DeepLabV3Lite(base_channels=int(checkpoint["base_channels"])).to(torch_device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    rows = [row for row in read_csv(pack_dir / "annotation_manifest.csv") if row.get("annotation_status") in ACCEPTED_STATUSES]
    output_dir.mkdir(parents=True, exist_ok=True)
    for path in output_dir.glob("*_mask.png"):
        path.unlink()
    for path in output_dir.glob("*_overlay.png"):
        path.unlink()
    started = time.perf_counter()
    with torch.no_grad():
        for row in rows:
            case_id = row["case_id"]
            image_path = resolve_pack_path(pack_dir, row["image_path"])
            with Image.open(image_path) as image:
                original = np.asarray(image.convert("RGB"), dtype=np.uint8)
                original_size = image.size
            image_tensor = load_image_tensor(image_path, 256)
            probability = torch.sigmoid(model(image_tensor.unsqueeze(0).to(torch_device))).squeeze().cpu().numpy()
            predicted = np.asarray(Image.fromarray((probability >= 0.5).astype(np.uint8) * 255).resize(original_size, Image.Resampling.NEAREST)) > 0
            save_mask(output_dir / f"{case_id}_mask.png", predicted)
            save_overlay(output_dir / f"{case_id}_overlay.png", original, predicted, load_optional_target(pack_dir, row, original_size))
    elapsed = time.perf_counter() - started
    summary = {
        "model": "DeepLabV3Lite",
        "checkpoint": str(checkpoint_path),
        "cases": len(rows),
        "device": str(torch_device),
        "threshold": 0.5,
        "image_size": 256,
        "elapsed_seconds": elapsed,
        "milliseconds_per_case": elapsed * 1000.0 / len(rows),
    }
    (output_dir / "prediction_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["train", "predict", "evaluate", "all"], default="all")
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    result: dict[str, object] = {"phase": args.phase, "protocol": PROTOCOL}
    checkpoint = TRAIN_OUTPUT_DIR / "deeplabv3_lite.pt"
    prediction_dir = TRAIN_OUTPUT_DIR / "test_predictions"
    if args.phase in {"train", "all"}:
        result["training"] = train_model(DATASET_DIR, TRAIN_OUTPUT_DIR, args.device)
    if args.phase in {"predict", "all"}:
        result["prediction"] = predict_model(PACK_DIR, checkpoint, prediction_dir, args.device)
    if args.phase in {"evaluate", "all"}:
        result["evaluation"] = evaluate_predictions(
            pack_dir=PACK_DIR,
            prediction_dir=prediction_dir,
            output_dir=EVALUATION_OUTPUT_DIR,
            source_model="DeepLabV3Lite (controlled)",
            strict=True,
        )
    (TRAIN_OUTPUT_DIR / f"{args.phase}_run_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
