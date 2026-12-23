"""Tests for the private Backup API job lifecycle (no Cisco devices required)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services import backup_jobs


class BackupJobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.operations = self.root / "operations"
        self.runs_file = self.operations / "backup-runs.json"
        self.mapping_file = self.root / "device_mapping.json"
        self._originals = (
            backup_jobs.OPERATIONS_DIR,
            backup_jobs.RUNS_FILE,
            backup_jobs.MAPPING_FILE,
        )
        backup_jobs.OPERATIONS_DIR = self.operations
        backup_jobs.RUNS_FILE = self.runs_file
        backup_jobs.MAPPING_FILE = self.mapping_file
        self.mapping_file.write_text(
            json.dumps({
                "devices": [
                    {
                        "kind": "managed_network_device",
                        "intent_id": "router-1",
                        "ansible_inventory_hostname": "R1",
                    },
                    {
                        "kind": "managed_network_device",
                        "intent_id": "switch-1",
                        "ansible_inventory_hostname": "SW1",
                    },
                ]
            }),
            encoding="utf-8",
        )
        backup_jobs._LOCK.acquire()
        backup_jobs._LOCK.release()

    def tearDown(self):
        (
            backup_jobs.OPERATIONS_DIR,
            backup_jobs.RUNS_FILE,
            backup_jobs.MAPPING_FILE,
        ) = self._originals
        self.temp.cleanup()

    def test_start_run_resolves_hosts_and_never_persists_vault_password(self):
        password = "vault-secret-for-test"
        job, hosts = backup_jobs.start_backup_run(["router-1"], password)

        self.assertEqual(hosts, ["R1"])
        self.assertEqual(job["status"], "PENDING")
        persisted = self.runs_file.read_text(encoding="utf-8")
        self.assertNotIn(password, persisted)
        self.assertNotIn("vault_password", persisted)
        self.assertEqual(
            json.loads(persisted)["runs"][0]["requested_devices"],
            ["router-1"],
        )

    def test_only_one_active_backup_run_is_allowed(self):
        backup_jobs.start_backup_run(["router-1"], "first-secret")
        with self.assertRaises(backup_jobs.BackupRunInProgress):
            backup_jobs.start_backup_run(["switch-1"], "second-secret")

    def test_rejects_inventory_limit_injection_from_private_mapping(self):
        mapping = json.loads(self.mapping_file.read_text(encoding="utf-8"))
        mapping["devices"][0]["ansible_inventory_hostname"] = "R1,SW1"
        self.mapping_file.write_text(json.dumps(mapping), encoding="utf-8")

        with self.assertRaisesRegex(RuntimeError, "invalid device identifier"):
            backup_jobs.start_backup_run(["router-1"], "vault-secret")

    def test_rejects_malformed_mapping_structure(self):
        self.mapping_file.write_text('{"devices": {}}', encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "invalid structure"):
            backup_jobs.start_backup_run(["router-1"], "vault-secret")

    def test_successful_execution_uses_private_temporary_vault_file_and_cleans_it(self):
        password = "vault-secret-for-success"
        job, hosts = backup_jobs.start_backup_run(["router-1"], password)
        observed = {}

        def fake_backup(**kwargs):
            vault_file = Path(kwargs["vault_password_file"])
            observed["password"] = vault_file.read_text(encoding="utf-8").strip()
            observed["mode"] = vault_file.stat().st_mode & 0o777
            observed["directory_mode"] = vault_file.parent.stat().st_mode & 0o777
            return {
                "success": True,
                "source": "ANSIBLE_LOCAL_GIT",
                "generated_at": "2026-12-23T10:00:00Z",
                "ansible_return_code": 0,
                "audit_return_code": 0,
                "devices": {"R1": {"status": "SUCCESS"}},
                "failed_devices": [],
                "local_git_repository": "/private/config-history",
                "staging_directory": "/private/staging",
            }

        with patch("scripts.backup.run_backup", side_effect=fake_backup):
            backup_jobs.execute_backup_run(
                job["run_id"], job["requested_devices"], hosts, password
            )

        self.assertEqual(observed["password"], password)
        self.assertEqual(observed["mode"], 0o600)
        self.assertEqual(observed["directory_mode"], 0o700)
        saved = backup_jobs.get_backup_run(job["run_id"])
        self.assertEqual(saved["status"], "COMPLETED")
        self.assertNotIn("local_git_repository", saved["result"])
        self.assertNotIn("staging_directory", saved["result"])
        persisted = self.runs_file.read_text(encoding="utf-8")
        self.assertNotIn(password, persisted)
        self.assertEqual(
            [path.name for path in self.operations.iterdir()],
            ["backup-runs.json"],
        )

    def test_execution_failure_redacts_secret_and_removes_temporary_vault_file(self):
        password = "vault-secret-for-failure"
        job, hosts = backup_jobs.start_backup_run(["router-1"], password)

        def fail_backup(**_kwargs):
            raise RuntimeError(f"Ansible failed while reading {password}")

        with patch("scripts.backup.run_backup", side_effect=fail_backup):
            backup_jobs.execute_backup_run(
                job["run_id"], job["requested_devices"], hosts, password
            )

        saved = backup_jobs.get_backup_run(job["run_id"])
        self.assertEqual(saved["status"], "FAILED")
        self.assertIn("[REDACTED]", saved["error"])
        self.assertNotIn(password, saved["error"])
        self.assertNotIn(password, self.runs_file.read_text(encoding="utf-8"))
        self.assertEqual(
            [path.name for path in self.operations.iterdir()],
            ["backup-runs.json"],
        )


if __name__ == "__main__":
    unittest.main()
