"""Small Ansible runner and local-Git backup manager for NCA-R."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = ROOT / "ansible" / "inventory" / "lab.yml"
DEFAULT_PLAYBOOK = ROOT / "ansible" / "playbooks" / "backup.yml"
DEFAULT_POLICY = ROOT / "config" / "policy.yml"
DEFAULT_DATA_DIR = ROOT / "data"
DEVICE_PATTERN = __import__("re").compile(r"^[A-Za-z0-9_.-]{1,64}$")


class BackupError(RuntimeError):
    """A local precondition or backup orchestration step failed."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_policy(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as error:
        raise BackupError(f"Unable to read policy file: {path}") from error
    if not isinstance(data, dict):
        raise BackupError("Policy root must be a YAML mapping.")
    backup = data.get("backup", {})
    if not isinstance(backup, dict):
        raise BackupError("The 'backup' policy section must be a mapping.")
    integer_settings = {
        "interval_minutes": 60,
        "stale_after_minutes": 90,
        "connect_timeout_seconds": 30,
        "command_timeout_seconds": 45,
        "retries": 2,
        "serial": 1,
    }
    for key, default_value in integer_settings.items():
        value = backup.get(key, default_value)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise BackupError(f"backup.{key} must be a positive integer.")
        backup[key] = value
    return data


def _run(command: list[str], *, timeout: int, env: dict | None = None,
         runner: Callable = subprocess.run) -> subprocess.CompletedProcess:
    try:
        return runner(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError as error:
        raise BackupError(f"Required command is not installed: {command[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise BackupError(f"Command timed out: {command[0]}") from error
    except OSError as error:
        raise BackupError(f"Unable to execute {command[0]}") from error


def _inventory_hosts(inventory: Path, *, runner: Callable,
                     vault_password_file: Path | None = None,
                     ask_vault_pass: bool = False) -> list[str]:
    if not inventory.is_file():
        raise BackupError(
            f"Ansible inventory not found: {inventory}. Copy lab.example.yml to lab.yml and edit it."
        )
    command = ["ansible-inventory", "-i", str(inventory), "--list"]
    if vault_password_file:
        command.extend(["--vault-password-file", str(vault_password_file.resolve())])
    elif ask_vault_pass:
        command.append("--ask-vault-pass")
    result = _run(command, timeout=30, runner=runner)
    if result.returncode != 0:
        raise BackupError("Ansible could not parse the inventory. Check the YAML and group_vars.")
    try:
        data = json.loads(result.stdout)
        hosts = data.get("cisco_ios", {}).get("hosts", [])
    except (json.JSONDecodeError, AttributeError) as error:
        raise BackupError("Ansible inventory output was not valid JSON.") from error

    if not isinstance(hosts, list) or not hosts:
        raise BackupError("The Ansible inventory group 'cisco_ios' contains no hosts.")

    normalized = []
    for host in hosts:
        if not isinstance(host, str) or not DEVICE_PATTERN.fullmatch(host):
            raise BackupError("Inventory contains an invalid device identifier.")
        normalized.append(host)
    return sorted(set(normalized))


def _ensure_git_repository(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").exists():
        init = subprocess.run(
            ["git", "-C", str(repo), "init"],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        if init.returncode != 0:
            raise BackupError("Unable to initialize the private local Git history.")
    for key, value in (
        ("user.name", "NCA-R Backup"),
        ("user.email", "nca-r-backup@localhost"),
    ):
        check = subprocess.run(
            ["git", "-C", str(repo), "config", "--get", key],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        if check.returncode != 0:
            configured = subprocess.run(
                ["git", "-C", str(repo), "config", key, value],
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            if configured.returncode != 0:
                raise BackupError("Unable to configure the private local Git repository.")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BackupError("A local Git operation failed.") from error
    if result.returncode != 0:
        raise BackupError("A local Git operation failed.")
    return result


def _commit_configuration(repo: Path, device: str, timestamp: str) -> tuple[bool, str | None]:
    relative = f"devices/{device}.cfg"
    _git(repo, "add", "--", relative)

    diff = subprocess.run(
        ["git", "-C", str(repo), "diff", "--cached", "--quiet", "--", relative],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    if diff.returncode == 0:
        return False, _git(repo, "rev-parse", "HEAD").stdout.strip()
    if diff.returncode != 1:
        raise BackupError("Unable to inspect staged configuration changes.")

    message = f"backup: {device} at {timestamp}"
    _git(repo, "commit", "--only", "-m", message, "--", relative)
    return True, _git(repo, "rev-parse", "HEAD").stdout.strip()


def _read_state(path: Path) -> dict:
    if not path.is_file():
        return {"schema_version": 1, "devices": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BackupError("The local backup-state.json file is invalid.") from error
    if not isinstance(data, dict) or not isinstance(data.get("devices", {}), dict):
        raise BackupError("The local backup-state.json structure is invalid.")
    return data


def _write_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    os.chmod(destination, 0o600)


def _select_hosts(hosts: list[str], limit: str | None) -> list[str]:
    if not limit:
        return hosts
    requested = [item.strip() for item in limit.split(",") if item.strip()]
    if not requested:
        raise BackupError("The --limit option did not contain any device names.")
    unknown = sorted(set(requested) - set(hosts))
    if unknown:
        raise BackupError("Unknown device(s) in --limit: " + ", ".join(unknown))
    return [host for host in hosts if host in set(requested)]


def run_backup(
    *,
    inventory: Path = DEFAULT_INVENTORY,
    playbook: Path = DEFAULT_PLAYBOOK,
    policy_path: Path = DEFAULT_POLICY,
    data_dir: Path = DEFAULT_DATA_DIR,
    limit: str | None = None,
    vault_password_file: Path | None = None,
    ask_vault_pass: bool = False,
    run_audit: bool = True,
    runner: Callable = subprocess.run,
    now: datetime | None = None,
) -> dict:
    """Run Ansible, persist successful per-device snapshots and run the audit."""
    inventory = Path(inventory).resolve()
    playbook = Path(playbook).resolve()
    policy_path = Path(policy_path).resolve()
    data_dir = Path(data_dir).resolve()

    if not playbook.is_file():
        raise BackupError(f"Ansible playbook not found: {playbook}")
    if ask_vault_pass and vault_password_file:
        raise BackupError("Use either --ask-vault-pass or --vault-password-file, not both.")
    if vault_password_file and not Path(vault_password_file).is_file():
        raise BackupError("Vault password file does not exist.")

    policy = _load_policy(policy_path)
    all_hosts = _inventory_hosts(
        inventory,
        runner=runner,
        vault_password_file=Path(vault_password_file) if vault_password_file else None,
        ask_vault_pass=ask_vault_pass,
    )
    hosts = _select_hosts(all_hosts, limit)
    timestamp_dt = now or utc_now()
    timestamp = isoformat(timestamp_dt)

    staging_root = data_dir / "staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    run_id = timestamp_dt.strftime("%Y%m%dT%H%M%S")
    staging_dir = Path(tempfile.mkdtemp(prefix=run_id + "-", dir=staging_root))
    os.chmod(staging_dir, 0o700)

    env = os.environ.copy()
    env["ANSIBLE_CONFIG"] = str(ROOT / "ansible" / "ansible.cfg")

    backup_settings = policy.get("backup", {})
    playbook_vars = {
        "backup_staging_dir": str(staging_dir),
        "backup_connect_timeout_seconds": backup_settings["connect_timeout_seconds"],
        "backup_command_timeout_seconds": backup_settings["command_timeout_seconds"],
        "backup_retries": backup_settings["retries"],
        "backup_serial": backup_settings["serial"],
    }
    command = [
        "ansible-playbook",
        "-i", str(inventory),
        str(playbook),
        "--limit", ",".join(hosts),
        "--extra-vars", json.dumps(playbook_vars),
    ]
    if vault_password_file:
        command.extend(["--vault-password-file", str(Path(vault_password_file).resolve())])
    elif ask_vault_pass:
        command.append("--ask-vault-pass")

    playbook_result = _run(command, timeout=900, env=env, runner=runner)
    ansible_return_code = playbook_result.returncode

    repo = data_dir / "config-history"
    _ensure_git_repository(repo)
    config_dir = repo / "devices"
    evidence_dir = data_dir / "evidence"
    config_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(data_dir, 0o700)
    os.chmod(staging_root, 0o700)
    os.chmod(staging_dir, 0o700)
    os.chmod(repo, 0o700)
    os.chmod(config_dir, 0o700)
    os.chmod(evidence_dir, 0o700)

    state_path = data_dir / "backup-state.json"
    state = _read_state(state_path)
    devices_state = state.setdefault("devices", {})
    device_results = {}

    for host in hosts:
        previous = devices_state.get(host, {})
        config_file = staging_dir / f"{host}.cfg"
        evidence_file = staging_dir / f"{host}.show-snmp-user.txt"
        entry = dict(previous)
        entry["last_attempt_at"] = timestamp

        if config_file.is_file() and config_file.stat().st_size > 0:
            target = config_dir / f"{host}.cfg"
            previous_hash = _sha256(target) if target.is_file() else None
            _safe_copy(config_file, target)
            new_hash = _sha256(target)
            try:
                changed, commit = _commit_configuration(repo, host, timestamp)
                entry.update({
                    "status": "SUCCESS",
                    "last_success_at": timestamp,
                    "config_sha256": new_hash,
                    "last_change_at": timestamp if changed or not previous.get("last_change_at") else previous.get("last_change_at"),
                    "last_change_commit": commit if changed or not previous.get("last_change_commit") else previous.get("last_change_commit"),
                    "last_backup_error": None,
                })
                entry["configuration_changed"] = changed
            except BackupError:
                entry.update({
                    "status": "HISTORY_ERROR",
                    "last_success_at": timestamp,
                    "config_sha256": new_hash,
                    "last_backup_error": "Configuration collected but local Git history update failed.",
                })
                entry["configuration_changed"] = previous_hash != new_hash
        else:
            entry["status"] = "FAILED_LAST_ATTEMPT" if previous.get("last_success_at") else "MISSING"
            entry["last_backup_error"] = (
                "Ansible did not produce a non-empty configuration file for this device."
            )
            entry["configuration_changed"] = False

        if evidence_file.is_file() and evidence_file.stat().st_size > 0:
            _safe_copy(evidence_file, evidence_dir / evidence_file.name)
            entry["snmp_evidence"] = "AVAILABLE"
            entry["snmp_evidence_at"] = timestamp
        else:
            stale_evidence = evidence_dir / evidence_file.name
            if stale_evidence.exists():
                stale_evidence.unlink()
            entry["snmp_evidence"] = "MISSING"

        devices_state[host] = entry
        device_results[host] = {
            "status": entry["status"],
            "last_success_at": entry.get("last_success_at"),
            "last_change_at": entry.get("last_change_at"),
            "configuration_changed": entry.get("configuration_changed", False),
            "snmp_evidence": entry.get("snmp_evidence", "MISSING"),
        }

    state.update({
        "schema_version": 1,
        "updated_at": timestamp,
        "source": "ANSIBLE_LOCAL_GIT",
    })
    _write_state(state_path, state)

    audit_return_code = None
    if run_audit and any((staging_dir / f"{host}.cfg").is_file() for host in hosts):
        audit_command = [
            sys.executable,
            str(ROOT / "audit" / "security_audit.py"),
            "--input-dir", str(staging_dir),
            "--snmp-user-output-dir", str(staging_dir),
            "--policy", str(policy_path),
        ]
        audit_result = _run(audit_command, timeout=180, runner=runner)
        audit_return_code = audit_result.returncode

    failed_devices = [
        host for host, value in device_results.items()
        if value["status"] != "SUCCESS"
    ]
    success = bool(device_results) and not failed_devices and ansible_return_code == 0
    if audit_return_code not in (None, 0):
        success = False

    return {
        "success": success,
        "source": "ANSIBLE_LOCAL_GIT",
        "generated_at": timestamp,
        "ansible_return_code": ansible_return_code,
        "audit_return_code": audit_return_code,
        "devices": device_results,
        "failed_devices": failed_devices,
        "local_git_repository": str(repo),
        "state_file": str(state_path),
        "staging_directory": str(staging_dir),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect Cisco configurations with Ansible and store private local Git history."
    )
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--playbook", type=Path, default=DEFAULT_PLAYBOOK)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--limit", help="Comma-separated device list, e.g. R1 or R1,SW1.")
    parser.add_argument("--vault-password-file", type=Path)
    parser.add_argument("--ask-vault-pass", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")
    args = parser.parse_args()

    try:
        result = run_backup(
            inventory=args.inventory,
            playbook=args.playbook,
            policy_path=args.policy,
            data_dir=args.data_dir,
            limit=args.limit,
            vault_password_file=args.vault_password_file,
            ask_vault_pass=args.ask_vault_pass,
            run_audit=not args.skip_audit,
        )
    except BackupError as error:
        print(f"BACKUP ERROR: {error}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
