"""Local background operations for Ansible configuration backups.

Vault passwords are passed in memory, written to a short-lived mode-0600 file
for Ansible, and never included in the persisted operation record.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPERATIONS_DIR = ROOT / "data" / "operations"
RUNS_FILE = OPERATIONS_DIR / "backup-runs.json"
MAPPING_FILE = ROOT / "nca_platform" / "config" / "device_mapping.local.json"
DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
RUN_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
MAX_RUNS = 30
STALE_JOB_SECONDS = 1800
_LOCK = threading.RLock()


class BackupRunInProgress(RuntimeError):
    """Raised when another backup operation is already active."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _ensure_dir() -> None:
    OPERATIONS_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(OPERATIONS_DIR, 0o700)


def _read_runs() -> list[dict]:
    if not RUNS_FILE.exists():
        return []
    try:
        payload = json.loads(RUNS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Backup operation history is unreadable.") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("runs"), list):
        raise RuntimeError("Backup operation history has an invalid format.")
    return [item for item in payload["runs"] if isinstance(item, dict)]


def _write_runs(runs: list[dict]) -> None:
    _ensure_dir()
    temporary = OPERATIONS_DIR / f".backup-runs-{uuid.uuid4().hex}.tmp"
    data = {"schema_version": 1, "updated_at": _utc_now(), "runs": runs[:MAX_RUNS]}
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, RUNS_FILE)
        os.chmod(RUNS_FILE, 0o600)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _normalise_devices(devices: list[str] | None) -> list[str]:
    if devices is None:
        return []
    if not isinstance(devices, list) or len(devices) > 50:
        raise ValueError("Select no more than 50 devices.")
    normalised = []
    for device in devices:
        if not isinstance(device, str) or not DEVICE_PATTERN.fullmatch(device):
            raise ValueError("The device selection contains an invalid identifier.")
        if device not in normalised:
            normalised.append(device)
    return normalised


def _resolve_inventory_hosts(device_ids: list[str]) -> list[str]:
    if not device_ids:
        return []
    if not MAPPING_FILE.is_file():
        raise RuntimeError("The private NCA-R device mapping is not available.")
    try:
        mapping = json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("The private NCA-R device mapping is invalid.") from error

    if not isinstance(mapping, dict) or not isinstance(mapping.get("devices"), list):
        raise RuntimeError("The private NCA-R device mapping has an invalid structure.")

    name_by_id = {}
    for item in mapping["devices"]:
        if not isinstance(item, dict):
            raise RuntimeError("The private NCA-R device mapping has an invalid entry.")
        if item.get("kind") != "managed_network_device":
            continue

        device_id = item.get("intent_id")
        inventory_name = item.get("ansible_inventory_hostname") or device_id
        if (
            not isinstance(device_id, str)
            or not DEVICE_PATTERN.fullmatch(device_id)
            or not isinstance(inventory_name, str)
            or not DEVICE_PATTERN.fullmatch(inventory_name)
        ):
            raise RuntimeError(
                "The private NCA-R device mapping contains an invalid device identifier."
            )
        if device_id in name_by_id:
            raise RuntimeError("The private NCA-R device mapping contains duplicate device IDs.")
        name_by_id[device_id] = inventory_name

    unknown = sorted(set(device_ids) - set(name_by_id))
    if unknown:
        raise ValueError("Unknown managed device(s): " + ", ".join(unknown))
    return [name_by_id[item] for item in device_ids]


def _mark_interrupted(runs: list[dict]) -> None:
    now = datetime.now(timezone.utc)
    for item in runs:
        if item.get("status") not in {"PENDING", "RUNNING"}:
            continue
        started = item.get("started_at") or item.get("created_at")
        try:
            age = (now - datetime.fromisoformat(started.replace("Z", "+00:00"))).total_seconds()
        except (ValueError, AttributeError, TypeError):
            age = STALE_JOB_SECONDS + 1
        if age > STALE_JOB_SECONDS:
            item.update({
                "status": "INTERRUPTED",
                "finished_at": _utc_now(),
                "error": "The server restarted or the operation stopped before recording a result.",
            })


def start_backup_run(devices: list[str] | None, vault_password: str) -> tuple[dict, list[str]]:
    selected = _normalise_devices(devices)
    if not isinstance(vault_password, str) or not vault_password:
        raise ValueError("An Ansible Vault password is required.")
    if len(vault_password) > 2048 or "\n" in vault_password or "\r" in vault_password or "\x00" in vault_password:
        raise ValueError("The Vault password must be a single line of at most 2048 characters.")

    resolved_hosts = _resolve_inventory_hosts(selected)
    with _LOCK:
        runs = _read_runs()
        _mark_interrupted(runs)
        active = next(
            (item for item in runs if item.get("status") in {"PENDING", "RUNNING"}),
            None,
        )
        if active:
            _write_runs(runs)
            raise BackupRunInProgress(
                f"Backup run {active.get('run_id', '')} is already {active.get('status', '').lower()}."
            )

        record = {
            "run_id": uuid.uuid4().hex,
            "operation": "ANSIBLE_CONFIGURATION_BACKUP",
            "status": "PENDING",
            "requested_devices": selected,
            "target_count": len(selected) if selected else None,
            "created_at": _utc_now(),
            "started_at": None,
            "finished_at": None,
            "result": None,
            "error": None,
        }
        runs.insert(0, record)
        _write_runs(runs)
    # Only the in-memory task receives the password. It is not part of record.
    return record, resolved_hosts


def _update_run(run_id: str, **changes) -> dict | None:
    with _LOCK:
        runs = _read_runs()
        for item in runs:
            if item.get("run_id") == run_id:
                item.update(changes)
                _write_runs(runs)
                return dict(item)
    return None


def _safe_result(result: dict) -> dict:
    return {
        "success": bool(result.get("success")),
        "source": result.get("source"),
        "generated_at": result.get("generated_at"),
        "ansible_return_code": result.get("ansible_return_code"),
        "audit_return_code": result.get("audit_return_code"),
        "devices": result.get("devices", {}),
        "failed_devices": result.get("failed_devices", []),
    }


def execute_backup_run(run_id: str, devices: list[str], resolved_hosts: list[str],
                       vault_password: str) -> None:
    _update_run(run_id, status="RUNNING", started_at=_utc_now(), error=None)
    temporary_dir = None
    try:
        _ensure_dir()
        temporary_dir = Path(tempfile.mkdtemp(prefix="vault-", dir=OPERATIONS_DIR))
        os.chmod(temporary_dir, 0o700)
        vault_file = temporary_dir / "password"
        descriptor = os.open(vault_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(vault_password + "\n")
            handle.flush()
            os.fsync(handle.fileno())

        from scripts.backup import run_backup

        result = run_backup(
            limit=",".join(resolved_hosts) if resolved_hosts else None,
            vault_password_file=vault_file,
            run_audit=True,
        )
        safe = _safe_result(result)
        status = "COMPLETED" if safe["success"] else "FAILED"
        _update_run(
            run_id,
            status=status,
            finished_at=_utc_now(),
            result=safe,
            error=None if safe["success"] else "Backup or its post-collection audit reported a failure.",
        )
    except Exception as error:  # keep the job record useful, never store the secret
        message = str(error).replace(vault_password, "[REDACTED]")
        _update_run(
            run_id,
            status="FAILED",
            finished_at=_utc_now(),
            error=message[:1000] or "Backup operation failed.",
        )
    finally:
        if temporary_dir and temporary_dir.exists():
            shutil.rmtree(temporary_dir, ignore_errors=True)


def list_backup_runs(limit: int = 20) -> dict:
    if not 1 <= limit <= 100:
        raise ValueError("Run history limit must be between 1 and 100.")
    with _LOCK:
        runs = _read_runs()
        _mark_interrupted(runs)
        _write_runs(runs)
        return {"total": len(runs), "runs": runs[:limit]}


def get_backup_run(run_id: str) -> dict | None:
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("Invalid backup run identifier.")
    with _LOCK:
        for item in _read_runs():
            if item.get("run_id") == run_id:
                # Return a copy without any private execution-only fields.
                return dict(item)
    return None
