# PX4 3D Collision-Aware Bridge Mission Design

## Goal

Build a reproducible PX4 SITL bridge inspection mission in which the virtual UAV:

1. starts on the ground;
2. climbs vertically through the green start marker;
3. follows a collision-free path outside the physical bridge volume;
4. visits bridge inspection points with safe stand-off distance;
5. reaches the red goal marker;
6. descends vertically to the ground and disarms.

The 2D planner, 3D waypoint export, Gazebo world, and PX4 executor must use the same route semantics.

## Current Failure

The 2D A* planner produces obstacle-avoiding intermediate nodes, but the 3D exporter currently emits only takeoff, inspection targets, and landing. PX4 therefore flies straight between sparse target points and can cross the bridge deck, box girder, piers, railings, and stiffeners.

The current takeoff and landing waypoints are both placed at 2.5 m. They represent airborne points rather than a complete ground-to-air and air-to-ground sequence.

## Recommended Architecture

### 1. Shared 3D Obstacle Model

Create a data model for axis-aligned occupied boxes in Gazebo ENU coordinates:

- bridge deck slab;
- box girder;
- left and right railings;
- bridge piers and pier caps;
- bearing regions and other large protruding components.

Each occupied box is inflated by:

```text
UAV collision radius + operational clearance
```

Initial values:

```text
UAV collision radius: 0.55 m
operational clearance: 1.00 m
total inflation: 1.55 m
```

The same obstacle definitions generate Gazebo collision geometry and validate exported mission segments.

### 2. Mission Phases

The exported waypoint sequence uses explicit roles:

```text
ground_start
takeoff
transit
inspection
retreat
goal_approach
landing
ground_end
```

Required sequence:

```text
ground_start at green marker, z = 0.35 m
takeoff above green marker, z = 3.0 m
safe climb, z = 16.0 m
collision-free transit nodes
bridge inspection corridor, z = 10-13 m
retreat outside inflated bridge volume
goal approach above red marker, z = 3.0 m
ground_end at red marker, z = 0.35 m
disarm
```

The horizontal coordinates of `ground_start` and `takeoff` are identical. The horizontal coordinates of `goal_approach` and `ground_end` are also identical.

### 3. Collision-Aware Route

Use the complete 2D A* result as the horizontal route instead of exporting only inspection targets. Simplify it conservatively:

- preserve every inspection target and mission phase boundary;
- retain a transition node whenever line-of-sight smoothing would intersect an obstacle;
- sample long segments at a maximum spacing of 3 m;
- assign altitude by mission phase;
- validate every 3D segment against inflated obstacle boxes.

For bridge inspection, use an exterior inspection corridor rather than the bridge centerline. Inspection points must remain outside the inflated bridge volume while the camera faces the target surface.

If any segment intersects an obstacle, export fails with a descriptive error rather than producing an unsafe mission.

### 4. PX4 Execution

The planner continues publishing Offboard position setpoints. It must:

- use the first mission point as the PX4 local NED origin;
- advance only after position acceptance and hold time;
- retry arming during the startup window;
- switch to landing descent only after reaching the goal approach point;
- publish a disarm command after reaching `ground_end`;
- stop advancing after mission completion.

### 5. Visualization

Gazebo must show:

- green ground start marker and takeoff marker;
- blue transit markers;
- orange inspection markers;
- red goal approach marker and ground landing marker;
- visible route segments outside the bridge geometry.

The PX4 follow camera remains enabled. A later Python 2D interface will consume the same exported mission JSON and live odometry.

## Data Flow

```text
2D structure-aware A*
-> complete path with targets
-> 3D mission phase expansion
-> altitude assignment
-> obstacle inflation and segment validation
-> inspection_waypoints_3d.json
-> ROS2 planner
-> PX4 Offboard setpoints
-> Gazebo flight dynamics
-> odometry, camera captures, analysis outputs
```

## Validation

Automated tests must prove:

- the full A* route contributes transit waypoints;
- takeoff and landing contain vertical pairs;
- all bridge obstacle boxes are represented;
- obstacle inflation uses at least 1.55 m;
- no exported 3D segment intersects an inflated obstacle;
- inspection points remain outside bridge volume;
- mission roles are ordered correctly;
- PX4 disarms only after the ground-end waypoint.

Runtime validation must show:

- `Armed by external command`;
- `Takeoff detected`;
- progression through start, transit, inspection, goal approach, and landing;
- visible UAV motion without entering bridge geometry;
- final position near the red ground marker;
- mission completion and disarm.

## Scope

This phase uses static bridge geometry and offline collision-aware planning. Online depth-camera replanning is excluded because it adds risk without improving the immediate thesis demonstration.
