import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.backup_jobs import start_backup_run


class BackupProjectPathsTests(unittest.TestCase):

    def create_project(self, root, device_id, inventory_name):
        root.mkdir(parents=True)

        mapping = {
            "devices": [
                {
                    "intent_id": device_id,
                    "ansible_inventory_hostname": inventory_name,
                    "kind": "managed_network_device",
                }
            ]
        }

        (root / "device_mapping.local.json").write_text(
            json.dumps(mapping),
            encoding="utf-8",
        )

    def test_backup_history_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "lab-b"
            self.create_project(root, "EDGE-01", "router-b")

            with patch.dict(os.environ, {
                "NCA_R_PROJECT_CONFIG_DIR": str(root)
            }):
                record, hosts = start_backup_run(
                    ["EDGE-01"],
                    "dummy-test-password",
                )

            self.assertEqual(hosts, ["router-b"])
            self.assertEqual(record["requested_devices"], ["EDGE-01"])

            history = root / "data" / "operations" / "backup-runs.json"
            self.assertTrue(history.is_file())

            stored = json.loads(history.read_text(encoding="utf-8"))
            self.assertEqual(stored["runs"][0]["run_id"], record["run_id"])

    def test_two_projects_have_separate_backup_histories(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            lab_a = base / "lab-a"
            lab_b = base / "lab-b"

            self.create_project(lab_a, "EDGE-A", "router-a")
            self.create_project(lab_b, "EDGE-B", "router-b")

            with patch.dict(os.environ, {
                "NCA_R_PROJECT_CONFIG_DIR": str(lab_a)
            }):
                _, hosts_a = start_backup_run(["EDGE-A"], "dummy-a")

            with patch.dict(os.environ, {
                "NCA_R_PROJECT_CONFIG_DIR": str(lab_b)
            }):
                _, hosts_b = start_backup_run(["EDGE-B"], "dummy-b")

            history_a = lab_a / "data" / "operations" / "backup-runs.json"
            history_b = lab_b / "data" / "operations" / "backup-runs.json"

            self.assertEqual(hosts_a, ["router-a"])
            self.assertEqual(hosts_b, ["router-b"])
            self.assertTrue(history_a.is_file())
            self.assertTrue(history_b.is_file())

            runs_a = json.loads(history_a.read_text())["runs"]
            runs_b = json.loads(history_b.read_text())["runs"]

            self.assertEqual(runs_a[0]["requested_devices"], ["EDGE-A"])
            self.assertEqual(runs_b[0]["requested_devices"], ["EDGE-B"])


if __name__ == "__main__":
    unittest.main()
