import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.backup_jobs import (
    start_backup_run,
    execute_backup_run,
)


class BackupExecutionPathTests(unittest.TestCase):

    def test_background_backup_receives_selected_project_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "lab-b"
            project.mkdir()

            mapping = {
                "devices": [
                    {
                        "intent_id": "EDGE-01",
                        "ansible_inventory_hostname": "router-b",
                        "kind": "managed_network_device",
                    }
                ]
            }

            (project / "device_mapping.local.json").write_text(
                json.dumps(mapping), encoding="utf-8"
            )

            expected_result = {
                "success": True,
                "source": "ANSIBLE_LOCAL_GIT",
                "generated_at": "2026-12-24T12:00:00Z",
                "ansible_return_code": 0,
                "audit_return_code": 0,
                "devices": {"router-b": {"status": "SUCCESS"}},
                "failed_devices": [],
            }

            with patch.dict(os.environ, {
                "NCA_R_PROJECT_CONFIG_DIR": str(project)
            }):
                record, hosts = start_backup_run(
                    ["EDGE-01"], "dummy-test-password"
                )

                with patch(
                    "scripts.backup.run_backup",
                    return_value=expected_result,
                ) as mocked_backup:
                    execute_backup_run(
                        record["run_id"],
                        ["EDGE-01"],
                        hosts,
                        "dummy-test-password",
                    )

                self.assertEqual(hosts, ["router-b"])
                mocked_backup.assert_called_once()

                args = mocked_backup.call_args.kwargs

                self.assertEqual(
                    args["inventory"],
                    project / "ansible/inventory/lab.yml",
                )
                self.assertEqual(
                    args["policy_path"],
                    project / "policy.yml",
                )
                self.assertEqual(args["data_dir"], project / "data")
                self.assertEqual(
                    args["audit_report_dir"],
                    project / "data/reports/audit",
                )
                self.assertEqual(args["limit"], "router-b")

                self.assertEqual(
                    args["playbook"],
                    Path("ansible/playbooks/backup.yml").resolve(),
                )

                self.assertEqual(
                    args["vault_password_file"].parent.parent,
                    project / "data/operations",
                )

                self.assertFalse(
                    args["vault_password_file"].exists(),
                    "Temporary Vault file should be removed after execution.",
                )

                history = json.loads(
                    (
                        project / "data/operations/backup-runs.json"
                    ).read_text(encoding="utf-8")
                )

                self.assertEqual(
                    history["runs"][0]["status"], "COMPLETED"
                )


if __name__ == "__main__":
    unittest.main()
