"""Unit tests for the Ansible backup manager (no Cisco devices required)."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.backup import run_backup
from validation.sources.local_git import LocalGitSource


class FakeAnsibleRunner:
    def __init__(self, configs: dict[str, str], snmp: dict[str, str] | None = None,
                 playbook_return_code: int = 0):
        self.configs = configs
        self.snmp = snmp or {}
        self.playbook_return_code = playbook_return_code
        self.playbook_extra_vars = None
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        if command[0] == "ansible-inventory":
            payload = {"cisco_ios": {"hosts": ["R1", "SW1"]}}
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

        if command[0] == "ansible-playbook":
            extra_vars = json.loads(command[command.index("--extra-vars") + 1])
            self.playbook_extra_vars = extra_vars
            staging = Path(extra_vars["backup_staging_dir"])
            staging.mkdir(parents=True, exist_ok=True)
            for device, config in self.configs.items():
                (staging / f"{device}.cfg").write_text(config, encoding="utf-8")
            for device, output in self.snmp.items():
                (staging / f"{device}.show-snmp-user.txt").write_text(output, encoding="utf-8")
            return subprocess.CompletedProcess(command, self.playbook_return_code, "", "")

        raise AssertionError(f"Unexpected command: {command}")


class BackupManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inventory = self.root / "lab.yml"
        self.inventory.write_text("test inventory", encoding="utf-8")
        self.playbook = self.root / "backup.yml"
        self.playbook.write_text("test playbook", encoding="utf-8")
        self.policy = self.root / "policy.yml"
        self.policy.write_text(
            "backup:\n  stale_after_minutes: 90\n",
            encoding="utf-8",
        )
        self.data = self.root / "data"

    def tearDown(self):
        self.temp.cleanup()

    def run_manager(self, runner, now=None):
        return run_backup(
            inventory=self.inventory,
            playbook=self.playbook,
            policy_path=self.policy,
            data_dir=self.data,
            run_audit=False,
            runner=runner,
            now=now or datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc),
        )

    def test_successful_backup_creates_private_git_history_and_state(self):
        runner = FakeAnsibleRunner(
            {"R1": "hostname R1\nend\n", "SW1": "hostname SW1\nend\n"},
            {"R1": "User name: monitor\nAuthentication Protocol: SHA\nPrivacy Protocol: AES\n"},
        )
        result = self.run_manager(runner)

        self.assertTrue(result["success"])
        self.assertEqual(result["devices"]["R1"]["status"], "SUCCESS")
        self.assertEqual(result["devices"]["SW1"]["status"], "SUCCESS")
        self.assertEqual(result["devices"]["R1"]["snmp_evidence"], "AVAILABLE")

        repo = self.data / "config-history"
        self.assertTrue((repo / ".git").is_dir())
        self.assertEqual((repo / "devices" / "R1.cfg").read_text(), "hostname R1\nend\n")
        self.assertEqual((self.data / "evidence" / "R1.show-snmp-user.txt").stat().st_mode & 0o777, 0o600)

        source = LocalGitSource(repo)
        self.assertEqual(source.list_devices(), ["R1", "SW1"])
        self.assertEqual(source.read_config("R1"), "hostname R1\nend\n")
        self.assertEqual(source.latest_change("R1")["subject"].split(":")[0], "backup")

        state = json.loads((self.data / "backup-state.json").read_text())
        self.assertEqual(state["devices"]["R1"]["status"], "SUCCESS")
        self.assertTrue(state["devices"]["R1"]["last_change_at"])

    def test_unchanged_backup_updates_success_time_without_new_config_commit(self):
        config = "hostname R1\nend\n"
        initial = self.run_manager(FakeAnsibleRunner({"R1": config, "SW1": "hostname SW1\n"}))
        self.assertTrue(initial["success"])

        repo = self.data / "config-history"
        first_log = subprocess.run(
            ["git", "-C", str(repo), "rev-list", "--count", "HEAD", "--", "devices/R1.cfg"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        first_state = json.loads((self.data / "backup-state.json").read_text())["devices"]["R1"]

        second_time = datetime(2026, 12, 22, 11, 0, tzinfo=timezone.utc)
        second = self.run_manager(FakeAnsibleRunner({"R1": config, "SW1": "hostname SW1\n"}), second_time)
        second_log = subprocess.run(
            ["git", "-C", str(repo), "rev-list", "--count", "HEAD", "--", "devices/R1.cfg"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        second_state = json.loads((self.data / "backup-state.json").read_text())["devices"]["R1"]

        self.assertTrue(second["success"])
        self.assertEqual(first_log, second_log)
        self.assertEqual(second_state["last_success_at"], "2026-12-22T11:00:00Z")
        self.assertEqual(second_state["last_change_at"], first_state["last_change_at"])
        self.assertFalse(second_state["configuration_changed"])

    def test_partial_failure_keeps_successful_device_and_previous_backup(self):
        first = self.run_manager(FakeAnsibleRunner({"R1": "hostname R1\n", "SW1": "hostname SW1\n"}))
        self.assertTrue(first["success"])
        old_sw1 = (self.data / "config-history" / "devices" / "SW1.cfg").read_text()
        old_success = json.loads((self.data / "backup-state.json").read_text())["devices"]["SW1"]["last_success_at"]

        second = self.run_manager(
            FakeAnsibleRunner({"R1": "hostname R1\nversion 2\n"}, playbook_return_code=2),
            datetime(2026, 12, 22, 11, 0, tzinfo=timezone.utc),
        )
        state = json.loads((self.data / "backup-state.json").read_text())

        self.assertFalse(second["success"])
        self.assertEqual(second["devices"]["R1"]["status"], "SUCCESS")
        self.assertEqual(second["devices"]["SW1"]["status"], "FAILED_LAST_ATTEMPT")
        self.assertEqual(state["devices"]["SW1"]["last_success_at"], old_success)
        self.assertEqual((self.data / "config-history" / "devices" / "SW1.cfg").read_text(), old_sw1)

    def test_backup_policy_values_are_passed_to_ansible(self):
        self.policy.write_text(
            "backup:\n"
            "  stale_after_minutes: 100\n"
            "  connect_timeout_seconds: 55\n"
            "  command_timeout_seconds: 75\n"
            "  retries: 4\n"
            "  serial: 2\n",
            encoding="utf-8",
        )
        runner = FakeAnsibleRunner({"R1": "hostname R1\n", "SW1": "hostname SW1\n"})
        result = self.run_manager(runner)
        self.assertTrue(result["success"])
        self.assertEqual(runner.playbook_extra_vars["backup_connect_timeout_seconds"], 55)
        self.assertEqual(runner.playbook_extra_vars["backup_command_timeout_seconds"], 75)
        self.assertEqual(runner.playbook_extra_vars["backup_retries"], 4)
        self.assertEqual(runner.playbook_extra_vars["backup_serial"], 2)

    def test_tilde_vault_password_path_is_expanded(self):
        from unittest.mock import patch

        vault_file = self.root / ".vault-password"
        vault_file.write_text("test-vault-password", encoding="utf-8")
        runner = FakeAnsibleRunner({"R1": "hostname R1\\n", "SW1": "hostname SW1\\n"})

        with patch.dict("os.environ", {"HOME": str(self.root)}):
            result = run_backup(
                inventory=self.inventory,
                playbook=self.playbook,
                policy_path=self.policy,
                data_dir=self.data,
                vault_password_file=Path("~/.vault-password"),
                run_audit=False,
                runner=runner,
                now=datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc),
            )

        self.assertTrue(result["success"])
        expected = str(vault_file.resolve())
        inventory_command = next(cmd for cmd in runner.commands if cmd[0] == "ansible-inventory")
        playbook_command = next(cmd for cmd in runner.commands if cmd[0] == "ansible-playbook")
        self.assertEqual(inventory_command[inventory_command.index("--vault-password-file") + 1], expected)
        self.assertEqual(playbook_command[playbook_command.index("--vault-password-file") + 1], expected)

    def test_invalid_limit_is_rejected_before_playbook(self):
        runner = FakeAnsibleRunner({})
        with self.assertRaisesRegex(Exception, "Unknown device"):
            run_backup(
                inventory=self.inventory,
                playbook=self.playbook,
                policy_path=self.policy,
                data_dir=self.data,
                limit="R9",
                run_audit=False,
                runner=runner,
            )


if __name__ == "__main__":
    unittest.main()
