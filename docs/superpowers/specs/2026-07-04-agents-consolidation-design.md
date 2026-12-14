# AGENTS.md Consolidation Design

## Goal

Rewrite `AGENTS.md` as one concise, authoritative project-memory document. Delete duplicated chat summaries and obsolete version narratives instead of moving them into another archive.

## Source-of-truth date

The rewritten document describes project state as of 2026-07-04. Newer sections never coexist with contradictory historical sections.

## Required content

The document retains:

1. Project objective and the planning, vision-quantification, and cross-dimensional localization research themes.
2. The seven-layer software architecture, principal data flow, and key files.
3. The accepted v0.6.0 PX4 SITL status:
   - 16 three-dimensional waypoints.
   - Four unique inspection features, each visited once.
   - Dynamic cyan UAV-to-Carrot line only.
   - No orange Carrot sphere or fixed route preview.
   - Takeoff, inspection, capture, return, `NAV_LAND`, touchdown, and disarm manually accepted by the user.
4. Accurate dataset, Tiny U-Net, CrackMamba, quantification, and three-dimensional projection status.
5. Explicit boundaries between implemented prototypes, automated verification, manual acceptance, and publishable research conclusions.
6. The current roadmap, led by human ground truth and formal visual evaluation.
7. Standard commands and collaboration constraints.
8. A compact version milestone table without chat transcripts.

## Content to delete

Delete:

- Dated chat summaries and conversational reconstruction.
- Repeated explanations of the same architecture or algorithm.
- Obsolete 47-waypoint requirements presented as current behavior.
- Old orange-Carrot, fixed-route, repeated-inspection, and historical test-count descriptions outside the compact version table.
- Superseded priorities such as the monitoring UI being the immediate P0.
- Commands or validation claims that conflict with the accepted current state.
- Long paper-writing templates that duplicate the research themes.

## Current priority order

The consolidated roadmap is:

1. Create a human-corrected test set and unified evaluation pipeline.
2. Formally train and compare CrackMamba with Tiny U-Net and U-Net baselines.
3. Add topology and boundary-aware segmentation improvements with ablation experiments.
4. Calibrate crack length and width to physical units and define defensible damage grades.
5. Automate capture-to-segmentation-to-quantification-to-localization reporting.
6. Measure three-dimensional localization error.
7. Implement the approved S-curve speed-planning design after the higher-value research evidence is established.
8. Add monitoring UI and defense assets after interfaces stabilize.

## Accuracy rules

- Tiny U-Net images are never described as CrackMamba results.
- Pseudo masks are never described as human ground truth.
- Pixel measurements are never described as calibrated millimetre measurements.
- CrackMamba smoke training is never described as formal training.
- Dynamic cyan guidance is described as visualization, not flight control.
- Two-dimensional improved A* plus three-dimensional lifting and AABB validation is never described as full voxel A*.
- v0.6.0 manual acceptance is recorded from the user's confirmation; later S-curve work requires its own verification.
- SCI Q1 is a research target, not a guaranteed publication outcome.

## Size and style

- Target approximately 400–600 lines.
- Use short sections, lists, tables, and code blocks.
- Put current state before background details.
- State one fact once.
- Use direct Chinese suitable for future Codex collaborators.

## Delivery constraints

- Rewrite the existing file in place.
- Do not create a history archive.
- Do not commit, push, or create a ZIP.
- Validate headings, obsolete phrases, links/paths, formatting, and line count after rewriting.
