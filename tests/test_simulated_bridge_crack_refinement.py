from __future__ import annotations

import unittest

import numpy as np


class SimulatedBridgeCrackRefinementTest(unittest.TestCase):
    def test_scores_retained_crack_higher_than_bridge_member(self) -> None:
        from src.evaluation.simulated_bridge_crack_refinement import (
            SimulatedBridgeRefinementConfig,
            refine_simulated_bridge_mask,
        )

        image = np.full((60, 100, 3), (62, 145, 155), dtype=np.uint8)
        candidate = np.zeros((60, 100), dtype=bool)

        candidate[34:37, 5:95] = True
        image[34:37, 5:95] = (54, 70, 72)
        candidate[8:13, 70:76] = True
        image[8:13, 70:76] = (160, 80, 220)

        for x, y in [(20, 28), (25, 27), (30, 30), (35, 29), (40, 33)]:
            candidate[y - 1 : y + 2, x - 1 : x + 2] = True
            image[y - 1 : y + 2, x - 1 : x + 2] = (16, 34, 38)

        result = refine_simulated_bridge_mask(
            image,
            candidate,
            SimulatedBridgeRefinementConfig(),
        )

        self.assertFalse(result.mask[35, 50])
        self.assertTrue(result.mask[30, 30])
        self.assertGreater(result.summary["retained_components"], 0)
        self.assertGreater(result.summary["removed_axis_runs"], 0)
        retained_scores = [
            decision.crack_confidence
            for decision in result.decisions
            if decision.reason == "retained"
        ]
        rejected_scores = [
            decision.crack_confidence
            for decision in result.decisions
            if decision.reason != "retained"
        ]
        self.assertGreater(max(retained_scores), max(rejected_scores))

    def test_rejects_edge_attached_component_even_when_dark(self) -> None:
        from src.evaluation.simulated_bridge_crack_refinement import (
            refine_simulated_bridge_mask,
        )

        image = np.full((50, 80, 3), (80, 80, 80), dtype=np.uint8)
        candidate = np.zeros((50, 80), dtype=bool)
        candidate[10:20, 0:18] = True
        image[10:20, 0:18] = (10, 20, 25)

        result = refine_simulated_bridge_mask(image, candidate)

        self.assertEqual(0, int(np.count_nonzero(result.mask)))
        self.assertIn(
            "edge_attached_bridge_structure",
            result.summary["reasons"],
        )


if __name__ == "__main__":
    unittest.main()
