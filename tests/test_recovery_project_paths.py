import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SOURCE = ROOT / "recovery" / "recovery_assistant.py"

spec = importlib.util.spec_from_file_location(
    "nca_recovery_assistant_test",
    SOURCE,
)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class RecoveryProjectPathTests(unittest.TestCase):

    def test_custom_project_outputs_are_isolated(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            inputs = project / "inputs"
            inputs.mkdir(parents=True)

            (inputs / "baseline.cfg").write_text(
                "hostname ROUTER-1\ninterface Gi0/1\n",
                encoding="utf-8",
            )
            (inputs / "current.cfg").write_text(
                "hostname ROUTER-1\ninterface Gi0/1\nshutdown\n",
                encoding="utf-8",
            )

            arguments = [
                "recovery_assistant.py",
                "--device", "ROUTER-1",
                "--baseline", "inputs/baseline.cfg",
                "--current", "inputs/current.cfg",
                "--project-dir", str(project),
            ]

            with patch.object(sys, "argv", arguments):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = recovery.main()

            self.assertEqual(result, 0)

            diffs = list(
                (project / "data/operations/recovery").glob("*.diff")
            )
            reports = list(
                (project / "data/reports/recovery").glob("*.md")
            )
            metadata_files = list(
                (project / "data/reports/recovery").glob("*.json")
            )

            self.assertEqual(len(diffs), 1)
            self.assertEqual(len(reports), 1)
            self.assertEqual(len(metadata_files), 1)

            metadata = json.loads(
                metadata_files[0].read_text(encoding="utf-8")
            )

            self.assertEqual(
                metadata["baseline"],
                "inputs/baseline.cfg",
            )
            self.assertFalse(metadata["automatic_deployment"])
            self.assertEqual(metadata["approval_status"], "NOT_APPROVED")

            for path in diffs + reports + metadata_files:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_custom_project_rejects_outside_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = root / "project"
            project.mkdir()

            (root / "outside.cfg").write_text(
                "hostname OUTSIDE\n",
                encoding="utf-8",
            )

            inputs = project / "inputs"
            inputs.mkdir()
            (inputs / "current.cfg").write_text(
                "hostname ROUTER-1\n",
                encoding="utf-8",
            )

            arguments = [
                "recovery_assistant.py",
                "--device", "ROUTER-1",
                "--baseline", "../outside.cfg",
                "--current", "inputs/current.cfg",
                "--project-dir", str(project),
            ]

            with patch.object(sys, "argv", arguments):
                with contextlib.redirect_stderr(io.StringIO()):
                    result = recovery.main()

            self.assertEqual(result, 1)
            self.assertFalse((root / "data").exists())

    def test_cli_passes_active_project_directory(self):
        import nca_platform.cli as cli

        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            inventory = (
                project / "ansible" / "inventory" / "lab.yml"
            )

            fake_paths = SimpleNamespace(
                ansible_inventory=inventory,
            )
            fake_result = SimpleNamespace(returncode=0)

            with (
                patch.object(cli, "paths", return_value=fake_paths),
                patch.object(
                    cli.subprocess,
                    "run",
                    return_value=fake_result,
                ) as run,
            ):
                result = cli.recovery(
                    "ROUTER-1",
                    "inputs/baseline.cfg",
                    "inputs/current.cfg",
                )

            self.assertEqual(result, 0)

            command = run.call_args.args[0]
            index = command.index("--project-dir")

            self.assertEqual(
                command[index + 1],
                str(project.resolve()),
            )


if __name__ == "__main__":
    unittest.main()
