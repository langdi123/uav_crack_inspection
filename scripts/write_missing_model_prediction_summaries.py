"""Backfill prediction_summary.json for completed lightweight model runs."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
for key in ("segformer_lite", "ussa_net_lite", "scsegamba_lite"):
    root = ROOT / "output" / key
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    prediction = {
        "model": summary["model"],
        "architecture": summary["architecture"],
        "cases": 60,
        "device": "cuda",
        "threshold": 0.5,
        "image_size": 256,
        "elapsed_seconds": summary["prediction_seconds"],
        "milliseconds_per_case": summary["milliseconds_per_case"],
    }
    (root / "test_predictions" / "prediction_summary.json").write_text(
        json.dumps(prediction, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
