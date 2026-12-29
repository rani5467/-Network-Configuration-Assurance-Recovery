"""Configuration history API backed by the private Ansible-created local Git repo."""
import json
import re
import subprocess
from datetime import datetime, timezone
from nca_platform.services.project_config import (
    ProjectConfigError,
    get_project_paths,
    load_device_mapping,
    load_security_policy,
)
from validation.sources.local_git import device_config_path


DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class ConfigurationError(RuntimeError):
    pass


class DeviceNotManagedError(ValueError):
    pass


def _git(*args, check=True):
    git_repo = get_project_paths().config_history

    if not git_repo.is_dir() or not (git_repo / ".git").exists():
        raise ConfigurationError("Local configuration history is not initialized.")

    try:
        result = subprocess.run(
            ["git", "-C", str(git_repo), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ConfigurationError("Local Git operation failed.") from error

    if check and result.returncode != 0:
        raise ConfigurationError("Unable to read local configuration history.")
    return result


def _load_mapping():
    try:
        return load_device_mapping()
    except ProjectConfigError as error:
        raise ConfigurationError(
            "Local device mapping unavailable or invalid."
        ) from error


def _resolve_device(device_id):
    if not isinstance(device_id, str) or not DEVICE_PATTERN.fullmatch(device_id):
        raise DeviceNotManagedError("Unknown or unmanaged device.")

    mapping = _load_mapping()
    for item in mapping.get("devices", []):
        if item.get("intent_id") != device_id or item.get("kind") != "managed_network_device":
            continue
        inventory_name = item.get("ansible_inventory_hostname") or device_id
        if not isinstance(inventory_name, str) or not DEVICE_PATTERN.fullmatch(inventory_name):
            raise ConfigurationError("Invalid Ansible inventory device mapping.")
        return inventory_name

    raise DeviceNotManagedError("Unknown or unmanaged device.")


def _read_state():
    state_file = get_project_paths().backup_state

    if not state_file.is_file():
        return {}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigurationError("Local backup state is invalid.") from error
    return data.get("devices", {}) if isinstance(data, dict) else {}


def _stale_after_minutes():
    try:
        policy = load_security_policy()
        backup_policy = policy.get("backup", {})
        if not isinstance(backup_policy, dict):
            return 90
        return int(backup_policy.get("stale_after_minutes", 90))
    except (ProjectConfigError, ValueError, TypeError):
        return 90


def _parse_timestamp(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _freshness(last_success_at):
    last_success = _parse_timestamp(last_success_at)
    if last_success is None:
        return {"status": "UNKNOWN", "stale_after_minutes": _stale_after_minutes()}
    age_seconds = max(0, (datetime.now(timezone.utc) - last_success).total_seconds())
    threshold = _stale_after_minutes() * 60
    return {
        "status": "STALE" if age_seconds > threshold else "FRESH",
        "age_seconds": int(age_seconds),
        "stale_after_minutes": int(threshold / 60),
    }


def _version_record(commit, timestamp, subject, device):
    path = device_config_path(device)
    blob = _git("rev-parse", f"{commit}:{path}").stdout.strip()
    return {
        "commit": commit,
        "short_commit": commit[:12],
        "blob_sha": blob,
        "timestamp": timestamp,
        "subject": subject[:160],
    }


def get_configuration_history(device_id, limit=20):
    if not 1 <= limit <= 50:
        raise ValueError("History limit must be between 1 and 50.")

    device = _resolve_device(device_id)
    state = _read_state().get(device, {})
    relative_path = device_config_path(device)

    git_repo = get_project_paths().config_history
    if not git_repo.is_dir() or not (git_repo / ".git").exists():
        return {
            "device_id": device_id,
            "inventory_hostname": device,
            "backup_status": "MISSING",
            "repository_revision": None,
            "version_count": 0,
            "versions": [],
            "last_success_at": state.get("last_success_at"),
            "last_change_at": state.get("last_change_at"),
            "freshness": _freshness(state.get("last_success_at")),
        }

    head_result = _git("rev-parse", "--verify", "HEAD", check=False)
    if head_result.returncode != 0:
        return {
            "device_id": device_id,
            "inventory_hostname": device,
            "backup_status": "MISSING",
            "repository_revision": None,
            "version_count": 0,
            "versions": [],
            "last_success_at": state.get("last_success_at"),
            "last_change_at": state.get("last_change_at"),
            "freshness": _freshness(state.get("last_success_at")),
        }
    repository_revision = head_result.stdout.strip()

    path_check = _git("cat-file", "-e", f"HEAD:{relative_path}", check=False)
    if path_check.returncode != 0:
        status = state.get("status", "MISSING")
        if status == "SUCCESS":
            status = "HISTORY_ERROR"
        return {
            "device_id": device_id,
            "inventory_hostname": device,
            "backup_status": status if status in {"FAILED_LAST_ATTEMPT", "HISTORY_ERROR"} else "MISSING",
            "repository_revision": repository_revision,
            "version_count": 0,
            "versions": [],
            "last_success_at": state.get("last_success_at"),
            "last_change_at": state.get("last_change_at"),
            "freshness": _freshness(state.get("last_success_at")),
        }

    count_result = _git("rev-list", "--count", "HEAD", "--", relative_path)
    version_count = int(count_result.stdout.strip() or "0")
    log_result = _git(
        "log",
        f"-n{limit}",
        "--format=%H%x1f%cI%x1f%s",
        "HEAD",
        "--",
        relative_path,
    )

    versions = []
    for line in log_result.stdout.splitlines():
        parts = line.split("\x1f", 2)
        if len(parts) != 3:
            continue
        commit, timestamp, subject = parts
        versions.append(_version_record(commit, timestamp, subject, device))

    backup_status = state.get("status", "SUCCESS")
    if backup_status not in {"SUCCESS", "FAILED_LAST_ATTEMPT", "HISTORY_ERROR"}:
        backup_status = "SUCCESS"

    return {
        "device_id": device_id,
        "inventory_hostname": device,
        "backup_status": backup_status,
        "repository_revision": repository_revision,
        "current_blob_sha": _git("rev-parse", f"HEAD:{relative_path}").stdout.strip(),
        "version_count": version_count,
        "versions_returned": len(versions),
        "versions": versions,
        "latest_version": versions[0] if versions else None,
        "last_success_at": state.get("last_success_at"),
        "last_change_at": state.get("last_change_at"),
        "freshness": _freshness(state.get("last_success_at")),
        "snmp_evidence": state.get("snmp_evidence", "UNKNOWN"),
        "content_exposed": False,
    }


def load_configuration_inventory():
    mapping = _load_mapping()
    managed = [
        item for item in mapping.get("devices", [])
        if item.get("kind") == "managed_network_device"
    ]

    devices = []
    for item in managed:
        device_id = item["intent_id"]
        history = get_configuration_history(device_id, limit=1)
        devices.append({
            "device_id": device_id,
            "inventory_hostname": history["inventory_hostname"],
            "backup_status": history["backup_status"],
            "version_count": history["version_count"],
            "latest_version": history.get("latest_version"),
            "last_success_at": history.get("last_success_at"),
            "last_change_at": history.get("last_change_at"),
            "freshness": history["freshness"],
            "snmp_evidence": history.get("snmp_evidence", "UNKNOWN"),
        })

    repository_revision = None
    git_repo = get_project_paths().config_history
    if git_repo.is_dir() and (git_repo / ".git").exists():
        result = _git("rev-parse", "--verify", "HEAD", check=False)
        if result.returncode == 0:
            repository_revision = result.stdout.strip()

    return {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "ANSIBLE_LOCAL_GIT",
        "repository_revision": repository_revision,
        "summary": {
            "managed_devices": len(devices),
            "backups_available": sum(d["backup_status"] == "SUCCESS" for d in devices),
            "backups_missing": sum(d["backup_status"] == "MISSING" for d in devices),
            "backups_stale": sum(d["freshness"]["status"] == "STALE" for d in devices),
            "failed_last_attempt": sum(d["backup_status"] == "FAILED_LAST_ATTEMPT" for d in devices),
            "freshness_policy_minutes": _stale_after_minutes(),
        },
        "devices": devices,
        "content_exposed": False,
    }
