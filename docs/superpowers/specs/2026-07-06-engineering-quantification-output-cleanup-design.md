# Engineering Quantification and Output Cleanup Design

## Goal

Create an auditable crack measurement pipeline from Final geometry masks and
remove obsolete visual experiment outputs without deleting current Final,
flight, planning, or 3D assets.

## Measurement integrity

Dataset502 test images have no per-image standoff, camera calibration, or
calibration board. Gazebo camera parameters cannot be applied to SDNET images.
The pipeline therefore supports two honest states:

1. calibrated: emit physical measurements and uncertainty bounds;
2. calibration required: emit complete pixel measurements and blank physical
   fields.

No assumed scale is inserted into the Final test report.

## Quantification

For every binary mask:

- area in pixels;
- weighted eight-connected skeleton length in pixels;
- average width `area / skeleton_length`;
- approximate maximum width from a two-pass chamfer distance transform;
- connected-component count.

With `mm_per_pixel`:

```text
length_mm = length_px * mm_per_pixel
average_width_mm = average_width_px * mm_per_pixel
maximum_width_mm = maximum_width_px * mm_per_pixel
area_mm2 = area_px * mm_per_pixel^2
```

Calibration uncertainty produces lower and upper physical bounds.

## Damage grading

Grading is optional and requires:

- light/moderate maximum-width thresholds in millimetres;
- a non-empty standard or paper source;
- calibrated scale;
- adequate resolution: two pixels must be no larger than the first grade
  threshold.

Otherwise grade is `unclassified` with an explicit reason:
`calibration_required`, `standard_required`, or
`insufficient_resolution`.

Repository templates expose the required fields but contain no invented
official thresholds.

## Outputs

`output/engineering_quantification/` contains:

- `measurements.csv`;
- `measurements.json`;
- `summary.json`;
- `engineering_report.md`;
- measurement overlays;
- calibration and grading templates.

The initial Final report is pixel-complete and explicitly pending physical
calibration and standard confirmation.

## Cleanup scope

Keep:

- `crackmamba_final/`;
- `crackmamba_final_geometry/`;
- `segmentation_evaluation/`;
- planning, mission, PX4/Gazebo capture, 3D projection, and report assets;
- dataset audit and current waypoint files.

Delete obsolete visual development outputs after measurement verification:

- `crackmamba_short_baseline/`;
- `crackmamba_topology/`;
- `crackmamba_topology_boundary/`;
- `crackmamba_topology_boundary_geometry/`;
- `tiny_structure_unet/`;
- `standard_structure_unet/`;
- `structure_crack_seed_test/`;
- `crack_detection_samples/`;
- `model_prediction_quantification/`;
- old standalone baseline/sample images and smoke logs.

Historical metrics remain in `segmentation_evaluation/` and the eight-method
comparison. Cleanup must resolve every target under the project `output/`
directory before deletion and write `cleanup_manifest.json`.

## Acceptance

- Synthetic tests prove pixel and physical formulas, uncertainty, grading
  guards, and missing-calibration behavior.
- All 60 Final geometry masks are quantified.
- Physical and grade fields are not fabricated.
- Output cleanup removes only the approved obsolete list.
- Final predictions, evaluation, flight, planning, and 3D assets remain.
- Full tests and `git diff --check` pass.
- No commit, push, release, package creation, ROS2, or PX4 run.
