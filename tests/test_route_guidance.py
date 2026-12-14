from __future__ import annotations

import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
sys.path.insert(0, str(ROS_PACKAGE_ROOT))


class PolylineRouteTest(unittest.TestCase):
    def test_samples_by_clamped_arc_length(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute, distance, interpolate

        route = PolylineRoute([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [10.0, 10.0, 0.0]])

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
            point=[9.5, 2.0, 0.0],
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

    def test_rejects_segment_when_cumulative_length_cannot_increase(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            PolylineRoute([(0.0, 0.0, 0.0), (1e200, 0.0, 0.0), (1e200, 1.0, 0.0)])

    def test_rejects_empty_and_single_point_routes(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        for points in ([], [(1.0, 2.0, 3.0)]):
            with self.subTest(points=points), self.assertRaisesRegex(ValueError, "two distinct points"):
                PolylineRoute(points)

    def test_rejects_route_points_that_are_not_finite_three_dimensional_values(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        invalid_points = (
            [(0.0, 0.0), (1.0, 1.0, 1.0)],
            [(0.0, 0.0, 0.0, 0.0), (1.0, 1.0, 1.0)],
            [(0.0, float("nan"), 0.0), (1.0, 1.0, 1.0)],
            [(0.0, float("inf"), 0.0), (1.0, 1.0, 1.0)],
            [(0.0, float("-inf"), 0.0), (1.0, 1.0, 1.0)],
        )
        for points in invalid_points:
            with self.subTest(points=points), self.assertRaises(ValueError):
                PolylineRoute(points)

    def test_rejects_non_finite_sample_progress(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)])

        for progress in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(progress=progress), self.assertRaises(ValueError):
                route.sample(progress)

    def test_rejects_invalid_projection_point_and_progress_window(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)])

        for point in ((1.0, 2.0), (1.0, 2.0, 3.0, 4.0), (float("nan"), 0.0, 0.0)):
            with self.subTest(point=point), self.assertRaises(ValueError):
                route.project(point=point)

        for minimum in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(minimum=minimum), self.assertRaises(ValueError):
                route.project(point=(0.0, 0.0, 0.0), minimum_progress_m=minimum)

        for maximum in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(maximum=maximum), self.assertRaises(ValueError):
                route.project(point=(0.0, 0.0, 0.0), maximum_progress_m=maximum)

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

    def test_projection_vertex_uses_outgoing_segment_except_at_route_end(self) -> None:
        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])

        vertex = route.project(point=(10.0, 0.0, 0.0))
        endpoint = route.project(point=(10.0, 10.0, 0.0))

        self.assertAlmostEqual(10.0, vertex.progress_m)
        self.assertEqual(1, vertex.segment_index)
        self.assertAlmostEqual(route.total_length, endpoint.progress_m)
        self.assertEqual(1, endpoint.segment_index)

    def test_projects_onto_extremely_short_finite_segment_without_underflow(self) -> None:
        import math

        from uav_vision_node.route_guidance import PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (1e-200, 0.0, 0.0)])

        projection = route.project(point=(5e-201, 1e-201, 0.0))

        self.assertTrue(math.isfinite(projection.progress_m))
        self.assertTrue(math.isfinite(projection.distance_m))
        self.assertAlmostEqual(5e-201, projection.progress_m)
        self.assertAlmostEqual(1e-201, projection.distance_m)


class AxisAlignedBoxTest(unittest.TestCase):
    def test_point_inside_box_includes_boundary(self) -> None:
        from uav_vision_node.route_guidance import AxisAlignedBox, point_inside_box

        box = AxisAlignedBox("bridge", 1.0, 2.0, 3.0, 4.0, 5.0, 6.0)

        self.assertTrue(point_inside_box((1.0, 2.0, 3.0), box))
        self.assertTrue(point_inside_box((4.0, 5.0, 6.0), box))
        self.assertFalse(point_inside_box((4.1, 5.0, 6.0), box))

    def test_segment_box_intersection_handles_crossing_boundary_and_zero_length(self) -> None:
        from uav_vision_node.route_guidance import AxisAlignedBox, segment_intersects_box

        box = AxisAlignedBox("bridge", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0)

        self.assertTrue(segment_intersects_box((0.0, 1.5, 1.5), (3.0, 1.5, 1.5), box))
        self.assertTrue(segment_intersects_box((0.0, 1.0, 1.0), (1.0, 1.0, 1.0), box))
        self.assertTrue(segment_intersects_box((1.5, 1.5, 1.5), (1.5, 1.5, 1.5), box))
        self.assertFalse(segment_intersects_box((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), box))

    def test_rejects_invalid_box_bounds_and_non_finite_coordinates(self) -> None:
        from uav_vision_node.route_guidance import AxisAlignedBox

        invalid_boxes = (
            ("reversed", 2.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            ("nan", 0.0, float("nan"), 0.0, 1.0, 1.0, 1.0),
            ("inf", 0.0, 0.0, 0.0, float("inf"), 1.0, 1.0),
        )
        for values in invalid_boxes:
            with self.subTest(values=values), self.assertRaises(ValueError):
                AxisAlignedBox(*values)

    def test_axis_aligned_box_is_frozen(self) -> None:
        from uav_vision_node.route_guidance import AxisAlignedBox

        box = AxisAlignedBox("bridge", 0.0, 0.0, 0.0, 1.0, 1.0, 1.0)

        with self.assertRaises(FrozenInstanceError):
            box.min_x = -1.0

    def test_box_geometry_rejects_invalid_points(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            point_inside_box,
            segment_intersects_box,
        )

        box = AxisAlignedBox("bridge", 0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
        with self.assertRaises(ValueError):
            point_inside_box((0.0, 0.0), box)
        with self.assertRaises(ValueError):
            segment_intersects_box((0.0, 0.0, 0.0), (float("nan"), 0.0, 0.0), box)


class CarrotControllerTest(unittest.TestCase):
    def test_heading_and_wrapped_angle(self) -> None:
        import math

        from uav_vision_node.route_guidance import heading, wrapped_angle

        self.assertAlmostEqual(math.pi / 2.0, heading((0.0, 0.0, 0.0), (0.0, 2.0, 0.0)))
        self.assertAlmostEqual(-math.pi / 2.0, wrapped_angle(3.0 * math.pi / 2.0))
        self.assertAlmostEqual(math.pi, wrapped_angle(-math.pi))

    def test_guidance_target_is_frozen(self) -> None:
        from uav_vision_node.route_guidance import GuidanceTarget

        target = GuidanceTarget(
            position=(1.0, 2.0, 3.0),
            yaw_rad=0.5,
            route_progress_m=1.0,
            carrot_progress_m=2.0,
            lookahead_m=1.0,
            cross_track_error_m=0.2,
        )

        self.assertFalse(target.safety_limited)
        with self.assertRaises(FrozenInstanceError):
            target.lookahead_m = 3.0

    def test_route_progress_does_not_move_backward(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(PolylineRoute([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)]))

        forward = controller.update(position=(8.0, 0.0, 0.0), speed_m_s=2.0)
        backward_measurement = controller.update(position=(6.0, 0.0, 0.0), speed_m_s=2.0)

        self.assertAlmostEqual(8.0, forward.route_progress_m)
        self.assertGreaterEqual(backward_measurement.route_progress_m, forward.route_progress_m)
        self.assertGreater(
            backward_measurement.carrot_progress_m,
            backward_measurement.route_progress_m,
        )

    def test_stationary_far_position_does_not_advance_by_projection_window(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (200.0, 0.0, 0.0)]),
            projection_forward_m=10.0,
        )

        targets = [
            controller.update(position=(100.0, 0.0, 0.0), speed_m_s=0.0)
            for _ in range(3)
        ]

        self.assertEqual([100.0, 100.0, 100.0], [target.route_progress_m for target in targets])

    def test_initial_near_self_intersection_stays_in_forward_window(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute(
                [
                    (0.0, 0.0, 0.0),
                    (10.0, 0.0, 0.0),
                    (10.0, 10.0, 0.0),
                    (0.0, 10.0, 0.0),
                    (0.0, 0.1, 0.0),
                ]
            ),
            projection_forward_m=2.0,
        )

        target = controller.update(position=(0.0, 0.09, 0.0), speed_m_s=0.0)

        self.assertLessEqual(target.route_progress_m, 2.0)

    def test_full_forward_projection_advances_normally_but_ignores_small_backtrack(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (200.0, 0.0, 0.0)]),
            projection_backtrack_m=5.0,
            projection_forward_m=10.0,
        )

        first = controller.update(position=(20.0, 0.0, 0.0), speed_m_s=1.0)
        forward = controller.update(position=(35.0, 0.0, 0.0), speed_m_s=1.0)
        slight_backtrack = controller.update(position=(33.0, 0.0, 0.0), speed_m_s=1.0)

        self.assertAlmostEqual(20.0, first.route_progress_m)
        self.assertAlmostEqual(35.0, forward.route_progress_m)
        self.assertAlmostEqual(35.0, slight_backtrack.route_progress_m)

    def test_turn_ahead_reduces_lookahead_at_same_speed(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        straight = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (30.0, 0.0, 0.0)]),
            curvature_sample_m=3.0,
        )
        corner = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (3.0, 20.0, 0.0)]),
            curvature_sample_m=3.0,
        )

        straight_target = straight.update(position=(0.0, 0.0, 0.0), speed_m_s=6.0)
        corner_target = corner.update(position=(0.0, 0.0, 0.0), speed_m_s=6.0)

        self.assertLess(corner_target.lookahead_m, straight_target.lookahead_m)

    def test_lookahead_uses_linear_curvature_penalty_formula(self) -> None:
        import math

        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        base = 5.0
        speed_gain = 0.5
        speed = 2.0
        curvature_gain = 1.0
        minimum = 1.0
        maximum = 10.0
        turn_angle = math.pi / 2.0
        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (3.0, 6.0, 0.0)]),
            base_lookahead_m=base,
            minimum_lookahead_m=minimum,
            maximum_lookahead_m=maximum,
            speed_gain=speed_gain,
            curvature_gain=curvature_gain,
            curvature_sample_m=3.0,
        )

        target = controller.update(position=(0.0, 0.0, 0.0), speed_m_s=speed)
        expected = max(
            minimum,
            min(base + speed_gain * speed - curvature_gain * turn_angle, maximum),
        )

        self.assertAlmostEqual(expected, target.lookahead_m)

    def test_carrot_crosses_nearby_corner(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)]),
            base_lookahead_m=4.0,
        )

        target = controller.update(position=(8.5, 0.0, 0.0), speed_m_s=2.0)

        self.assertAlmostEqual(10.0, target.position[0])
        self.assertGreater(target.position[1], 0.0)

    def test_speed_scales_lookahead_within_configured_limits(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)])
        low_speed = CarrotController(
            route,
            base_lookahead_m=2.0,
            minimum_lookahead_m=1.0,
            maximum_lookahead_m=6.0,
            speed_gain=1.0,
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=-2.0)
        high_speed = CarrotController(
            route,
            base_lookahead_m=2.0,
            minimum_lookahead_m=1.0,
            maximum_lookahead_m=6.0,
            speed_gain=1.0,
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=100.0)

        self.assertGreater(high_speed.lookahead_m, low_speed.lookahead_m)
        self.assertGreaterEqual(low_speed.lookahead_m, 1.0)
        self.assertLessEqual(high_speed.lookahead_m, 6.0)

    def test_route_end_uses_last_segment_heading(self) -> None:
        import math

        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)])
        )

        target = controller.update(position=(10.0, 10.0, 0.0), speed_m_s=2.0)

        self.assertAlmostEqual(20.0, target.carrot_progress_m)
        self.assertAlmostEqual(math.pi / 2.0, target.yaw_rad)

    def test_route_end_yaw_uses_extremely_short_last_segment(self) -> None:
        import math

        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 1e-8, 0.0)])
        target = CarrotController(route).update(position=route.points[-1], speed_m_s=0.0)

        self.assertAlmostEqual(route.total_length, target.carrot_progress_m)
        self.assertAlmostEqual(math.pi / 2.0, target.yaw_rad)

    def test_turn_near_route_end_still_reduces_lookahead(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller_options = {
            "base_lookahead_m": 5.0,
            "minimum_lookahead_m": 1.0,
            "maximum_lookahead_m": 10.0,
            "speed_gain": 0.0,
            "curvature_gain": 1.0,
            "curvature_sample_m": 3.0,
        }
        corner = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 2.0, 0.0)]),
            **controller_options,
        ).update(position=(8.0, 0.0, 0.0), speed_m_s=0.0)
        straight = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (12.0, 0.0, 0.0)]),
            **controller_options,
        ).update(position=(8.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertLess(corner.lookahead_m, straight.lookahead_m)

    def test_rejects_invalid_controller_configuration_and_speed(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)])
        invalid_configs = (
            {"minimum_lookahead_m": 0.0},
            {"maximum_lookahead_m": -1.0},
            {"minimum_lookahead_m": 3.0, "maximum_lookahead_m": 2.0},
            {"base_lookahead_m": float("nan")},
            {"speed_gain": -1.0},
            {"curvature_gain": float("inf")},
            {"curvature_sample_m": -1.0},
            {"projection_backtrack_m": -1.0},
            {"projection_forward_m": -1.0},
        )
        for config in invalid_configs:
            with self.subTest(config=config), self.assertRaises(ValueError):
                CarrotController(route, **config)

        controller = CarrotController(route)
        for speed in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                controller.update(position=(0.0, 0.0, 0.0), speed_m_s=speed)

    def test_projection_window_allows_backtrack_without_decreasing_progress(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)]),
            projection_backtrack_m=5.0,
            projection_forward_m=2.0,
        )
        first = controller.update(position=(1.0, 1.0, 0.0), speed_m_s=1.0)
        second = controller.update(position=(0.0, 0.5, 0.0), speed_m_s=1.0)

        self.assertAlmostEqual(first.route_progress_m, second.route_progress_m)
        self.assertAlmostEqual(0.5, second.cross_track_error_m)

    def test_straight_route_carrot_stops_before_obstacle(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("pier", 8.0, -1.0, -1.0, 12.0, 1.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)]),
            base_lookahead_m=10.0,
            obstacles=[obstacle],
        ).update(position=(2.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertLess(target.position[0], 8.0)

    def test_external_corridor_is_not_safety_limited(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("pier", 8.0, -1.0, -1.0, 12.0, 1.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 4.0, 0.0), (20.0, 4.0, 0.0)]),
            base_lookahead_m=6.0,
            obstacles=(obstacle,),
        ).update(position=(2.0, 4.0, 0.0), speed_m_s=0.0)

        self.assertFalse(target.safety_limited)
        self.assertAlmostEqual((8.0, 4.0, 0.0), target.position)

    def test_safety_check_follows_polyline_not_direct_chord(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("center", 4.0, 4.0, -1.0, 6.0, 6.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (0.0, 10.0, 0.0), (10.0, 10.0, 0.0)]),
            base_lookahead_m=20.0,
            maximum_lookahead_m=20.0,
            obstacles=[obstacle],
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertFalse(target.safety_limited)
        self.assertEqual((10.0, 10.0, 0.0), target.position)

    def test_large_safety_step_splits_check_at_route_vertices(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("center", 4.0, 4.0, -1.0, 6.0, 6.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (0.0, 10.0, 0.0), (10.0, 10.0, 0.0)]),
            base_lookahead_m=20.0,
            maximum_lookahead_m=20.0,
            obstacles=[obstacle],
            safe_sample_step_m=30.0,
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertFalse(target.safety_limited)
        self.assertEqual((10.0, 10.0, 0.0), target.position)

    def test_large_safety_step_keeps_last_safe_vertex_before_later_collision(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("second-leg", 9.5, 2.0, -1.0, 10.5, 3.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)]),
            base_lookahead_m=20.0,
            maximum_lookahead_m=20.0,
            obstacles=[obstacle],
            safe_sample_step_m=30.0,
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertAlmostEqual(10.0, target.carrot_progress_m)
        self.assertEqual((10.0, 0.0, 0.0), target.position)

    def test_safety_check_detects_obstacle_on_bent_route(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("corner", 4.5, 4.5, -1.0, 5.5, 5.5, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (5.0, 5.0, 0.0), (10.0, 0.0, 0.0)]),
            base_lookahead_m=20.0,
            maximum_lookahead_m=20.0,
            obstacles=[obstacle],
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertLess(target.carrot_progress_m, 5.0 * 2.0**0.5)

    def test_multiple_obstacles_stop_at_earliest_collision(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacles = (
            AxisAlignedBox("late", 8.0, -1.0, -1.0, 9.0, 1.0, 1.0),
            AxisAlignedBox("early", 5.0, -1.0, -1.0, 6.0, 1.0, 1.0),
        )
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)]),
            base_lookahead_m=15.0,
            maximum_lookahead_m=15.0,
            obstacles=obstacles,
        ).update(position=(2.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertLess(target.position[0], 5.0)

    def test_carrot_on_obstacle_boundary_rolls_back(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("boundary", 8.0, -1.0, -1.0, 9.0, 1.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]),
            base_lookahead_m=6.0,
            obstacles=[obstacle],
        ).update(position=(2.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertLess(target.position[0], 8.0)

    def test_safety_rollback_yaw_uses_safe_segment_heading(self) -> None:
        import math

        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("after-corner", 9.5, 0.0, -1.0, 10.5, 1.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)]),
            base_lookahead_m=15.0,
            maximum_lookahead_m=15.0,
            obstacles=[obstacle],
            safe_sample_step_m=0.25,
        ).update(position=(0.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertLessEqual(target.carrot_progress_m, 10.0)
        self.assertAlmostEqual(0.0, target.yaw_rad)
        self.assertNotAlmostEqual(math.pi / 2.0, target.yaw_rad)

    def test_start_inside_obstacle_keeps_route_progress_point(self) -> None:
        from uav_vision_node.route_guidance import (
            AxisAlignedBox,
            CarrotController,
            PolylineRoute,
        )

        obstacle = AxisAlignedBox("start", 1.0, -1.0, -1.0, 3.0, 1.0, 1.0)
        target = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]),
            base_lookahead_m=5.0,
            obstacles=[obstacle],
        ).update(position=(2.0, 0.0, 0.0), speed_m_s=0.0)

        self.assertTrue(target.safety_limited)
        self.assertAlmostEqual(target.route_progress_m, target.carrot_progress_m)
        self.assertEqual((2.0, 0.0, 0.0), target.position)

    def test_rejects_invalid_safe_sample_step(self) -> None:
        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        route = PolylineRoute([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)])
        for step in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(step=step), self.assertRaises(ValueError):
                CarrotController(route, safe_sample_step_m=step)

    def test_safe_sample_progress_advances_when_step_is_below_float_ulp(self) -> None:
        import math

        from uav_vision_node.route_guidance import CarrotController, PolylineRoute

        controller = CarrotController(
            PolylineRoute([(0.0, 0.0, 0.0), (1e16, 0.0, 0.0), (1e16 + 2.0, 0.0, 0.0)]),
            safe_sample_step_m=0.25,
        )
        current = 1e16
        requested = 1e16 + 2.0

        next_progress = controller._next_safe_sample_progress(current, requested)

        self.assertTrue(math.isfinite(next_progress))
        self.assertGreater(next_progress, current)
        self.assertLessEqual(next_progress, requested)


if __name__ == "__main__":
    unittest.main()
