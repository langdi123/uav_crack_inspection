# UAV Bridge Crack Inspection

[中文](README.md) · English · [Project website](https://langdi123.github.io/uav_crack_inspection/) · [Downloads](https://github.com/langdi123/uav_crack_inspection/releases/latest)

An open-source research prototype for autonomous bridge crack inspection in simulation. It connects structure-aware route planning, simulated flight and image capture, crack segmentation, measurement, and 3D defect localization.

![Gazebo simulation of a UAV inspecting the bridge deck; the cyan line shows the current guidance target](docs/assets/demo/bridge_flight_overview.jpg)

[Download the 60-second Gazebo demo](https://github.com/langdi123/uav_crack_inspection/releases/download/v0.6.1/uav-crack-inspection-v0.6.1-gazebo-flight-demo.mp4)

## What the project studies

- **Structure-aware route planning.** A multi-constraint variant of 2D A* balances clearance and camera standoff. A separate stage lifts the route into 3D and checks segments against bridge bounding boxes.
- **Fine crack segmentation.** The CrackMamba pipeline combines topology and boundary losses with validation-selected geometric post-processing.
- **Measurement and localization.** Crack masks and skeletons yield pixel-level length, width, and area. A calibrated workflow can estimate physical dimensions; a separate module projects 2D detections into the simulated 3D bridge scene.
- **System integration.** ROS 2, PX4 SITL, and Gazebo connect the planned routes to image capture and downstream defect reports.

![Simulated crack input, highlighted detection, and binary mask](docs/assets/demo/crack_detection_effect.png)

## Selected results

| Experiment | Result |
| --- | --- |
| Original vs. modified A*, same four inspection targets | 97 → 16 waypoints; 130.765 → 128.606 m of planned route |
| Final CrackMamba with geometric post-processing | Macro Dice 0.5502; Boundary F1 0.6311 on 60 weakly labeled test images |

These are controlled research results, not field validation or proof of compliance with engineering inspection standards. Uncalibrated dimensions are reported in pixels.

## Try the basic Python demo

Python 3.10 is recommended. These commands are for Ubuntu/WSL; for other systems, see the [platform guide](docs/platform_support.md).

```bash
git clone https://github.com/langdi123/uav_crack_inspection.git
cd uav_crack_inspection
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/main.py
```

Open `output/path_planning_visualization.html` for the route animation. The demo also saves `path_planning_baseline.png` and `crack_detection_baseline.png`. This is the image-processing baseline; it does not require PX4, Gazebo, or trained model weights.

To reproduce pixel-level crack measurements on CPU from a bundled Gazebo image and an existing binary mask, run `python scripts/run_crack_measurement_demo.py`. It writes CSV, JSON, and an overlay without re-running the model. See the [sample and reference values](examples/crack_measurement/README.md).

For the complete simulation, see the [PX4 SITL guide](ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md). For offline CrackMamba inference, see the [model guide](docs/model_crackmamba.md) and the [command example](README.md#运行离线闭环). Use `--model-dir` to select your model and `--inference-python` if inference runs in a separate Python environment.

Project code is licensed under [Apache 2.0](LICENSE). Third-party materials retain their own terms.
