"""Run the bounded original CrackMamba thesis baseline locally."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.install_crackmamba_smoke_trainer import (  # noqa: E402
    install_smoke_trainer,
)
from scripts.prepare_crackmamba_evaluation_pack import (  # noqa: E402
    finalize_predictions,
    stage_evaluation_inputs,
)
from scripts.patch_crackmamba_local import patch_crackmamba_checkout  # noqa: E402


TRAINER = "nnUNetTrainerCrackMambaThesisShort"
NNUNET_BIN_DIR = Path("/home/gty/miniconda3/envs/uav_vision/bin")
TRAIN_BINARY = NNUNET_BIN_DIR / "nnUNetv2_train"
PYTHON_BINARY = NNUNET_BIN_DIR / "python"
PROFILES = {
    "baseline": {
        "model": "CrackMamba",
        "trainer": TRAINER,
        "output_name": "crackmamba_short_baseline",
    },
    "topology": {
        "model": "CrackMambaTopology",
        "trainer": "nnUNetTrainerCrackMambaTopology",
        "output_name": "crackmamba_topology",
    },
    "boundary": {
        "model": "CrackMambaBoundary",
        "trainer": "nnUNetTrainerCrackMambaBoundary",
        "output_name": "crackmamba_boundary",
    },
    "topology_boundary": {
        "model": "CrackMambaTopologyBoundary",
        "trainer": "nnUNetTrainerCrackMambaTopologyBoundary",
        "output_name": "crackmamba_topology_boundary",
    },
    "final": {
        "model": "CrackMambaTopologyBoundaryFinal",
        "trainer": "nnUNetTrainerCrackMambaFinal",
        "output_name": "crackmamba_final",
    },
}


def profile_config(profile: str) -> dict[str, str]:
    if profile not in PROFILES:
        raise ValueError(f"Unknown CrackMamba profile: {profile}")
    return dict(PROFILES[profile])


def build_environment(project_root: Path = PROJECT_ROOT) -> dict[str, str]:
    project_root = project_root.resolve()
    workspace = execution_workdir(project_root)
    environment = os.environ.copy()
    existing_pythonpath = environment.get("PYTHONPATH", "")
    pythonpath = str(project_root)
    if existing_pythonpath:
        pythonpath += os.pathsep + existing_pythonpath
    environment.update(
        {
            "nnUNet_raw": str(workspace / "nnUNet_raw"),
            "nnUNet_preprocessed": str(workspace / "nnUNet_preprocessed"),
            "nnUNet_results": str(workspace / "nnUNet_results"),
            "PYTHONUNBUFFERED": "1",
            "PYTHONPATH": pythonpath,
        }
    )
    return environment


def execution_workdir(project_root: Path = PROJECT_ROOT) -> Path:
    return project_root.resolve() / "crackmamba_workspace"


def training_protocol(profile: str = "baseline") -> dict[str, int]:
    if profile not in PROFILES:
        raise ValueError(f"Unknown CrackMamba profile: {profile}")
    if profile == "final":
        return {
            "train_cases": 128,
            "val_cases": 16,
            "epochs": 30,
            "batch_size": 1,
            "train_iterations_per_epoch": 16,
            "val_iterations_per_epoch": 4,
            "optimizer_updates": 480,
        }
    return {
        "train_cases": 64,
        "val_cases": 8,
        "epochs": 20,
        "batch_size": 1,
        "train_iterations_per_epoch": 8,
        "val_iterations_per_epoch": 2,
        "optimizer_updates": 160,
    }


def build_train_command(
    project_root: Path = PROJECT_ROOT,
    profile: str = "baseline",
) -> list[str]:
    del project_root
    config = profile_config(profile)
    return [
        str(TRAIN_BINARY),
        "502",
        "2d",
        "0",
        "-tr",
        config["trainer"],
    ]


def build_predict_command(
    project_root: Path = PROJECT_ROOT,
    profile: str = "baseline",
) -> list[str]:
    project_root = project_root.resolve()
    config = profile_config(profile)
    output_root = project_root / "output" / config["output_name"]
    return [
        str(PYTHON_BINARY),
        str(project_root / "scripts" / "predict_crackmamba_direct.py"),
        "--input-dir",
        str(output_root / "nnunet_input"),
        "--output-dir",
        str(
            output_root / "nnunet_predictions"
        ),
        "--model-dir",
        str(
            project_root
            / "crackmamba_workspace"
            / "nnUNet_results"
            / "Dataset502_SDNETStructureCrackSample"
            / f"{config['trainer']}__nnUNetPlans__2d"
        ),
        "--checkpoint-name",
        "checkpoint_best.pth",
        "--device",
        "cuda",
    ]


def checkpoint_path(
    project_root: Path = PROJECT_ROOT,
    profile: str = "baseline",
) -> Path:
    config = profile_config(profile)
    return (
        project_root.resolve()
        / "crackmamba_workspace"
        / "nnUNet_results"
        / "Dataset502_SDNETStructureCrackSample"
        / f"{config['trainer']}__nnUNetPlans__2d"
        / "fold_0"
        / "checkpoint_best.pth"
    )


def cleanup_redundant_checkpoints(fold_dir: Path) -> list[str]:
    fold_dir = fold_dir.resolve()
    best_checkpoint = fold_dir / "checkpoint_best.pth"
    if not best_checkpoint.is_file():
        raise FileNotFoundError(
            f"Refusing checkpoint cleanup without best checkpoint: {fold_dir}"
        )
    redundant = sorted(
        path
        for path in fold_dir.glob("checkpoint_*.pth")
        if path.name != "checkpoint_best.pth"
    )
    for path in redundant:
        path.unlink()
    return [path.name for path in redundant]


def read_direct_prediction_timing(
    path: Path,
    expected_cases: int,
) -> float:
    value = json.loads(path.read_text(encoding="utf-8"))
    if int(value.get("cases", -1)) != expected_cases:
        raise ValueError(
            f"Direct prediction case count does not match: {path}"
        )
    elapsed_seconds = float(value.get("elapsed_seconds", -1.0))
    if elapsed_seconds < 0:
        raise ValueError(
            f"Direct prediction elapsed time is invalid: {path}"
        )
    return elapsed_seconds


def run_training(
    project_root: Path = PROJECT_ROOT,
    profile: str = "baseline",
) -> dict[str, object]:
    project_root = project_root.resolve()
    config = profile_config(profile)
    validate_local_environment(project_root)
    install_smoke_trainer(
        project_root=project_root,
        trainer_dir=(
            project_root
            / "third_party"
            / "CrackMamba"
            / "nnunetv2"
            / "training"
            / "nnUNetTrainer"
        ),
    )
    patch_crackmamba_checkout(project_root=project_root)
    command = build_train_command(project_root, profile=profile)
    started = time.perf_counter()
    subprocess.run(
        command,
        cwd=execution_workdir(project_root),
        env=build_environment(project_root),
        check=True,
    )
    elapsed_seconds = time.perf_counter() - started
    checkpoint = checkpoint_path(project_root, profile=profile)
    if not checkpoint.is_file():
        raise FileNotFoundError(
            f"CrackMamba training did not produce best checkpoint: {checkpoint}"
        )
    removed_checkpoints = cleanup_redundant_checkpoints(checkpoint.parent)
    summary: dict[str, object] = {
        "model": config["model"],
        "profile": profile,
        "trainer": config["trainer"],
        **training_protocol(profile),
        "device": "cuda",
        "command": command,
        "elapsed_seconds": elapsed_seconds,
        "checkpoint": str(checkpoint),
        "removed_checkpoints": removed_checkpoints,
    }
    baseline_dir = project_root / "output" / config["output_name"]
    baseline_dir.mkdir(parents=True, exist_ok=True)
    (baseline_dir / "training_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def run_prediction(
    project_root: Path = PROJECT_ROOT,
    profile: str = "baseline",
) -> dict[str, object]:
    project_root = project_root.resolve()
    config = profile_config(profile)
    validate_local_environment(project_root)
    patch_crackmamba_checkout(project_root=project_root)
    checkpoint = checkpoint_path(project_root, profile=profile)
    if not checkpoint.is_file():
        raise FileNotFoundError(
            f"Run CrackMamba short training first; missing: {checkpoint}"
        )
    pack_dir = (
        project_root
        / "data"
        / "datasets"
        / "structure_crack"
        / "human_ground_truth"
        / "Dataset502_test"
    )
    profile_root = project_root / "output" / config["output_name"]
    input_dir = profile_root / "nnunet_input"
    native_dir = profile_root / "nnunet_predictions"
    output_dir = profile_root / "test_predictions"
    staging = stage_evaluation_inputs(pack_dir=pack_dir, input_dir=input_dir)
    native_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in native_dir.glob("*.png"):
        stale_path.unlink()

    command = build_predict_command(project_root, profile=profile)
    started = time.perf_counter()
    subprocess.run(
        command,
        cwd=execution_workdir(project_root),
        env=build_environment(project_root),
        check=True,
    )
    process_elapsed_seconds = time.perf_counter() - started
    inference_elapsed_seconds = read_direct_prediction_timing(
        native_dir / "direct_prediction_summary.json",
        expected_cases=int(staging["cases"]),
    )
    summary = finalize_predictions(
        pack_dir=pack_dir,
        native_prediction_dir=native_dir,
        output_dir=output_dir,
        elapsed_seconds=inference_elapsed_seconds,
        device="cuda",
        checkpoint_path=checkpoint,
        model_name=config["model"],
        trainer_name=config["trainer"],
    )
    summary["command"] = command
    summary["process_elapsed_seconds"] = process_elapsed_seconds
    (output_dir / "prediction_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def validate_local_environment(project_root: Path) -> None:
    required = [
        project_root / "third_party" / "CrackMamba" / "nnunetv2",
        project_root
        / "crackmamba_workspace"
        / "nnUNet_preprocessed"
        / "Dataset502_SDNETStructureCrackSample"
        / "nnUNetPlans.json",
        TRAIN_BINARY,
        PYTHON_BINARY,
        project_root / "scripts" / "predict_crackmamba_direct.py",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(
            "CrackMamba local environment is incomplete: "
            + ", ".join(missing)
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase",
        choices=["train", "predict", "all"],
        help="Experiment phase to execute",
    )
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        default="baseline",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.phase in {"train", "all"}:
        training = run_training(profile=args.profile)
        print(
            f"CrackMamba training finished in "
            f"{training['elapsed_seconds']:.1f} seconds."
        )
    if args.phase in {"predict", "all"}:
        prediction = run_prediction(profile=args.profile)
        print(
            f"Predicted {prediction['cases']} cases in "
            f"{prediction['elapsed_seconds']:.1f} seconds."
        )
    config = profile_config(args.profile)
    print(f"Output: {PROJECT_ROOT / 'output' / config['output_name']}")


if __name__ == "__main__":
    main()
