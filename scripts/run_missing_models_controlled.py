"""Run one controlled lightweight comparison set for SegFormer/USSA-Net/SCSegamba.

These implementations are resource-controlled, project-local reproductions of
the named architecture ideas, not official upstream repositories. All three
use the same 64/8/256/20-epoch/160-update protocol as the existing baselines.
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

from scripts.evaluate_segmentation_predictions import PACK_DIR, evaluate_predictions  # noqa: E402
from scripts.predict_standard_structure_unet import ACCEPTED_STATUSES, load_optional_target, read_csv, resolve_pack_path, save_mask, save_overlay  # noqa: E402
from scripts.train_standard_structure_unet import DATASET_DIR  # noqa: E402
from scripts.train_tiny_structure_unet import BCEWithDiceLoss, NnUNetPngDataset, evaluate, load_image_tensor, select_device, set_seed, train_one_epoch  # noqa: E402


COMMON = {
    "protocol": "compute_matched_crackmamba_64_8_256_v1",
    "train_cases": 64, "val_cases": 8, "image_size": 256,
    "batch_size": 1, "epochs": 20, "train_iterations_per_epoch": 8,
    "optimizer_updates": 160, "seed": 42, "threshold": 0.5,
    "label_scope": "human_spot_checked_ai_refined_weak_labels",
}


class ConvBNAct(nn.Module):
    def __init__(self, in_channels, out_channels, stride=1):
        super().__init__()
        self.block = nn.Sequential(nn.Conv2d(in_channels, out_channels, 3, stride=stride, padding=1, bias=False), nn.BatchNorm2d(out_channels), nn.ReLU(inplace=True))

    def forward(self, x):
        return self.block(x)


class SegFormerLite(nn.Module):
    """Small patch-transformer encoder with a convolutional segmentation head."""

    def __init__(self, dim=48):
        super().__init__()
        self.patch = nn.Conv2d(3, dim, 4, stride=4)
        layer = nn.TransformerEncoderLayer(d_model=dim, nhead=4, dim_feedforward=dim * 2, dropout=0.1, batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, num_layers=2)
        self.norm = nn.LayerNorm(dim)
        self.head = nn.Sequential(ConvBNAct(dim, dim), ConvBNAct(dim, dim // 2), nn.Conv2d(dim // 2, 1, 1))

    def forward(self, x):
        size = x.shape[-2:]
        x = self.patch(x)
        b, c, h, w = x.shape
        tokens = self.encoder(self.norm(x.flatten(2).transpose(1, 2)))
        x = tokens.transpose(1, 2).reshape(b, c, h, w)
        x = self.head(x)
        return F.interpolate(x, size=size, mode="bilinear", align_corners=False)


class SpatialChannelGate(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.channel = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Conv2d(channels, max(4, channels // 4), 1), nn.ReLU(inplace=True), nn.Conv2d(max(4, channels // 4), channels, 1), nn.Sigmoid())
        self.spatial = nn.Sequential(nn.Conv2d(channels, 1, 7, padding=3), nn.Sigmoid())

    def forward(self, x):
        return x * self.channel(x) * self.spatial(x)


class USSANetLite(nn.Module):
    """U-Net-like spatial/channel attention baseline inspired by USSA-Net."""

    def __init__(self, base=16):
        super().__init__()
        self.e1 = nn.Sequential(ConvBNAct(3, base), SpatialChannelGate(base))
        self.e2 = nn.Sequential(ConvBNAct(base, base * 2, 2), SpatialChannelGate(base * 2))
        self.e3 = nn.Sequential(ConvBNAct(base * 2, base * 4, 2), SpatialChannelGate(base * 4))
        self.b = nn.Sequential(ConvBNAct(base * 4, base * 8, 2), SpatialChannelGate(base * 8))
        self.d2 = ConvBNAct(base * 8 + base * 4, base * 4)
        self.d1 = ConvBNAct(base * 4 + base * 2, base * 2)
        self.d0 = ConvBNAct(base * 2 + base, base)
        self.out = nn.Conv2d(base, 1, 1)

    def forward(self, x):
        size = x.shape[-2:]
        e1 = self.e1(x); e2 = self.e2(e1); e3 = self.e3(e2); b = self.b(e3)
        d2 = self.d2(torch.cat([F.interpolate(b, size=e3.shape[-2:], mode="bilinear", align_corners=False), e3], 1))
        d1 = self.d1(torch.cat([F.interpolate(d2, size=e2.shape[-2:], mode="bilinear", align_corners=False), e2], 1))
        d0 = self.d0(torch.cat([F.interpolate(d1, size=e1.shape[-2:], mode="bilinear", align_corners=False), e1], 1))
        return F.interpolate(self.out(d0), size=size, mode="bilinear", align_corners=False)


class GatedStateBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.norm = nn.BatchNorm2d(channels)
        self.local = nn.Conv2d(channels, channels, 3, padding=1, groups=channels)
        self.mix = nn.Conv2d(channels, channels, 1)
        self.gate = nn.Conv2d(channels, channels, 1)

    def forward(self, x):
        h = torch.tanh(self.mix(self.local(self.norm(x))))
        return x + h * torch.sigmoid(self.gate(x))


class SCSegambaLite(nn.Module):
    """Lightweight gated state-space-inspired encoder/decoder baseline."""

    def __init__(self, base=16):
        super().__init__()
        self.s = ConvBNAct(3, base, 2)
        self.e1 = nn.Sequential(ConvBNAct(base, base * 2, 2), GatedStateBlock(base * 2))
        self.e2 = nn.Sequential(ConvBNAct(base * 2, base * 4, 2), GatedStateBlock(base * 4))
        self.e3 = nn.Sequential(ConvBNAct(base * 4, base * 8, 2), GatedStateBlock(base * 8), GatedStateBlock(base * 8))
        self.d2 = ConvBNAct(base * 8 + base * 4, base * 4)
        self.d1 = ConvBNAct(base * 4 + base * 2, base * 2)
        self.d0 = ConvBNAct(base * 2 + base, base)
        self.out = nn.Conv2d(base, 1, 1)

    def forward(self, x):
        size = x.shape[-2:]
        s = self.s(x); e1 = self.e1(s); e2 = self.e2(e1); e3 = self.e3(e2)
        d2 = self.d2(torch.cat([F.interpolate(e3, size=e2.shape[-2:], mode="bilinear", align_corners=False), e2], 1))
        d1 = self.d1(torch.cat([F.interpolate(d2, size=e1.shape[-2:], mode="bilinear", align_corners=False), e1], 1))
        d0 = self.d0(torch.cat([F.interpolate(d1, size=s.shape[-2:], mode="bilinear", align_corners=False), s], 1))
        return F.interpolate(self.out(d0), size=size, mode="bilinear", align_corners=False)


MODELS = {
    "segformer_lite": ("SegFormerLite", SegFormerLite),
    "ussa_net_lite": ("USSA-Net-Lite", USSANetLite),
    "scsegamba_lite": ("SCSegamba-Lite", SCSegambaLite),
}


def run_one(key, model_name, model_cls, device):
    train_output = PROJECT_ROOT / "output" / key
    eval_output = PROJECT_ROOT / "output" / "segmentation_evaluation" / key
    prediction_dir = train_output / "test_predictions"
    train_output.mkdir(parents=True, exist_ok=True)
    set_seed(42)
    torch_device = select_device(device)
    train_ds = NnUNetPngDataset(DATASET_DIR, "train", 256, limit=64, offset=0)
    val_ds = NnUNetPngDataset(DATASET_DIR, "train", 256, limit=8, offset=64)
    train_loader = DataLoader(train_ds, batch_size=1, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=1, shuffle=False, num_workers=0)
    model = model_cls().to(torch_device)
    params = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = BCEWithDiceLoss()
    best = float("inf"); best_epoch = 0; started = time.perf_counter(); history = []
    for epoch in range(1, 21):
        tr = train_one_epoch(model, train_loader, optimizer, loss_fn, torch_device, max_batches=8)
        va = evaluate(model, val_loader, loss_fn, torch_device)
        history.append({"epoch": epoch, "train_loss": tr, "val_loss": va})
        print(f"[{model_name}] epoch={epoch:02d} train={tr:.4f} val={va:.4f}", flush=True)
        if va < best:
            best = va; best_epoch = epoch
            torch.save({"model": model_name, "architecture": key, "base_channels": 16, "image_size": 256, "model_state": model.state_dict(), "parameter_count": params, "protocol": COMMON}, train_output / "model.pt")
    train_seconds = time.perf_counter() - started
    checkpoint = torch.load(train_output / "model.pt", map_location=torch_device, weights_only=True)
    model.load_state_dict(checkpoint["model_state"]); model.eval()
    rows = [row for row in read_csv(PACK_DIR / "annotation_manifest.csv") if row.get("annotation_status") in ACCEPTED_STATUSES]
    prediction_dir.mkdir(parents=True, exist_ok=True)
    for path in prediction_dir.glob("*_mask.png"): path.unlink()
    for path in prediction_dir.glob("*_overlay.png"): path.unlink()
    pred_started = time.perf_counter()
    with torch.no_grad():
        for row in rows:
            case_id = row["case_id"]; image_path = resolve_pack_path(PACK_DIR, row["image_path"])
            with Image.open(image_path) as image:
                original = np.asarray(image.convert("RGB"), dtype=np.uint8); original_size = image.size
            probability = torch.sigmoid(model(load_image_tensor(image_path, 256).unsqueeze(0).to(torch_device))).squeeze().cpu().numpy()
            predicted = np.asarray(Image.fromarray((probability >= 0.5).astype(np.uint8) * 255).resize(original_size, Image.Resampling.NEAREST)) > 0
            save_mask(prediction_dir / f"{case_id}_mask.png", predicted)
            save_overlay(prediction_dir / f"{case_id}_overlay.png", original, predicted, load_optional_target(PACK_DIR, row, original_size))
    pred_seconds = time.perf_counter() - pred_started
    (prediction_dir / "prediction_summary.json").write_text(
        json.dumps({
            "model": model_name,
            "architecture": key,
            "cases": len(rows),
            "device": str(torch_device),
            "threshold": 0.5,
            "image_size": 256,
            "elapsed_seconds": pred_seconds,
            "milliseconds_per_case": pred_seconds * 1000 / len(rows),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    evaluation = evaluate_predictions(pack_dir=PACK_DIR, prediction_dir=prediction_dir, output_dir=eval_output, source_model=f"{model_name} (controlled lightweight reproduction)", strict=True)
    summary = {"model": model_name, "architecture": key, "parameter_count": params, "protocol": COMMON, "best_epoch": best_epoch, "best_val_loss": best, "training_seconds": train_seconds, "prediction_seconds": pred_seconds, "milliseconds_per_case": pred_seconds * 1000 / len(rows), "evaluation": evaluation, "reproduction_note": "Project-local lightweight reproduction; not official upstream implementation."}
    (train_output / "run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--model", choices=["all", *MODELS.keys()], default="all")
    args = parser.parse_args()
    selected = MODELS.items() if args.model == "all" else [(args.model, MODELS[args.model])]
    result = {key: run_one(key, name, cls, args.device) for key, (name, cls) in selected}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
