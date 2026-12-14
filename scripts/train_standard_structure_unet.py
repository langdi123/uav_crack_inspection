"""Train a resource-controlled four-level U-Net structural-crack baseline."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader
except ImportError as error:  # pragma: no cover - outside the training env
    raise SystemExit(
        "PyTorch is required. Activate the uav_vision conda environment first."
    ) from error


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.train_tiny_structure_unet import (  # noqa: E402
    BCEWithDiceLoss,
    NnUNetPngDataset,
    evaluate,
    select_device,
    set_seed,
    train_one_epoch,
    write_metrics,
    write_predictions,
)


DATASET_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "nnunet"
    / "Dataset502_SDNETStructureCrackSample"
)
OUTPUT_DIR = PROJECT_ROOT / "output" / "standard_structure_unet"


@dataclass
class TrainSummary:
    model: str
    architecture: str
    protocol: str
    normalization: str
    train_split: str
    train_offset: int
    val_split: str
    val_offset: int
    train_case_ids: list[str]
    val_case_ids: list[str]
    dataset_dir: str
    output_dir: str
    train_cases: int
    val_cases: int
    epochs: int
    batch_size: int
    image_size: int
    train_iterations_per_epoch: int
    optimizer_updates: int
    base_channels: int
    learning_rate: float
    seed: int
    parameter_count: int
    device: str
    final_train_loss: float
    final_val_loss: float
    best_epoch: int
    best_val_loss: float


NORMALIZATION_NAMES = ("batch", "instance", "group")


def make_normalization(name: str, channels: int) -> nn.Module:
    if name == "batch":
        return nn.BatchNorm2d(channels)
    if name == "instance":
        return nn.InstanceNorm2d(channels, affine=True)
    if name == "group":
        groups = min(8, channels)
        while channels % groups:
            groups -= 1
        return nn.GroupNorm(groups, channels)
    raise ValueError(
        f"Unsupported normalization {name!r}; expected one of {NORMALIZATION_NAMES}"
    )


class StandardConvBlock(nn.Module):
    def __init__(
        self,
        in_channels: int,
        out_channels: int,
        normalization: str,
    ) -> None:
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, kernel_size=3, padding=1),
            make_normalization(normalization, out_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_channels, out_channels, kernel_size=3, padding=1),
            make_normalization(normalization, out_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class StandardStructureUNet(nn.Module):
    """Four-downsampling U-Net with a resource-controlled base width."""

    def __init__(
        self,
        base_channels: int = 16,
        normalization: str = "batch",
    ) -> None:
        super().__init__()
        if base_channels < 1:
            raise ValueError("base_channels must be positive")
        if normalization not in NORMALIZATION_NAMES:
            raise ValueError(f"Unsupported normalization: {normalization}")
        self.normalization = normalization

        def block(in_channels: int, out_channels: int) -> StandardConvBlock:
            return StandardConvBlock(in_channels, out_channels, normalization)

        self.enc1 = block(3, base_channels)
        self.enc2 = block(base_channels, base_channels * 2)
        self.enc3 = block(base_channels * 2, base_channels * 4)
        self.enc4 = block(base_channels * 4, base_channels * 8)
        self.bottleneck = block(base_channels * 8, base_channels * 16)
        self.dec4 = block(
            base_channels * 16 + base_channels * 8,
            base_channels * 8,
        )
        self.dec3 = block(
            base_channels * 8 + base_channels * 4,
            base_channels * 4,
        )
        self.dec2 = block(
            base_channels * 4 + base_channels * 2,
            base_channels * 2,
        )
        self.dec1 = block(
            base_channels * 2 + base_channels,
            base_channels,
        )
        self.out = nn.Conv2d(base_channels, 1, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        e1 = self.enc1(x)
        e2 = self.enc2(F.max_pool2d(e1, kernel_size=2))
        e3 = self.enc3(F.max_pool2d(e2, kernel_size=2))
        e4 = self.enc4(F.max_pool2d(e3, kernel_size=2))
        bottleneck = self.bottleneck(F.max_pool2d(e4, kernel_size=2))
        d4 = self._decode(bottleneck, e4, self.dec4)
        d3 = self._decode(d4, e3, self.dec3)
        d2 = self._decode(d3, e2, self.dec2)
        d1 = self._decode(d2, e1, self.dec1)
        return self.out(d1)

    @staticmethod
    def _decode(
        x: torch.Tensor,
        skip: torch.Tensor,
        block: nn.Module,
    ) -> torch.Tensor:
        upsampled = F.interpolate(
            x,
            size=skip.shape[-2:],
            mode="bilinear",
            align_corners=False,
        )
        return block(torch.cat([upsampled, skip], dim=1))


def train_standard_unet(
    dataset_dir: Path = DATASET_DIR,
    output_dir: Path = OUTPUT_DIR,
    epochs: int = 20,
    max_train: int = 64,
    max_val: int = 8,
    batch_size: int = 2,
    image_size: int = 128,
    base_channels: int = 16,
    learning_rate: float = 1e-3,
    normalization: str = "batch",
    device: str = "auto",
    seed: int = 42,
    protocol: str = "legacy_standard_unet_v1",
    train_split: str = "train",
    train_offset: int = 0,
    val_split: str = "val",
    val_offset: int = 0,
    max_train_batches: int | None = None,
    max_val_batches: int | None = None,
) -> dict[str, object]:
    dataset_dir = dataset_dir.resolve()
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    set_seed(seed)

    torch_device = select_device(device)
    train_dataset = NnUNetPngDataset(
        dataset_dir,
        split=train_split,
        image_size=image_size,
        limit=max_train,
        offset=train_offset,
    )
    val_dataset = NnUNetPngDataset(
        dataset_dir,
        split=val_split,
        image_size=image_size,
        limit=max_val,
        offset=val_offset,
    )
    train_case_ids = [
        image_path.name.removesuffix("_0000.png")
        for image_path, _label_path in train_dataset.pairs
    ]
    val_case_ids = [
        image_path.name.removesuffix("_0000.png")
        for image_path, _label_path in val_dataset.pairs
    ]
    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True,
        num_workers=0,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=1,
        shuffle=False,
        num_workers=0,
    )

    model = StandardStructureUNet(
        base_channels=base_channels,
        normalization=normalization,
    ).to(torch_device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=learning_rate,
        weight_decay=1e-4,
    )
    loss_fn = BCEWithDiceLoss()
    metrics: list[dict[str, float | int]] = []
    train_iterations_per_epoch = min(
        len(train_loader),
        max_train_batches if max_train_batches is not None else len(train_loader),
    )
    optimizer_updates = epochs * train_iterations_per_epoch
    final_train_loss = 0.0
    final_val_loss = 0.0
    best_epoch = 0
    best_val_loss = float("inf")
    checkpoint_path = output_dir / "standard_unet.pt"
    for epoch in range(1, epochs + 1):
        final_train_loss = train_one_epoch(
            model,
            train_loader,
            optimizer,
            loss_fn,
            torch_device,
            max_batches=max_train_batches,
        )
        final_val_loss = evaluate(
            model,
            val_loader,
            loss_fn,
            torch_device,
            max_batches=max_val_batches,
        )
        metrics.append(
            {
                "epoch": epoch,
                "train_loss": final_train_loss,
                "val_loss": final_val_loss,
            }
        )
        print(
            f"epoch={epoch} train_loss={final_train_loss:.4f} "
            f"val_loss={final_val_loss:.4f}"
        )
        if final_val_loss < best_val_loss:
            best_epoch = epoch
            best_val_loss = final_val_loss
            torch.save(
                {
                    "model_state": model.state_dict(),
                    "normalization": normalization,
                    "model": "StandardStructureUNet",
                    "architecture": "four_level_bilinear_unet",
                    "base_channels": base_channels,
                    "protocol": protocol,
                    "train_split": train_split,
                    "train_iterations_per_epoch": train_iterations_per_epoch,
                    "optimizer_updates": optimizer_updates,
                    "train_offset": train_offset,
                    "val_split": val_split,
                    "val_offset": val_offset,
                    "train_case_ids": train_case_ids,
                    "val_case_ids": val_case_ids,
                    "image_size": image_size,
                    "best_epoch": best_epoch,
                    "best_val_loss": best_val_loss,
                },
                checkpoint_path,
            )

    parameter_count = sum(parameter.numel() for parameter in model.parameters())
    if best_epoch == 0:
        raise RuntimeError("Training did not produce a finite validation loss")
    try:
        best_checkpoint = torch.load(
            checkpoint_path,
            map_location=torch_device,
            weights_only=True,
        )
    except TypeError:  # pragma: no cover - older PyTorch compatibility
        best_checkpoint = torch.load(checkpoint_path, map_location=torch_device)
    model.load_state_dict(best_checkpoint["model_state"])
    write_metrics(output_dir / "training_metrics.csv", metrics)
    write_predictions(
        model,
        val_dataset,
        output_dir / "predictions",
        torch_device,
        limit=min(6, len(val_dataset)),
    )

    summary = TrainSummary(
        model="StandardStructureUNet",
        architecture="four_level_bilinear_unet",
        protocol=protocol,
        normalization=normalization,
        train_split=train_split,
        train_offset=train_offset,
        val_split=val_split,
        val_offset=val_offset,
        train_case_ids=train_case_ids,
        val_case_ids=val_case_ids,
        train_iterations_per_epoch=train_iterations_per_epoch,
        optimizer_updates=optimizer_updates,
        dataset_dir=str(dataset_dir),
        output_dir=str(output_dir),
        train_cases=len(train_dataset),
        val_cases=len(val_dataset),
        epochs=epochs,
        batch_size=batch_size,
        image_size=image_size,
        base_channels=base_channels,
        learning_rate=learning_rate,
        seed=seed,
        parameter_count=parameter_count,
        device=str(torch_device),
        final_train_loss=final_train_loss,
        final_val_loss=final_val_loss,
        best_epoch=best_epoch,
        best_val_loss=best_val_loss,
    )
    summary_dict = asdict(summary)
    (output_dir / "summary.json").write_text(
        json.dumps(summary_dict, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary_dict


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--protocol", default="legacy_standard_unet_v1")
    parser.add_argument("--train-split", choices=["train", "val", "test"], default="train")
    parser.add_argument("--train-offset", type=int, default=0)
    parser.add_argument("--val-split", choices=["train", "val", "test"], default="val")
    parser.add_argument("--val-offset", type=int, default=0)
    parser.add_argument("--max-train-batches", type=int)
    parser.add_argument("--max-val-batches", type=int)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--max-train", type=int, default=64)
    parser.add_argument("--max-val", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--base-channels", type=int, default=16)
    parser.add_argument(
        "--normalization",
        choices=NORMALIZATION_NAMES,
        default="batch",
    )
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = train_standard_unet(
        dataset_dir=args.dataset_dir,
        output_dir=args.output_dir,
        epochs=args.epochs,
        max_train=args.max_train,
        max_val=args.max_val,
        batch_size=args.batch_size,
        image_size=args.image_size,
        base_channels=args.base_channels,
        normalization=args.normalization,
        learning_rate=args.learning_rate,
        device=args.device,
        seed=args.seed,
        protocol=args.protocol,
        train_split=args.train_split,
        train_offset=args.train_offset,
        val_split=args.val_split,
        val_offset=args.val_offset,
        max_train_batches=args.max_train_batches,
        max_val_batches=args.max_val_batches,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
