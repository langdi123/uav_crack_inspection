from __future__ import annotations

import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path


class PlatformReleasePackagesTest(unittest.TestCase):
    def test_platform_scopes_are_explicit(self) -> None:
        from scripts.create_platform_release_packages import package_specs

        specs = {spec.slug: spec for spec in package_specs()}
        self.assertEqual(
            set(specs),
            {
                "ubuntu22.04-ros2-humble",
                "windows11-wsl2",
                "python-core-windows",
                "python-core-linux-macos",
            },
        )
        self.assertTrue(
            specs["ubuntu22.04-ros2-humble"].selector(
                "ros2_ws/src/uav_vision_node/package.xml"
            )
        )
        self.assertFalse(
            specs["python-core-windows"].selector(
                "ros2_ws/src/uav_vision_node/package.xml"
            )
        )
        self.assertFalse(
            specs["python-core-windows"].selector(
                "scripts/setup_crackmamba.sh"
            )
        )

    def test_creates_archives_with_guides_and_manifests(self) -> None:
        from scripts.create_platform_release_packages import CORE_TESTS, create_packages

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory)
            created = create_packages("0.0.0-test", output_dir)
            self.assertEqual(len(created), 5)

            windows_archive = next(
                path
                for path in created
                if "python-core-windows" in path.name
            )
            with zipfile.ZipFile(windows_archive) as archive:
                names = archive.namelist()
                manifest_name = next(
                    name
                    for name in names
                    if name.endswith("PACKAGE_MANIFEST.json")
                )
                manifest = json.loads(archive.read(manifest_name))
                self.assertEqual(manifest["package"], "python-core-windows")
                self.assertTrue(
                    any(name.endswith("START_HERE.md") for name in names)
                )
                self.assertTrue(any(name.endswith("LICENSE") for name in names))
                self.assertFalse(any("/ros2_ws/" in name for name in names))
                self.assertEqual(
                    {name.split("/", 1)[1] for name in names if "/tests/" in name},
                    CORE_TESTS,
                )
                root = manifest_name.rsplit("/", 1)[0]
                guide = archive.read(f"{root}/START_HERE.md").decode("utf-8")
                self.assertIn(r".\.venv\Scripts\python.exe src/main.py", guide)
                self.assertIn(
                    r".\.venv\Scripts\python.exe scripts/run_crack_measurement_demo.py",
                    guide,
                )
                self.assertIn(f"{root}/examples/crack_measurement/mask.png", names)
                self.assertIn("path_planning_visualization.html", guide)

            linux_core = next(path for path in created if "python-core-linux-macos" in path.name)
            with tarfile.open(linux_core, "r:gz") as archive:
                names = archive.getnames()
                root = names[0].split("/")[0]
                guide = archive.extractfile(f"{root}/START_HERE.md").read().decode("utf-8")
                self.assertIn(".venv/bin/python scripts/run_crack_measurement_demo.py", guide)
                self.assertIn(f"{root}/examples/crack_measurement/expected.json", names)
                self.assertEqual(
                    {name.split("/", 1)[1] for name in names if "/tests/" in name},
                    CORE_TESTS,
                )

            ubuntu_archive = next(
                path
                for path in created
                if "ubuntu22.04-ros2-humble" in path.name
            )
            with tarfile.open(ubuntu_archive, "r:gz") as archive:
                names = archive.getnames()
                root = names[0].split("/")[0]
                guide = archive.extractfile(f"{root}/START_HERE.md").read().decode("utf-8")
                self.assertIn(f"{root}/tests/test_gazebo_bridge_scene.py", names)
                self.assertNotIn(f"{root}/tests/test_platform_release_packages.py", names)
                self.assertRegex(guide, r"checkout --detach [0-9a-f]{40}\b")
                self.assertTrue(
                    any(
                        name.endswith(
                            "ros2_ws/src/uav_vision_node/package.xml"
                        )
                        for name in names
                    )
                )

            checksums = created[-1].read_text(encoding="utf-8")
            self.assertEqual(len(checksums.strip().splitlines()), 4)


if __name__ == "__main__":
    unittest.main()
