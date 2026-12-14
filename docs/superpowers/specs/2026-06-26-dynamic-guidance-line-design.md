# Dynamic Guidance Line Design

## Goal

Replace the fixed planned-route preview and orange Carrot sphere with one live cyan guidance line drawn from the UAV's current position to the Carrot position currently tracked by the controller.

## Confirmed behavior

- The fixed cyan route points and route segments are removed.
- The orange `nav_carrot` sphere is removed.
- A cyan emissive line follows both the UAV and the current Carrot.
- The line is display-only and cannot publish setpoints or vehicle commands.
- PX4 SITL and the `set_entity_state` fallback use the same visual behavior.
- If either odometry or Carrot data is missing, invalid, or stale, all line segments are hidden below the world.

## Architecture

Gazebo Classic's `SetEntityState` service can move and rotate an entity but cannot resize its geometry. The line is therefore represented by eight short, collision-free cyan box models named `guidance_line_segment_01` through `guidance_line_segment_08`. The visualizer places and rotates these segments at evenly spaced positions between the latest UAV and Carrot coordinates. Because dynamic guidance is limited to an eight-metre lookahead, the short segments overlap enough to appear as one continuous line.

`carrot_visualizer.py` remains a display-only node but now subscribes to both `/fmu/out/vehicle_odometry` and `/uav/guidance/carrot_ned`. Both values receive the configured NED origin correction before conversion to Gazebo ENU. A timer creates a bounded visual frame and submits entity-state requests sequentially so Gazebo is not flooded with concurrent requests.

## Validation

- Pure helper tests cover endpoint conversion and segment poses.
- Source tests confirm the visualizer subscribes to odometry and never publishes flight-control topics.
- Scene tests confirm there is no orange Carrot or fixed route preview and exactly eight dynamic line models.
- Both launch files provide the correct NED origin.
- The full Python test suite and ROS2 package build must pass.

## Constraints

- Do not commit to Git.
- Do not create a ZIP.
- Full PX4/Gazebo GUI flight remains a manual visual acceptance step.
