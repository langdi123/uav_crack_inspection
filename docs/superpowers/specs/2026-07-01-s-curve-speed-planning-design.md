# S-Curve Speed Planning Design

## Goal

Add explicit time parameterization to the existing continuous Carrot guidance so PX4 SITL and the Gazebo fallback accelerate, decelerate, and approach inspection stops without abrupt speed changes.

The accepted default limits are:

- Transit maximum speed: `4.0 m/s`
- Inspection approach maximum speed: `1.5 m/s`
- Maximum acceleration: `1.5 m/s²`
- Maximum deceleration: `2.0 m/s²`
- Maximum jerk: `2.0 m/s³`

## Scope

This change controls scalar speed along the existing three-dimensional polyline. It does not replace the structure-aware A* route, dynamic Carrot, AABB safety fallback, PX4 position controller, landing state machine, or cyan guidance-line visualizer.

The planner remains responsible for flight commands. The cyan line remains display-only.

## Architecture

### Pure speed-planning module

Create a ROS-independent `speed_profile.py` module containing immutable configuration and output records plus a stateful jerk-limited controller.

For every update, the controller receives:

- Time step
- Current or previously commanded speed
- Remaining distance to the next mandatory stop
- Route-role speed limit
- Curvature-derived speed limit
- Whether safety guidance requires a hold

It returns:

- Commanded scalar speed
- Commanded scalar acceleration
- Effective speed limit
- Estimated braking distance
- The active limiting reason

The controller first chooses the lowest applicable speed limit. A stopping-distance bound lowers the requested speed before inspection or phase boundaries. The requested acceleration is clamped to the configured acceleration/deceleration bounds. The change in acceleration is then clamped to `maximum_jerk * dt`. Finally, speed is integrated without allowing negative speed or exceeding the active limit.

### Route integration

`PolylineRoute` exposes the route tangent at a requested progress and the next significant turn ahead. `CarrotController` continues to compute spatial progress, lookahead, yaw, and AABB-limited Carrot position.

The speed planner uses:

- Remaining distance to the end of the current continuous-guidance run as the mandatory stopping distance
- The maximum turn ahead to derive a lower curve speed
- The current mission role to select transit or inspection limits
- A zero target whenever AABB safety returns a complete hold

An inspection waypoint is not bypassed. The preceding continuous segment must decelerate toward zero before the mission state machine advances into the inspection hold.

### PX4 setpoint output

`planner.py` continues to publish Carrot position and yaw. It additionally publishes finite NED velocity and acceleration feed-forward vectors aligned with the local route tangent.

Position control remains enabled in `OffboardControlMode`. Velocity and acceleration values are feed-forward terms attached to the position trajectory setpoint, not separate competing control modes.

When dynamic guidance is unavailable, odometry is stale, the controller is safety-blocked, or a phase requires a stationary hold, velocity and acceleration commands are zero.

### Gazebo fallback

The fallback driver stops using the fixed `speed_mps * timer_period_s` step. It consumes the planner's velocity and acceleration feed-forward fields, advances toward the position setpoint using the commanded scalar speed, and reports the actual finite NED velocity in `VehicleOdometry`.

If velocity feed-forward is missing or invalid, it falls back to a stationary command rather than silently returning to the old fixed-speed behavior.

## Speed-limit policy

The active target speed is the minimum of:

1. Role limit: `4.0 m/s` for transit and `1.5 m/s` near inspection
2. Curvature limit: progressively reduced as the turn angle ahead increases
3. Stop limit: derived from remaining stopping distance
4. Safety limit: `0.0 m/s` when the Carrot cannot safely advance

The controller reports one deterministic limiting reason: `role`, `curve`, `stop`, or `safety_hold`. Equal limits use that priority order so logs and tests are stable.

Landing remains controlled by `NAV_LAND`; the S-curve controller does not replace PX4 landing logic.

## Telemetry

Extend `/uav/guidance/status` with:

- `command_speed_m_s`
- `command_acceleration_m_s2`
- `speed_limit_m_s`
- `braking_distance_m`
- `speed_limit_reason`

Existing fields and topic names remain compatible.

## Configuration

Both `bridge_px4_sitl.launch.py` and `bridge_realtime_flight.launch.py` expose identical defaults for:

- `speed_profile_enabled`
- `speed_profile_transit_max_speed_m_s`
- `speed_profile_inspection_max_speed_m_s`
- `speed_profile_max_acceleration_m_s2`
- `speed_profile_max_deceleration_m_s2`
- `speed_profile_max_jerk_m_s3`
- `speed_profile_curve_min_speed_m_s`
- `speed_profile_curve_full_slowdown_rad`

Disabling the feature preserves the accepted v0.6.0 position-only behavior.

## Error handling

- Reject non-finite and non-positive physical limits during construction.
- Reject non-finite or non-positive update intervals.
- Clamp negative measured speed and distance to zero.
- Publish a zero-motion command when odometry is stale.
- Reset profile state when switching between discontinuous guidance runs so acceleration from one phase cannot leak into another.
- Preserve AABB hold as the highest-priority zero-speed condition.

## Testing

Pure unit tests must demonstrate:

- Acceleration never exceeds `1.5 m/s²`
- Deceleration never exceeds `2.0 m/s²`
- Acceleration changes never exceed `2.0 m/s³ * dt`
- Speed never exceeds the role or curvature limit
- Speed decreases early enough to stop at a segment boundary
- Safety hold converges toward zero without violating jerk
- Controller reset clears speed and acceleration state
- Route tangent produces correctly aligned NED velocity and acceleration vectors

Integration/source tests must demonstrate:

- Planner publishes position, velocity, and acceleration fields
- Stale odometry produces no dynamic motion feed-forward
- Both launch files share the accepted limits
- Fallback reports nonzero odometry velocity while moving
- Existing Carrot, AABB, capture, landing, and visualizer behavior remains covered

The full Python test suite and ROS2 `uav_vision_node` build must pass before completion is claimed. Full GUI flight remains a manual acceptance step because it is resource-intensive.

## Documentation and delivery constraints

- Record the user's completed v0.6.0 manual acceptance in the current-status section of `AGENTS.md`.
- Describe S-curve support as code-complete only after tests and build pass.
- Do not claim a fresh PX4 GUI flight for the S-curve version until it is manually run.
- Do not commit, push, or create a ZIP.
