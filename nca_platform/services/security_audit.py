"""Read-only API projection of saved Cisco security audit reports."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from nca_platform.services.project_config import get_project_paths

SUMMARY_PATTERN = re.compile(r"^audit-summary-(\d{8}T\d{6}Z)\.json$")
DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
VALID_STATUSES = {"PASS", "FAIL", "MANUAL_REVIEW", "NOT_APPLICABLE"}


def _parse_summary(path: Path) -> dict | None:
    match = SUMMARY_PATTERN.fullmatch(path.name)
    if not match:
        return None
    try:
        timestamp = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ")
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, list):
        return None

    devices = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        device = item.get("device")
        checks = item.get("checks")
        if not isinstance(device, str) or not DEVICE_PATTERN.fullmatch(device):
            continue
        if not isinstance(checks, list):
            continue
        safe_checks = []
        for check in checks:
            if not isinstance(check, dict):
                continue
            rule = check.get("rule")
            status = check.get("status")
            detail = check.get("detail")
            if not isinstance(rule, str) or status not in VALID_STATUSES:
                continue
            safe_checks.append({
                "rule": rule[:80],
                "status": status,
                "detail": str(detail or "")[:1500],
            })
        counts = {
            status: sum(check["status"] == status for check in safe_checks)
            for status in ("PASS", "FAIL", "MANUAL_REVIEW", "NOT_APPLICABLE")
        }
        devices.append({
            "device": device,
            "audited_at": item.get("audited_at"),
            "audit_type": item.get("audit_type", "Offline configuration audit"),
            "overall_status": item.get("overall_status", "UNKNOWN"),
            "evidence_observed_on": item.get("evidence_observed_on"),
            "snmp_user_output_available": bool(item.get("snmp_user_output_file")),
            "counts": counts,
            "total_checks": len(safe_checks),
            "checks": safe_checks,
        })

    if not devices:
        return None

    return {
        "run_id": path.stem,
        "generated_at": timestamp.replace(microsecond=0).isoformat() + "Z",
        "report_file": path.name,
        "device_count": len(devices),
        "summary": {
            status: sum(
                device["counts"].get(status, 0)
                for device in devices
            )
            for status in ("PASS", "FAIL", "MANUAL_REVIEW", "NOT_APPLICABLE")
        },
        "devices": devices,
    }


def list_security_audit_runs(limit: int = 20) -> dict:
    if not 1 <= limit <= 100:
        raise ValueError("Audit history limit must be between 1 and 100.")
    report_dir = get_project_paths().audit_reports_dir
    if not report_dir.is_dir():
        return {"total": 0, "runs": []}

    candidates = sorted(
        report_dir.glob("audit-summary-*.json"),
        key=lambda item: item.name,
        reverse=True,
    )
    runs = []
    for path in candidates:
        run = _parse_summary(path)
        if run is not None:
            runs.append(run)
        if len(runs) >= limit:
            break
    return {"total": len(runs), "runs": runs}


def get_latest_security_audit() -> dict | None:
    data = list_security_audit_runs(limit=1)
    return data["runs"][0] if data["runs"] else None
