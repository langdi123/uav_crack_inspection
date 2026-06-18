"""Project-level configuration for demo algorithms."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"


DEFAULT_PLANNER_CONFIG = {
    "grid_width": 100,
    "grid_height": 70,
    "start": (7, 63),
    "goal": (92, 63),
    "battery_capacity": 430.0,
    "energy_per_meter": 1.0,
    "turn_penalty": 0.6,
    "overlap_radius": 6,
    "inspection_spacing": 12,
    "safety_margin": 1,
    "desired_standoff_distance": 4.0,
    "standoff_weight": 0.05,
    "risk_priority_weight": 10.0,
}
