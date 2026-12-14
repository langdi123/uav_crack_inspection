"""Predict CrackMamba masks in-process without nnU-Net multiprocessing."""

from __future__ import annotations

import argparse
import json
import time
from contextlib import nullcontext
from os.path import join
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import torch
except ImportError as error:  # pragma: no cover - outside CUDA environment
    raise SystemExit(
        "PyTorch is required. Use /home/gty/miniconda3/envs/uav_vision/bin/python."
    ) from error

import nnunetv2
from batchgenerators.utilities.file_and_folder_operations import load_json
from nnunetv2.inference.export_prediction import (
    convert_predicted_logits_to_segmentation_with_correct_shape,
)
from nnunetv2.utilities.find_class_by_name import recursive_find_python_class
from nnunetv2.utilities.label_handling.label_handling import (
    determine_num_input_channels,
)
from nnunetv2.utilities.plans_handling.plans_handler import PlansManager


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = (
    PROJECT_ROOT
    / "crackmamba_workspace"
    / "nnUNet_results"
    / "Dataset502_SDNETStructureCrackSample"
    / "nnUNetTrainerCrackMambaThesisShort__nnUNetPlans__2d"
)
INPUT_DIR = (
    PROJECT_ROOT / "output" / "crackmamba_short_baseline" / "nnunet_input"
)
OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "crackmamba_short_baseline"
    / "nnunet_predictions"
)


def select_main_output(
    output: torch.Tensor | list[torch.Tensor] | tuple[torch.Tensor, ...],
) -> torch.Tensor:
    if isinstance(output, (list, tuple)):
        if not output:
            raise ValueError("CrackMamba returned no deep-supervision outputs")
        return output[0]
    return output


def predict_directory(
    input_dir: Path = INPUT_DIR,
    output_dir: Path = OUTPUT_DIR,
    model_dir: Path = MODEL_DIR,
    checkpoint_name: str = "checkpoint_best.pth",
    device: str = "cuda",
    foreground_threshold: float | None = None,
    save_probabilities: bool = False,
) -> dict[str, object]:
    if foreground_threshold is not None and not 0.0 < foreground_threshold < 1.0:
        raise ValueError("foreground_threshold must be between 0 and 1")
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    model_dir = model_dir.resolve()
    image_paths = sorted(input_dir.glob("*_0000.png"))
    if not image_paths:
        raise ValueError(f"No nnU-Net input PNGs found: {input_dir}")
    checkpoint_path = model_dir / "fold_0" / checkpoint_name
    if not checkpoint_path.is_file():
        raise FileNotFoundError(f"Missing CrackMamba checkpoint: {checkpoint_path}")

    torch_device = torch.device(device)
    dataset_json = load_json(join(model_dir, "dataset.json"))
    plans_manager = PlansManager(load_json(join(model_dir, "plans.json")))
    checkpoint = torch.load(
        checkpoint_path,
        map_location="cpu",
        weights_only=False,
    )
    configuration_manager = plans_manager.get_configuration(
        checkpoint["init_args"]["configuration"]
    )
    trainer_class = recursive_find_python_class(
        join(nnunetv2.__path__[0], "training", "nnUNetTrainer"),
        checkpoint["trainer_name"],
        "nnunetv2.training.nnUNetTrainer",
    )
    if trainer_class is None:
        raise RuntimeError(
            f"Cannot find CrackMamba trainer: {checkpoint['trainer_name']}"
        )
    input_channels = determine_num_input_channels(
        plans_manager,
        configuration_manager,
        dataset_json,
    )
    network = trainer_class.build_network_architecture(
        plans_manager,
        dataset_json,
        configuration_manager,
        input_channels,
        enable_deep_supervision=True,
    )
    network.load_state_dict(checkpoint["network_weights"])
    network.to(torch_device)
    network.eval()
    preprocessor = configuration_manager.preprocessor_class(verbose=False)
    reader = plans_manager.image_reader_writer_class()
    label_manager = plans_manager.get_label_manager(dataset_json)

    output_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("*.png", "*.npz"):
        for stale_path in output_dir.glob(pattern):
            stale_path.unlink()
    started = time.perf_counter()
    foreground_pixels = 0
    for index, image_path in enumerate(image_paths, start=1):
        data, properties = reader.read_images((str(image_path),))
        preprocessed, _ = preprocessor.run_case_npy(
            data,
            None,
            properties,
            plans_manager,
            configuration_manager,
            dataset_json,
        )
        if preprocessed.ndim == 4 and preprocessed.shape[1] == 1:
            preprocessed = preprocessed[:, 0]
        if preprocessed.ndim != 3:
            raise ValueError(
                f"Unexpected preprocessed shape {preprocessed.shape}: {image_path}"
            )
        tensor = torch.from_numpy(
            np.ascontiguousarray(preprocessed)
        ).unsqueeze(0).to(torch_device)
        autocast = (
            torch.autocast("cuda", enabled=True)
            if torch_device.type == "cuda"
            else nullcontext()
        )
        with torch.no_grad(), autocast:
            main_output = select_main_output(network(tensor))
        logits = main_output[0].float().cpu()
        if logits.ndim == 3:
            logits = logits[:, None]
        return_probabilities = (
            foreground_threshold is not None or save_probabilities
        )
        converted = convert_predicted_logits_to_segmentation_with_correct_shape(
            logits,
            plans_manager,
            configuration_manager,
            label_manager,
            properties,
            return_probabilities=return_probabilities,
        )
        foreground_probability: np.ndarray | None = None
        if return_probabilities:
            segmentation, probabilities = converted
            probabilities = np.asarray(probabilities)
            if probabilities.shape[0] != 2:
                raise ValueError(
                    f"Expected two class probabilities, got {probabilities.shape}"
                )
            foreground_probability = np.asarray(probabilities[1]).squeeze()
            if foreground_threshold is not None:
                segmentation = foreground_probability >= foreground_threshold
        else:
            segmentation = converted
        segmentation = np.asarray(segmentation, dtype=np.uint8).squeeze()
        case_id = image_path.name.removesuffix("_0000.png")
        if save_probabilities and foreground_probability is not None:
            np.savez_compressed(
                output_dir / f"{case_id}_probability.npz",
                foreground_probability=foreground_probability.astype(np.float32),
            )
        foreground_pixels += int(np.count_nonzero(segmentation))
        Image.fromarray(segmentation, mode="L").save(
            output_dir / f"{case_id}.png"
        )
        if index == 1 or index % 10 == 0 or index == len(image_paths):
            print(f"Predicted {index}/{len(image_paths)} cases.", flush=True)

    elapsed_seconds = time.perf_counter() - started
    summary: dict[str, object] = {
        "model": "CrackMamba",
        "mode": "single_process_direct_full_patch",
        "checkpoint": str(checkpoint_path),
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "cases": len(image_paths),
        "device": str(torch_device),
        "foreground_threshold": foreground_threshold,
        "saved_probabilities": save_probabilities,
        "foreground_pixels": foreground_pixels,
        "elapsed_seconds": elapsed_seconds,
        "milliseconds_per_case": elapsed_seconds * 1000.0 / len(image_paths),
    }
    (output_dir / "direct_prediction_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    parser.add_argument(
        "--checkpoint-name",
        default="checkpoint_best.pth",
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--foreground-threshold", type=float)
    parser.add_argument(
        "--save-probabilities",
        action="store_true",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = predict_directory(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        model_dir=args.model_dir,
        checkpoint_name=args.checkpoint_name,
        device=args.device,
        foreground_threshold=args.foreground_threshold,
        save_probabilities=args.save_probabilities,
    )
    print(
        f"Predicted {summary['cases']} CrackMamba cases at "
        f"{summary['milliseconds_per_case']:.2f} ms/case."
    )


if __name__ == "__main__":
    main()
