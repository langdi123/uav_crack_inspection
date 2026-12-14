from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ScriptsPackageResolutionTest(unittest.TestCase):
    def test_project_scripts_package_wins_over_external_same_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            external_root = Path(temporary_directory)
            external_package = external_root / "scripts"
            external_package.mkdir()
            neutral_working_directory = external_root / "working"
            neutral_working_directory.mkdir()
            (external_package / "__init__.py").write_text(
                'ORIGIN = "external"\n',
                encoding="utf-8",
            )
            environment = os.environ.copy()
            environment["PYTHONPATH"] = os.pathsep.join(
                (str(PROJECT_ROOT), str(external_root))
            )

            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "from pathlib import Path; "
                        "import scripts; "
                        "print(Path(scripts.__file__).resolve())"
                    ),
                ],
                cwd=neutral_working_directory,
                env=environment,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(
                Path(result.stdout.strip()),
                (PROJECT_ROOT / "scripts" / "__init__.py").resolve(),
            )


if __name__ == "__main__":
    unittest.main()
