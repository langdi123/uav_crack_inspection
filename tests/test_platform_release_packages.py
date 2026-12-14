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
        from scripts.create_platform_release_packages import create_packages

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

            ubuntu_archive = next(
                path
                for path in created
                if "ubuntu22.04-ros2-humble" in path.name
            )
            with tarfile.open(ubuntu_archive, "r:gz") as archive:
                names = archive.getnames()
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
