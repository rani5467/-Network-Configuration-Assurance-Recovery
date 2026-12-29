import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nca_platform.services import configuration


class ConfigurationProjectPathsTests(unittest.TestCase):

    def create_project(self, directory):
        project = Path(directory) / "lab-b"
        project.mkdir()

        mapping = {
            "devices": [
                {
                    "intent_id": "EDGE-01",
                    "kind": "managed_network_device",
                    "ansible_inventory_hostname": "edge-router",
                }
            ]
        }

        (project / "device_mapping.local.json").write_text(
            json.dumps(mapping), encoding="utf-8"
        )

        (project / "policy.yml").write_text(
            "backup:\n  stale_after_minutes: 240\n",
            encoding="utf-8",
        )

        return project

    def test_device_mapping_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = self.create_project(temporary)

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": str(project)},
            ):
                mapping = configuration._load_mapping()
                hostname = configuration._resolve_device("EDGE-01")

            self.assertEqual(mapping["devices"][0]["intent_id"], "EDGE-01")
            self.assertEqual(hostname, "edge-router")

    def test_backup_state_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = self.create_project(temporary)
            state_file = project / "data" / "backup-state.json"
            state_file.parent.mkdir(parents=True)

            state_file.write_text(
                json.dumps({
                    "devices": {
                        "edge-router": {"status": "SUCCESS"}
                    }
                }),
                encoding="utf-8",
            )

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": str(project)},
            ):
                state = configuration._read_state()

            self.assertEqual(
                state["edge-router"]["status"],
                "SUCCESS",
            )

    def test_freshness_policy_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = self.create_project(temporary)

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": str(project)},
            ):
                threshold = configuration._stale_after_minutes()

            self.assertEqual(threshold, 240)

    def test_git_commands_use_selected_project_repository(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = self.create_project(temporary)
            repo = project / "data" / "config-history"
            (repo / ".git").mkdir(parents=True)

            completed = SimpleNamespace(
                returncode=0,
                stdout="ok",
                stderr="",
            )

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": str(project)},
            ), patch.object(
                configuration.subprocess,
                "run",
                return_value=completed,
            ) as mocked_run:
                result = configuration._git("status")

            self.assertEqual(result.stdout, "ok")
            command = mocked_run.call_args.args[0]
            self.assertEqual(command[:3], ["git", "-C", str(repo)])


if __name__ == "__main__":
    unittest.main()
