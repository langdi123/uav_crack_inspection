# Crack Geometry Postprocessing Design

## Goal

Reduce isolated texture, pore, shadow, and circular-hole false positives after
CrackMamba topology-boundary inference without changing or hiding raw model
predictions.

## Alternatives

1. Geometry-aware connected-component filtering: dependency-free,
   interpretable, fast, and directly related to crack morphology. Selected.
2. Probability-threshold calibration: useful but current retained outputs are
   binary masks and changing inference output would expand scope.
3. CRF or learned refinement network: higher resource cost, new dependencies,
   and another training problem; excluded from the thesis-minimum path.

## Method

Analyze every eight-connected foreground component and record:

- area;
- bounding-box fill ratio;
- covariance-derived major/minor axes and elongation;
- skeleton length;
- mean-width proxy `area / covariance_major_axis_length`.

Skeleton length remains an audit field but is not used as the width
denominator because pixel-grid thinning can over-contract two-pixel diagonal
lines.

A component is retained only when:

```text
area >= min_area
and mean_width <= max_mean_width
and (
    elongation >= min_elongation
    or fill_ratio <= max_fill_ratio
)
```

This preserves long, thin, branching components while suppressing tiny noise
and compact filled regions. Empty masks remain valid.

## Parameter selection

Parameters are selected only on the independent 60-case Dataset502 validation
split in `imagesVal/labelsVal`. The fixed 60-case human-spot-checked test pack
must not participate in selection.

The candidate grid is declared before evaluation:

```text
min_area: 1, 4, 8, 16
shape profile:
  unrestricted = min_elongation 1.0, max_fill_ratio 1.0
  moderate     = min_elongation 1.5, max_fill_ratio 0.65
  strict       = min_elongation 2.0, max_fill_ratio 0.45
max_mean_width: unlimited, 12, 8
```

There are 36 candidates. Select the highest validation macro Dice candidate
whose macro recall is no more than 0.03 below the raw validation recall.
Tie-break by higher precision, then higher recall, then fewer removed pixels.
Write every candidate and the chosen configuration to disk.

## Data flow

```text
frozen topology-boundary checkpoint
-> 60 validation predictions
-> component geometry cache
-> 36 validation candidates
-> frozen chosen configuration
-> raw 60-case test predictions
-> cleaned masks and overlays
-> unified raw-versus-cleaned evaluation
```

Raw masks in `output/crackmamba_topology_boundary/test_predictions/` are never
modified. Cleaned artifacts use
`output/crackmamba_topology_boundary_geometry/test_predictions/`.

## Thesis contribution

The contribution is a reproducible two-stage crack-specific method:

```text
topology-boundary dual-constrained segmentation
+ geometry-consistency component selection
```

The neural network handles appearance and continuity; the geometry stage
enforces the expected slender morphology before engineering quantification.
The thesis must report raw and postprocessed results separately and must not
describe a filtered mask as the raw neural-network output.

## Acceptance

- Tests prove small and compact blobs are removed while thin, diagonal, and
  branching cracks are retained.
- Component reports expose the reason each component was retained or removed.
- Validation prediction contains exactly 60 cases.
- Selection contains exactly 36 candidates and records raw metrics.
- The chosen configuration is frozen before test evaluation.
- Test output contains 60 masks, 60 overlays, and zero missing cases.
- Raw and cleaned metrics are compared honestly; if filtering does not improve
  test metrics, raw results remain the primary result.
- No external downloads, Git delivery actions, ROS2, PX4, or packaging.
