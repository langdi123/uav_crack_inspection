# UAV Bridge Crack Inspection

English · [简体中文](README.zh-CN.md) · [Project website](https://langdi123.github.io/uav_crack_inspection/) · [Downloads](https://github.com/langdi123/uav_crack_inspection/releases/latest)

**Where should a drone fly to inspect a bridge, and where on the bridge is each crack it sees?** We are building an open-source research prototype that connects those two questions in one reproducible simulation workflow.

The goal is to give researchers and students a shared testbed for comparing inspection routes, testing crack segmentation, and tracing image-level detections back to the structure. The [bundled CPU example](examples/crack_measurement/README.md) lets anyone try the measurement stage without a drone, a GPU, or model weights.

![Gazebo simulation of a UAV inspecting the bridge deck; the cyan line shows the current guidance target](docs/assets/demo/bridge_flight_overview.jpg)

[Download the 60-second Gazebo demo](https://github.com/langdi123/uav_crack_inspection/releases/download/v0.6.1/uav-crack-inspection-v0.6.1-gazebo-flight-demo.mp4)

## How it works

- **Structure-aware route planning.** A multi-constraint variant of 2D A* balances clearance and camera standoff. A separate stage lifts the route into 3D and checks segments against bridge bounding boxes.
- **Simulated inspection.** ROS 2, PX4 SITL, and Gazebo execute the mission and capture images at the inspection points.
- **Fine crack segmentation.** The CrackMamba pipeline combines topology and boundary losses with validation-selected geometric post-processing.
- **Measurement and localization.** Crack masks yield pixel-level length, width, and area. The pipeline uses the camera model and pose to project detections into the simulated bridge scene and generates a defect report.

![Simulated crack input, highlighted detection, and binary mask](docs/assets/demo/crack_detection_effect.png)

## Selected results

| Experiment | Result |
| --- | --- |
| Original vs. modified A*, same four inspection targets | 97 → 16 waypoints; 130.765 → 128.606 m of planned route |
| Final CrackMamba with geometric post-processing | Macro Dice 0.5502; Boundary F1 0.6311 on 60 weakly labeled test images |

These are controlled research results, not field validation or proof of compliance with engineering inspection standards. Uncalibrated dimensions are reported in pixels.

## Try it without a GPU

Python 3.10 is recommended. These commands are for Ubuntu/WSL; for other systems, see the [platform guide](docs/platform_support.md).

```bash
git clone https://github.com/langdi123/uav_crack_inspection.git
cd uav_crack_inspection
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/run_crack_measurement_demo.py
```

The demo measures one bundled Gazebo image and its existing binary mask. It writes CSV, JSON, and an overlay in `output/crack_measurement_demo/` without re-running the model. See the [sample and reference values](examples/crack_measurement/README.md).

For a route animation and a conventional crack detection baseline, run `python src/main.py` and open `output/path_planning_visualization.html`.

## Further reading

- [Full PX4 SITL simulation](ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md)
- [CrackMamba setup](docs/model_crackmamba.md) and [offline inference command](README.zh-CN.md#运行离线闭环) (Chinese)
- [Contribution guide](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Security policy](SECURITY.md)

Project code is licensed under [Apache 2.0](LICENSE). Third-party materials retain their own terms.
