import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MAPPING_FILE = ROOT / "nca_platform/config/device_mapping.local.json"
GIT_REPO = Path("/var/lib/oxidized/repo.git")


class ConfigurationError(RuntimeError):
    pass


class DeviceNotManagedError(ValueError):
    pass


def _git(*args, check=True):
    if not GIT_REPO.is_dir():
        raise ConfigurationError("Oxidized Git repository unavailable.")

    try:
        result = subprocess.run(
            ["git", f"--git-dir={GIT_REPO}", *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ConfigurationError("Git operation failed.") from error

    if check and result.returncode != 0:
        raise ConfigurationError("Unable to read configuration history.")

    return result


def _load_mapping():
    if not MAPPING_FILE.is_file():
        raise ConfigurationError("Local device mapping unavailable.")

    try:
        return json.loads(MAPPING_FILE.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigurationError("Invalid local device mapping.") from error


def _resolve_device(device_id):
    mapping = _load_mapping()

    for device in mapping.get("devices", []):
        if device.get("intent_id") == device_id:
            name = device.get("oxidized_node_name")

            if not name:
                raise DeviceNotManagedError(
                    f"{device_id} is not managed by Oxidized."
                )

            if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                raise ConfigurationError("Invalid Oxidized device mapping.")

            return name

    raise DeviceNotManagedError("Unknown or unmanaged device.")


def _version_record(commit, timestamp, subject, device):
    blob = _git("rev-parse", f"{commit}:{device}").stdout.strip()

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

    head_result = _git("rev-parse", "--verify", "HEAD")
    repository_revision = head_result.stdout.strip()

    available = set(
        _git("ls-tree", "--name-only", "HEAD").stdout.splitlines()
    )

    if device not in available:
        return {
            "device_id": device_id,
            "oxidized_node": device,
            "backup_status": "MISSING",
            "repository_revision": repository_revision,
            "version_count": 0,
            "versions": [],
            "freshness": {
                "status": "NOT_CONFIGURED",
                "policy": None,
            },
        }

    count_result = _git(
        "rev-list", "--count", "HEAD", "--", device
    )
    version_count = int(count_result.stdout.strip())

    log_result = _git(
        "log",
        f"-n{limit}",
        "--format=%H%x1f%cI%x1f%s",
        "HEAD",
        "--",
        device,
    )

    versions = []

    for line in log_result.stdout.splitlines():
        parts = line.split("\x1f", 2)

        if len(parts) != 3:
            continue

        commit, timestamp, subject = parts

        versions.append(
            _version_record(commit, timestamp, subject, device)
        )

    current_blob = _git(
        "rev-parse", f"HEAD:{device}"
    ).stdout.strip()

    return {
        "device_id": device_id,
        "oxidized_node": device,
        "backup_status": "AVAILABLE",
        "repository_revision": repository_revision,
        "current_blob_sha": current_blob,
        "version_count": version_count,
        "versions_returned": len(versions),
        "versions": versions,
        "latest_version": versions[0] if versions else None,
        "freshness": {
            "status": "NOT_CONFIGURED",
            "policy": None,
        },
        "content_exposed": False,
    }


def load_configuration_inventory():
    mapping = _load_mapping()

    devices = []

    for item in mapping.get("devices", []):
        if item.get("kind") != "managed_network_device":
            continue

        device_id = item["intent_id"]
        history = get_configuration_history(device_id, limit=1)

        devices.append({
            "device_id": device_id,
            "oxidized_node": item["oxidized_node_name"],
            "backup_status": history["backup_status"],
            "version_count": history["version_count"],
            "latest_version": history.get("latest_version"),
            "freshness": history["freshness"],
        })

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "OXIDIZED_GIT",
        "repository_revision": (
            _git("rev-parse", "--verify", "HEAD").stdout.strip()
        ),
        "summary": {
            "managed_devices": len(devices),
            "backups_available": sum(
                d["backup_status"] == "AVAILABLE" for d in devices
            ),
            "backups_missing": sum(
                d["backup_status"] == "MISSING" for d in devices
            ),
            "freshness_policy": "NOT_CONFIGURED",
        },
        "devices": devices,
        "content_exposed": False,
    }
