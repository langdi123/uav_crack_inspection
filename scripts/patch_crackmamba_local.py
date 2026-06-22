"""Apply project-local compatibility patches to the CrackMamba checkout."""

from __future__ import annotations

import argparse
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CRACKMAMBA_DIR = PROJECT_ROOT / "third_party" / "CrackMamba"
RUN_TRAINING_PATH = CRACKMAMBA_DIR / "nnunetv2" / "run" / "run_training.py"
TRAINER_PATH = CRACKMAMBA_DIR / "nnunetv2" / "training" / "nnUNetTrainer" / "nnUNetTrainer.py"
PREPROCESSOR_PATH = CRACKMAMBA_DIR / "nnunetv2" / "preprocessing" / "preprocessors" / "default_preprocessor.py"

GPU_ONE_LINE = "os.environ['CUDA_VISIBLE_DEVICES'] = '1'"
PATCHED_GPU_LINE = (
    "# Project patch: Do not override CUDA_VISIBLE_DEVICES here. "
    "Set it in the shell when needed."
)
PREDICTOR_IMPORT_LINE = "from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor"
PATCHED_PREDICTOR_IMPORT = (
    "# Project patch: import nnUNetPredictor lazily in perform_actual_validation.\n"
    "nnUNetPredictor = None"
)
PREDICTOR_CALL_LINE = "        predictor = nnUNetPredictor("
LAZY_PREDICTOR_CALL = (
    "        global nnUNetPredictor\n"
    "        if nnUNetPredictor is None:\n"
    "            from nnunetv2.inference import predict_from_raw_data as _predict_from_raw_data\n"
    "            nnUNetPredictor = _predict_from_raw_data.nnUNetPredictor\n"
    "        predictor = nnUNetPredictor("
)
CHANNEL_PROPERTY_LINE = "intensityproperties=foreground_intensity_properties_per_channel[str(c)])"
CHANNEL_PROPERTY_FALLBACK = (
    'intensityproperties=foreground_intensity_properties_per_channel.get(str(c), '
    'foreground_intensity_properties_per_channel["0"]))'
)


def patch_crackmamba_checkout(
    project_root: Path = PROJECT_ROOT,
    run_training_path: Path | None = None,
    trainer_path: Path | None = None,
    preprocessor_path: Path | None = None,
) -> bool:
    run_training_path = run_training_path or project_root / "third_party" / "CrackMamba" / "nnunetv2" / "run" / "run_training.py"
    trainer_path = trainer_path or project_root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer" / "nnUNetTrainer.py"
    preprocessor_path = preprocessor_path or project_root / "third_party" / "CrackMamba" / "nnunetv2" / "preprocessing" / "preprocessors" / "default_preprocessor.py"
    run_training_path = run_training_path.resolve()
    trainer_path = trainer_path.resolve()
    preprocessor_path = preprocessor_path.resolve()
    if not run_training_path.exists():
        raise FileNotFoundError(f"CrackMamba training entry not found: {run_training_path}")
    if not trainer_path.exists():
        raise FileNotFoundError(f"CrackMamba trainer base not found: {trainer_path}")
    if not preprocessor_path.exists():
        raise FileNotFoundError(f"CrackMamba preprocessor not found: {preprocessor_path}")

    patched = False
    content = run_training_path.read_text(encoding="utf-8")
    if GPU_ONE_LINE in content:
        run_training_path.write_text(content.replace(GPU_ONE_LINE, PATCHED_GPU_LINE), encoding="utf-8")
        patched = True

    trainer_content = trainer_path.read_text(encoding="utf-8")
    updated_trainer = trainer_content
    if PREDICTOR_IMPORT_LINE in updated_trainer:
        updated_trainer = updated_trainer.replace(PREDICTOR_IMPORT_LINE, PATCHED_PREDICTOR_IMPORT, 1)
    if "global nnUNetPredictor" not in updated_trainer and PREDICTOR_CALL_LINE in updated_trainer:
        updated_trainer = updated_trainer.replace(PREDICTOR_CALL_LINE, LAZY_PREDICTOR_CALL, 1)
    if updated_trainer != trainer_content:
        trainer_path.write_text(updated_trainer, encoding="utf-8")
        patched = True

    preprocessor_content = preprocessor_path.read_text(encoding="utf-8")
    updated_preprocessor = preprocessor_content.replace(CHANNEL_PROPERTY_LINE, CHANNEL_PROPERTY_FALLBACK, 1)
    if updated_preprocessor != preprocessor_content:
        preprocessor_path.write_text(updated_preprocessor, encoding="utf-8")
        patched = True

    return patched


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-training-path", type=Path, default=RUN_TRAINING_PATH)
    parser.add_argument("--trainer-path", type=Path, default=TRAINER_PATH)
    parser.add_argument("--preprocessor-path", type=Path, default=PREPROCESSOR_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    patched = patch_crackmamba_checkout(
        run_training_path=args.run_training_path,
        trainer_path=args.trainer_path,
        preprocessor_path=args.preprocessor_path,
    )
    status = "patched" if patched else "already patched"
    print(f"CrackMamba local compatibility patches: {status}")


if __name__ == "__main__":
    main()
