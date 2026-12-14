"""Install a tiny CrackMamba trainer for pipeline smoke tests.

The official CrackMamba trainer runs a full training schedule. This helper
adds a local trainer class to the editable CrackMamba checkout so that
nnUNetv2_train can validate the data/model/training path with one epoch and
one iteration.
"""

from __future__ import annotations

import argparse
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TRAINER_DIR = PROJECT_ROOT / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer"
TRAINER_FILENAME = "nnUNetTrainerCrackMambaSmoke.py"
TINY_TRAINER_FILENAME = "nnUNetTrainerCrackMambaTinySmoke.py"
THESIS_SHORT_TRAINER_FILENAME = "nnUNetTrainerCrackMambaThesisShort.py"
TOPOLOGY_TRAINER_FILENAME = "nnUNetTrainerCrackMambaTopology.py"
BOUNDARY_TRAINER_FILENAME = "nnUNetTrainerCrackMambaBoundary.py"
TOPOLOGY_BOUNDARY_TRAINER_FILENAME = (
    "nnUNetTrainerCrackMambaTopologyBoundary.py"
)
FINAL_TRAINER_FILENAME = "nnUNetTrainerCrackMambaFinal.py"


SMOKE_TRAINER_CODE = '''"""Smoke-test trainer for the project CrackMamba pipeline."""

import torch
from torch import nn

import nnunetv2.training.nnUNetTrainer.nnUNetTrainer as base_trainer
from nnunetv2.nets.CrackMamba import get_crackmamba_from_plans
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMamba import nnUNetTrainerCrackMamba
from nnunetv2.utilities.plans_handling.plans_handler import ConfigurationManager, PlansManager


class nnUNetTrainerCrackMambaSmoke(nnUNetTrainerCrackMamba):
    """One-epoch CrackMamba trainer for environment and data checks."""

    def __init__(
        self,
        plans: dict,
        configuration: str,
        fold: int,
        dataset_json: dict,
        unpack_dataset: bool = True,
        device: torch.device = torch.device("cuda"),
    ):
        _original_grad_scaler = base_trainer.GradScaler
        base_trainer.GradScaler = lambda: None
        try:
            super().__init__(plans, configuration, fold, dataset_json, unpack_dataset, device)
        finally:
            base_trainer.GradScaler = _original_grad_scaler
        self.num_epochs = 1
        self.num_iterations_per_epoch = 1
        self.num_val_iterations_per_epoch = 1
        self.save_every = 1
        self.freeze_encoder_epochs = 0
        self.early_stop_epoch = 1

    @staticmethod
    def build_network_architecture(
        plans_manager: PlansManager,
        dataset_json,
        configuration_manager: ConfigurationManager,
        num_input_channels,
        enable_deep_supervision: bool = True,
    ) -> nn.Module:
        return get_crackmamba_from_plans(
            plans_manager,
            dataset_json,
            configuration_manager,
            num_input_channels,
            deep_supervision=enable_deep_supervision,
            use_pretrain=False,
        )

    def perform_actual_validation(self, save_probabilities: bool = False):
        self.print_to_log_file(
            "Skipping full sliding-window validation in CrackMamba smoke trainer.",
            also_print_to_console=True,
        )
'''


TINY_SMOKE_TRAINER_CODE = '''"""Batch-1 CrackMamba smoke trainer for low-memory GPUs."""

import torch

from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaSmoke import nnUNetTrainerCrackMambaSmoke


class nnUNetTrainerCrackMambaTinySmoke(nnUNetTrainerCrackMambaSmoke):
    """Single-batch CrackMamba trainer for RTX 8GB smoke checks."""

    def __init__(
        self,
        plans: dict,
        configuration: str,
        fold: int,
        dataset_json: dict,
        unpack_dataset: bool = True,
        device: torch.device = torch.device("cuda"),
    ):
        super().__init__(plans, configuration, fold, dataset_json, unpack_dataset, device)
        self.batch_size = 1
        self.num_epochs = 1
        self.num_iterations_per_epoch = 1
        self.num_val_iterations_per_epoch = 1
        self.save_every = 1
        self.early_stop_epoch = 1
'''

THESIS_SHORT_TRAINER_CODE = '''"""Bounded original CrackMamba baseline for thesis experiments."""

import torch

from nnunetv2.training.dataloading.nnunet_dataset import nnUNetDataset
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaTinySmoke import (
    nnUNetTrainerCrackMambaTinySmoke,
)


class nnUNetTrainerCrackMambaThesisShort(nnUNetTrainerCrackMambaTinySmoke):
    """Controlled batch-1 baseline using a deterministic 64/8 subset."""

    def __init__(
        self,
        plans: dict,
        configuration: str,
        fold: int,
        dataset_json: dict,
        unpack_dataset: bool = True,
        device: torch.device = torch.device("cuda"),
    ):
        super().__init__(
            plans,
            configuration,
            fold,
            dataset_json,
            unpack_dataset,
            device,
        )
        self.batch_size = 1
        self.num_epochs = 20
        self.num_iterations_per_epoch = 8
        self.num_val_iterations_per_epoch = 2
        self.save_every = 100
        self.freeze_encoder_epochs = 0
        self.early_stop_epoch = 20

    @staticmethod
    def build_network_architecture(
        plans_manager,
        dataset_json,
        configuration_manager,
        num_input_channels,
        enable_deep_supervision: bool = True,
    ):
        return nnUNetTrainerCrackMambaTinySmoke.build_network_architecture(
            plans_manager,
            dataset_json,
            configuration_manager,
            num_input_channels,
            enable_deep_supervision=True,
        )

    def do_split(self):
        dataset = nnUNetDataset(
            self.preprocessed_dataset_folder,
            case_identifiers=None,
            num_images_properties_loading_threshold=0,
            folder_with_segs_from_previous_stage=(
                self.folder_with_segs_from_previous_stage
            ),
        )
        case_identifiers = sorted(dataset.keys())
        if len(case_identifiers) < 72:
            raise RuntimeError(
                "CrackMamba thesis short trainer requires at least 72 cases"
            )
        train_keys = case_identifiers[:64]
        val_keys = case_identifiers[64:72]
        self.print_to_log_file(
            "Using deterministic thesis split: 64 train / 8 validation"
        )
        return train_keys, val_keys
'''

TOPOLOGY_TRAINER_CODE = '''"""CrackMamba trainer with differentiable topology continuity loss."""

from src.training.topology_loss import TopologyAwareLoss
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaThesisShort import (
    nnUNetTrainerCrackMambaThesisShort,
)


class nnUNetTrainerCrackMambaTopology(nnUNetTrainerCrackMambaThesisShort):
    """Controlled CrackMamba ablation with full-resolution soft-clDice."""

    def _build_loss(self):
        return TopologyAwareLoss(
            super()._build_loss(),
            topology_weight=0.2,
            iterations=5,
        )
'''

BOUNDARY_TRAINER_CODE = '''"""CrackMamba trainer with a tolerant boundary loss."""

from src.training.topology_loss import BoundaryAwareLoss
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaThesisShort import (
    nnUNetTrainerCrackMambaThesisShort,
)


class nnUNetTrainerCrackMambaBoundary(nnUNetTrainerCrackMambaThesisShort):
    """Controlled CrackMamba ablation with only the boundary constraint."""

    def _build_loss(self):
        return BoundaryAwareLoss(
            super()._build_loss(),
            boundary_weight=0.1,
            boundary_tolerance=2,
        )
'''

TOPOLOGY_BOUNDARY_TRAINER_CODE = '''"""CrackMamba trainer with topology-boundary dual constraints."""

from src.training.topology_loss import TopologyBoundaryAwareLoss
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaThesisShort import (
    nnUNetTrainerCrackMambaThesisShort,
)


class nnUNetTrainerCrackMambaTopologyBoundary(
    nnUNetTrainerCrackMambaThesisShort
):
    """Controlled ablation with crack topology and tolerant boundaries."""

    def _build_loss(self):
        return TopologyBoundaryAwareLoss(
            super()._build_loss(),
            topology_weight=0.2,
            boundary_weight=0.1,
            iterations=5,
            boundary_tolerance=2,
        )
'''

FINAL_TRAINER_CODE = '''"""Enhanced thesis-final CrackMamba trainer."""

import torch

from nnunetv2.training.dataloading.nnunet_dataset import nnUNetDataset
from nnunetv2.training.nnUNetTrainer.nnUNetTrainerCrackMambaTopologyBoundary import (
    nnUNetTrainerCrackMambaTopologyBoundary,
)


class nnUNetTrainerCrackMambaFinal(
    nnUNetTrainerCrackMambaTopologyBoundary
):
    """Topology-boundary model with broader deterministic training coverage."""

    def __init__(
        self,
        plans: dict,
        configuration: str,
        fold: int,
        dataset_json: dict,
        unpack_dataset: bool = True,
        device: torch.device = torch.device("cuda"),
    ):
        super().__init__(
            plans,
            configuration,
            fold,
            dataset_json,
            unpack_dataset,
            device,
        )
        self.batch_size = 1
        self.num_epochs = 30
        self.num_iterations_per_epoch = 16
        self.num_val_iterations_per_epoch = 4
        self.save_every = 100
        self.freeze_encoder_epochs = 0
        self.early_stop_epoch = 30

    def do_split(self):
        dataset = nnUNetDataset(
            self.preprocessed_dataset_folder,
            case_identifiers=None,
            num_images_properties_loading_threshold=0,
            folder_with_segs_from_previous_stage=(
                self.folder_with_segs_from_previous_stage
            ),
        )
        case_identifiers = sorted(dataset.keys())
        if len(case_identifiers) < 144:
            raise RuntimeError(
                "CrackMamba final trainer requires at least 144 cases"
            )
        train_keys = case_identifiers[:128]
        val_keys = case_identifiers[128:144]
        self.print_to_log_file(
            "Using deterministic final split: 128 train / 16 validation"
        )
        return train_keys, val_keys
'''


def install_smoke_trainer(
    project_root: Path = PROJECT_ROOT,
    trainer_dir: Path = TRAINER_DIR,
) -> Path:
    trainer_dir = resolve_path(project_root, trainer_dir)
    trainer_dir.mkdir(parents=True, exist_ok=True)
    trainer_path = trainer_dir / TRAINER_FILENAME
    trainer_path.write_text(SMOKE_TRAINER_CODE, encoding="utf-8")
    tiny_trainer_path = trainer_dir / TINY_TRAINER_FILENAME
    tiny_trainer_path.write_text(TINY_SMOKE_TRAINER_CODE, encoding="utf-8")
    thesis_short_path = trainer_dir / THESIS_SHORT_TRAINER_FILENAME
    thesis_short_path.write_text(
        THESIS_SHORT_TRAINER_CODE,
        encoding="utf-8",
    )
    topology_path = trainer_dir / TOPOLOGY_TRAINER_FILENAME
    topology_path.write_text(TOPOLOGY_TRAINER_CODE, encoding="utf-8")
    boundary_path = trainer_dir / BOUNDARY_TRAINER_FILENAME
    boundary_path.write_text(BOUNDARY_TRAINER_CODE, encoding="utf-8")
    topology_boundary_path = (
        trainer_dir / TOPOLOGY_BOUNDARY_TRAINER_FILENAME
    )
    topology_boundary_path.write_text(
        TOPOLOGY_BOUNDARY_TRAINER_CODE,
        encoding="utf-8",
    )
    final_path = trainer_dir / FINAL_TRAINER_FILENAME
    final_path.write_text(FINAL_TRAINER_CODE, encoding="utf-8")
    return trainer_path


def resolve_path(project_root: Path, path: Path) -> Path:
    return path.resolve() if path.is_absolute() else (project_root / path).resolve()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trainer-dir", type=Path, default=TRAINER_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    trainer_path = install_smoke_trainer(trainer_dir=args.trainer_dir)
    print(f"Installed smoke trainer: {trainer_path}")
    print("Trainer class: nnUNetTrainerCrackMambaSmoke")
    print("Trainer class: nnUNetTrainerCrackMambaTinySmoke")
    print("Trainer class: nnUNetTrainerCrackMambaThesisShort")
    print("Trainer class: nnUNetTrainerCrackMambaTopology")
    print("Trainer class: nnUNetTrainerCrackMambaBoundary")
    print("Trainer class: nnUNetTrainerCrackMambaTopologyBoundary")
    print("Trainer class: nnUNetTrainerCrackMambaFinal")


if __name__ == "__main__":
    main()
