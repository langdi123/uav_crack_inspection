from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
sys.path.insert(0, str(ROS_PACKAGE_ROOT))


class PolylineRouteTest(unittest.TestCase):
    def test_samples_by_clamped_arc_length(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute, distance, interpolate

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])

        self.assertAlmostEqual(20.0, route.total_length)
        self.assertEqual((5.0, 0.0, 0.0), route.sample(5.0))
        self.assertEqual((10.0, 5.0, 0.0), route.sample(15.0))
        self.assertEqual((0.0, 0.0, 0.0), route.sample(-1.0))
        self.assertEqual((10.0, 10.0, 0.0), route.sample(21.0))
        self.assertAlmostEqual(5.0, distance((0.0, 0.0, 0.0), (3.0, 4.0, 0.0)))
        self.assertEqual((2.5, 0.0, 0.0), interpolate((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), 0.25))

    def test_projects_to_nearest_point_inside_progress_window(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])

        projection = route.project(
            point=(9.5, 2.0, 0.0),
            minimum_progress_m=8.0,
            maximum_progress_m=18.0,
        )

        self.assertAlmostEqual(12.0, projection.progress_m)
        self.assertLess(projection.distance_m, 0.6)
        self.assertEqual((10.0, 2.0, 0.0), projection.point)
        self.assertEqual(1, projection.segment_index)

    def test_rejects_route_without_two_distinct_points(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        with self.assertRaisesRegex(ValueError, "two distinct points"):
            PolylineRoute([(1.0, 2.0, 3.0), (1.0, 2.0, 3.0), (1.0, 2.0, 3.0)])

    def test_projection_does_not_cross_maximum_progress_boundary(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])

        projection = route.project(
            point=(10.0, 9.0, 0.0),
            minimum_progress_m=0.0,
            maximum_progress_m=12.0,
        )

        self.assertAlmostEqual(12.0, projection.progress_m)
        self.assertEqual((10.0, 2.0, 0.0), projection.point)

    def test_inverted_window_collapses_to_clamped_lower_boundary(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])

        projection = route.project(
            point=(0.0, 0.0, 0.0),
            minimum_progress_m=25.0,
            maximum_progress_m=5.0,
        )

        self.assertAlmostEqual(route.total_length, projection.progress_m)
        self.assertEqual(route.sample(route.total_length), projection.point)


if __name__ == "__main__":
    unittest.main()
