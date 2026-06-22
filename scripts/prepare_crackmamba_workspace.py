"""Prepare a local nnU-Net workspace for CrackMamba experiments."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "nnunet"
    / "Dataset502_SDNETStructureCrackSample"
)
DEFAULT_WORKSPACE_DIR = PROJECT_ROOT / "crackmamba_workspace"


def prepare_workspace(
    project_root: Path = PROJECT_ROOT,
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    workspace_dir: Path = DEFAULT_WORKSPACE_DIR,
    link_mode: str = "copy",
) -> dict[str, str]:
    project_root = project_root.resolve()
    dataset_dir = resolve_path(project_root, dataset_dir)
    workspace_dir = resolve_path(project_root, workspace_dir)
    if not dataset_dir.exists():
        raise FileNotFoundError(f"Missing nnU-Net dataset directory: {dataset_dir}")

    raw_root = workspace_dir / "nnUNet_raw"
    preprocessed_root = workspace_dir / "nnUNet_preprocessed"
    results_root = workspace_dir / "nnUNet_results"
    raw_root.mkdir(parents=True, exist_ok=True)
    preprocessed_root.mkdir(parents=True, exist_ok=True)
    results_root.mkdir(parents=True, exist_ok=True)

    target_dataset = raw_root / dataset_dir.name
    ensure_dataset_available(dataset_dir, target_dataset, link_mode=link_mode)

    return {
        "dataset_name": dataset_dir.name,
        "dataset_dir": str(dataset_dir),
        "workspace_dir": str(workspace_dir),
        "nnUNet_raw": str(raw_root.resolve()),
        "nnUNet_preprocessed": str(preprocessed_root.resolve()),
        "nnUNet_results": str(results_root.resolve()),
    }


def ensure_dataset_available(source: Path, target: Path, link_mode: str) -> None:
    if link_mode not in {"copy", "symlink"}:
        raise ValueError("link_mode must be 'copy' or 'symlink'")
    if target.exists() or target.is_symlink():
        if target.resolve() == source.resolve():
            return
        if link_mode == "copy" and target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
            shutil.copytree(source, target)
            return
        raise FileExistsError(f"Target already exists and does not point to dataset: {target}")
    if link_mode == "copy":
        shutil.copytree(source, target)
        return
    try:
        target.symlink_to(source, target_is_directory=True)
    except OSError:
        shutil.copytree(source, target)


def resolve_path(project_root: Path, path: Path) -> Path:
    return path.resolve() if path.is_absolute() else (project_root / path).resolve()


def export_lines(result: dict[str, str]) -> str:
    return "\n".join(
        [
            f"export nnUNet_raw={result['nnUNet_raw']}",
            f"export nnUNet_preprocessed={result['nnUNet_preprocessed']}",
            f"export nnUNet_results={result['nnUNet_results']}",
        ]
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--workspace-dir", type=Path, default=DEFAULT_WORKSPACE_DIR)
    parser.add_argument("--link-mode", choices=["copy", "symlink"], default="copy")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = prepare_workspace(dataset_dir=args.dataset_dir, workspace_dir=args.workspace_dir, link_mode=args.link_mode)
    print("Prepared CrackMamba nnU-Net workspace.")
    print(f"Dataset: {result['dataset_name']}")
    print(export_lines(result))
    print("\nPlan/preprocess command:")
    print(
        "nnUNetv2_plan_and_preprocess "
        f"-d {result['dataset_name'].split('_', 1)[0].replace('Dataset', '')} "
        "--verify_dataset_integrity"
    )


if __name__ == "__main__":
    main()
