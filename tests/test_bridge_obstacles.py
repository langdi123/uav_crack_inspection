from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


class BridgeObstacleTest(unittest.TestCase):
    def test_bridge_obstacles_include_major_structural_volumes(self) -> None:
        from mapping.bridge_obstacles import BRIDGE_CLEARANCE_M, bridge_obstacle_boxes

        names = {box.name for box in bridge_obstacle_boxes()}
        self.assertTrue(
            {
                "bridge_deck_slab",
                "box_girder",
                "left_railing",
                "right_railing",
                "pier_left",
                "pier_right",
                "pier_cap_left",
                "pier_cap_right",
            }.issubset(names)
        )
        self.assertGreaterEqual(BRIDGE_CLEARANCE_M, 1.55)

    def test_inflated_box_blocks_crossing_segment_but_not_external_corridor(self) -> None:
        from mapping.bridge_obstacles import (
            BRIDGE_CLEARANCE_M,
            bridge_obstacle_boxes,
            inflate_box,
            segment_intersects_box,
        )

        girder = next(box for box in bridge_obstacle_boxes() if box.name == "box_girder")
        inflated = inflate_box(girder, BRIDGE_CLEARANCE_M)

        self.assertTrue(
            segment_intersects_box(
                (25.0, 17.0, 9.0),
                (75.0, 17.0, 9.0),
                inflated,
            )
        )
        self.assertFalse(
            segment_intersects_box(
                (25.0, 10.0, 13.5),
                (75.0, 10.0, 13.5),
                inflated,
            )
        )

    def test_point_inside_inflated_pier_is_rejected(self) -> None:
        from mapping.bridge_obstacles import (
            BRIDGE_CLEARANCE_M,
            bridge_obstacle_boxes,
            inflate_box,
            point_inside_box,
        )

        pier = next(box for box in bridge_obstacle_boxes() if box.name == "pier_left")
        inflated = inflate_box(pier, BRIDGE_CLEARANCE_M)
        self.assertTrue(point_inside_box((30.0, 17.0, 4.0), inflated))
        self.assertFalse(point_inside_box((30.0, 10.0, 4.0), inflated))


if __name__ == "__main__":
    unittest.main()
