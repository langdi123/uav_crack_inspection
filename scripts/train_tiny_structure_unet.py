"""Train a tiny U-Net baseline on a small structural crack subset."""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader, Dataset
except ImportError as error:  # pragma: no cover - exercised only outside training env
    raise SystemExit("PyTorch is required. Activate the uav_vision conda environment first.") from error


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_ROOT / "data" / "datasets" / "structure_crack" / "nnunet" / "Dataset502_SDNETStructureCrackSample"
OUTPUT_DIR = PROJECT_ROOT / "output" / "tiny_structure_unet"


@dataclass
class TrainSummary:
    model: str
    dataset_dir: str
    output_dir: str
    train_cases: int
    val_cases: int
    epochs: int
    batch_size: int
    image_size: int
    device: str
    final_train_loss: float
    final_val_loss: float


class NnUNetPngDataset(Dataset):
    def __init__(
        self,
        dataset_dir: Path,
        split: str,
        image_size: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> None:
        if offset < 0:
            raise ValueError("offset must not be negative")
        self.dataset_dir = dataset_dir
        self.split = split
        self.image_size = image_size
        image_dir, label_dir = split_dirs(split)
        image_paths = sorted((dataset_dir / image_dir).glob("*_0000.png"))
        pairs: list[tuple[Path, Path]] = []
        for image_path in image_paths:
            case_id = image_path.name.removesuffix("_0000.png")
            label_path = dataset_dir / label_dir / f"{case_id}.png"
            if label_path.exists():
                pairs.append((image_path, label_path))
        selected = pairs[offset:]
        self.pairs = selected[:limit] if limit is not None else selected
        if not self.pairs:
            raise ValueError(f"No image/label pairs found for split {split!r} in {dataset_dir}")

    def __len__(self) -> int:
        return len(self.pairs)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor, str]:
        image_path, label_path = self.pairs[index]
        image = load_image_tensor(image_path, self.image_size)
        label = load_mask_tensor(label_path, self.image_size)
        return image, label, image_path.name.removesuffix("_0000.png")


class ConvBlock(nn.Module):
    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class TinyStructureUNet(nn.Module):
    def __init__(self, base_channels: int = 16) -> None:
        super().__init__()
        self.enc1 = ConvBlock(3, base_channels)
        self.enc2 = ConvBlock(base_channels, base_channels * 2)
        self.bottleneck = ConvBlock(base_channels * 2, base_channels * 4)
        self.dec2 = ConvBlock(base_channels * 4 + base_channels * 2, base_channels * 2)
        self.dec1 = ConvBlock(base_channels * 2 + base_channels, base_channels)
        self.out = nn.Conv2d(base_channels, 1, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        e1 = self.enc1(x)
        e2 = self.enc2(F.max_pool2d(e1, kernel_size=2))
        b = self.bottleneck(F.max_pool2d(e2, kernel_size=2))
        d2 = F.interpolate(b, size=e2.shape[-2:], mode="bilinear", align_corners=False)
        d2 = self.dec2(torch.cat([d2, e2], dim=1))
        d1 = F.interpolate(d2, size=e1.shape[-2:], mode="bilinear", align_corners=False)
        d1 = self.dec1(torch.cat([d1, e1], dim=1))
        return self.out(d1)


class BCEWithDiceLoss(nn.Module):
    def __init__(self, smooth: float = 1.0) -> None:
        super().__init__()
        self.smooth = smooth
        self.bce = nn.BCEWithLogitsLoss()

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        bce = self.bce(logits, targets)
        probabilities = torch.sigmoid(logits)
        intersection = (probabilities * targets).sum(dim=(1, 2, 3))
        denominator = probabilities.sum(dim=(1, 2, 3)) + targets.sum(dim=(1, 2, 3))
        dice = 1.0 - ((2.0 * intersection + self.smooth) / (denominator + self.smooth))
        return bce + dice.mean()


def train_tiny_unet(
    dataset_dir: Path = DATASET_DIR,
    output_dir: Path = OUTPUT_DIR,
    epochs: int = 3,
    max_train: int = 32,
    max_val: int = 8,
    batch_size: int = 2,
    image_size: int = 128,
    base_channels: int = 8,
    learning_rate: float = 1e-3,
    device: str = "auto",
    seed: int = 42,
) -> dict[str, object]:
    dataset_dir = dataset_dir.resolve()
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    set_seed(seed)

    torch_device = select_device(device)
    train_dataset = NnUNetPngDataset(dataset_dir, split="train", image_size=image_size, limit=max_train)
    val_dataset = NnUNetPngDataset(dataset_dir, split="val", image_size=image_size, limit=max_val)
    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_dataset, batch_size=1, shuffle=False, num_workers=0)

    model = TinyStructureUNet(base_channels=base_channels).to(torch_device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)
    loss_fn = BCEWithDiceLoss()
    metrics: list[dict[str, float | int]] = []

    final_train_loss = 0.0
    final_val_loss = 0.0
    for epoch in range(1, epochs + 1):
        final_train_loss = train_one_epoch(model, train_loader, optimizer, loss_fn, torch_device)
        final_val_loss = evaluate(model, val_loader, loss_fn, torch_device)
        metrics.append({"epoch": epoch, "train_loss": final_train_loss, "val_loss": final_val_loss})
        print(f"epoch={epoch} train_loss={final_train_loss:.4f} val_loss={final_val_loss:.4f}")

    torch.save(
        {
            "model_state": model.state_dict(),
            "base_channels": base_channels,
            "image_size": image_size,
        },
        output_dir / "tiny_unet.pt",
    )
    write_metrics(output_dir / "training_metrics.csv", metrics)
    write_predictions(model, val_dataset, output_dir / "predictions", torch_device, limit=min(6, len(val_dataset)))

    summary = TrainSummary(
        model="TinyStructureUNet",
        dataset_dir=str(dataset_dir),
        output_dir=str(output_dir),
        train_cases=len(train_dataset),
        val_cases=len(val_dataset),
        epochs=epochs,
        batch_size=batch_size,
        image_size=image_size,
        device=str(torch_device),
        final_train_loss=final_train_loss,
        final_val_loss=final_val_loss,
    )
    (output_dir / "summary.json").write_text(
        json.dumps(asdict(summary), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return asdict(summary)


def train_one_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    loss_fn: nn.Module,
    device: torch.device,
    max_batches: int | None = None,
) -> float:
    if max_batches is not None and max_batches < 1:
        raise ValueError("max_batches must be positive")
    model.train()
    total_loss = 0.0
    sample_count = 0
    for batch_index, (images, masks, _case_ids) in enumerate(loader):
        if max_batches is not None and batch_index >= max_batches:
            break
        images = images.to(device)
        masks = masks.to(device)
        optimizer.zero_grad(set_to_none=True)
        logits = model(images)
        loss = loss_fn(logits, masks)
        loss.backward()
        optimizer.step()
        total_loss += float(loss.item()) * images.shape[0]
        sample_count += images.shape[0]
    if sample_count == 0:
        raise ValueError("training loader did not yield a batch")
    return total_loss / sample_count


@torch.no_grad()
def evaluate(
    model: nn.Module,
    loader: DataLoader,
    loss_fn: nn.Module,
    device: torch.device,
    max_batches: int | None = None,
) -> float:
    if max_batches is not None and max_batches < 1:
        raise ValueError("max_batches must be positive")
    model.eval()
    total_loss = 0.0
    sample_count = 0
    for batch_index, (images, masks, _case_ids) in enumerate(loader):
        if max_batches is not None and batch_index >= max_batches:
            break
        images = images.to(device)
        masks = masks.to(device)
        logits = model(images)
        loss = loss_fn(logits, masks)
        total_loss += float(loss.item()) * images.shape[0]
        sample_count += images.shape[0]
    if sample_count == 0:
        raise ValueError("validation loader did not yield a batch")
    return total_loss / sample_count


@torch.no_grad()
def write_predictions(
    model: nn.Module,
    dataset: NnUNetPngDataset,
    output_dir: Path,
    device: torch.device,
    limit: int,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    model.eval()
    for index in range(limit):
        image, mask, case_id = dataset[index]
        logits = model(image.unsqueeze(0).to(device))
        probability = torch.sigmoid(logits).squeeze().cpu().numpy()
        predicted = probability >= 0.5
        original = tensor_to_uint8_image(image)
        save_mask(predicted, output_dir / f"{case_id}_mask.png")
        save_overlay(original, mask.squeeze().numpy() > 0, predicted, output_dir / f"{case_id}_overlay.png")


def load_image_tensor(path: Path, image_size: int) -> torch.Tensor:
    with Image.open(path) as image:
        image = image.convert("RGB").resize((image_size, image_size), resample=Image.BILINEAR)
    array = np.asarray(image, dtype=np.float32) / 255.0
    return torch.from_numpy(array.transpose(2, 0, 1))


def load_mask_tensor(path: Path, image_size: int) -> torch.Tensor:
    with Image.open(path) as image:
        image = image.convert("L").resize((image_size, image_size), resample=Image.NEAREST)
    array = (np.asarray(image, dtype=np.float32) > 0).astype(np.float32)
    return torch.from_numpy(array[None, :, :])


def tensor_to_uint8_image(tensor: torch.Tensor) -> np.ndarray:
    array = tensor.detach().cpu().numpy().transpose(1, 2, 0)
    return np.clip(array * 255, 0, 255).astype(np.uint8)


def save_mask(mask: np.ndarray, path: Path) -> None:
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(path)


def save_overlay(original: np.ndarray, target: np.ndarray, predicted: np.ndarray, path: Path) -> None:
    overlay = original.copy().astype(np.float32)
    overlay[target] = overlay[target] * 0.45 + np.array([37, 99, 235], dtype=np.float32) * 0.55
    overlay[predicted] = overlay[predicted] * 0.35 + np.array([239, 68, 68], dtype=np.float32) * 0.65
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8), mode="RGB").save(path)


def write_metrics(path: Path, rows: list[dict[str, float | int]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["epoch", "train_loss", "val_loss"])
        writer.writeheader()
        writer.writerows(rows)


def split_dirs(split: str) -> tuple[str, str]:
    if split == "train":
        return "imagesTr", "labelsTr"
    if split == "val":
        return "imagesVal", "labelsVal"
    if split == "test":
        return "imagesTs", "labelsTs"
    raise ValueError(f"Unsupported split: {split}")


def select_device(device: str) -> torch.device:
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(device)


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--max-train", type=int, default=32)
    parser.add_argument("--max-val", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--base-channels", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = train_tiny_unet(
        dataset_dir=args.dataset_dir,
        output_dir=args.output_dir,
        epochs=args.epochs,
        max_train=args.max_train,
        max_val=args.max_val,
        batch_size=args.batch_size,
        image_size=args.image_size,
        base_channels=args.base_channels,
        learning_rate=args.learning_rate,
        device=args.device,
        seed=args.seed,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
