import json

from nca_platform.services.configuration import (
    ConfigurationError,
    load_configuration_inventory,
)
from nca_platform.services.project_config import load_network_intent
from nca_platform.services.project_config import get_project_paths



STATUSES = (
    "PASS",
    "FAIL",
    "MANUAL_REVIEW",
    "NOT_APPLICABLE",
    "UNKNOWN",
    "UNSUPPORTED",
)


def load_latest_report():
    report_dir = get_project_paths().validation_reports_dir

    if not report_dir.is_dir():
        return None, None

    reports = sorted(
        report_dir.glob("NCA-R_validation_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not reports:
        return None, None

    path = reports[0]
    data = json.loads(path.read_text())

    return path, data


def load_dashboard_data():
    intent = load_network_intent()
    report_path, report = load_latest_report()

    try:
        backup_inventory = load_configuration_inventory()
    except (ConfigurationError, OSError, ValueError):
        backup_inventory = None

    backup_devices = {
        item["device_id"]: item
        for item in (backup_inventory or {}).get("devices", [])
    }
    backup_summary = (backup_inventory or {}).get("summary", {})

    results = report.get("results", []) if report else []
    device_sources = report.get("device_sources", {}) if report else {}

    counts = {
        status: sum(
            result.get("status") == status
            for result in results
        )
        for status in STATUSES
    }

    devices = []

    for item in intent.get("devices", []):
        device_id = item["id"]

        device_results = [
            result for result in results
            if result.get("device") == device_id
        ]

        source_info = device_sources.get(device_id)

        devices.append({
            "id": device_id,
            "vendor": item.get("vendor", "Unknown"),
            "platform": item.get("platform", "Unknown"),
            "role": item.get("role", "Unknown"),
            "management_ip": item.get("management_ip"),
            "management_interface": item.get("management_interface"),
            "stp": item.get("stp"),
            "baseline_commit": item.get("baseline_commit"),
            "backup_status": backup_devices.get(device_id, {}).get(
                "backup_status", "NOT_CONFIGURED"
            ),
            "backup_freshness": backup_devices.get(device_id, {}).get(
                "freshness", {}
            ).get("status", "UNKNOWN"),
            "backup_versions": backup_devices.get(device_id, {}).get(
                "version_count", 0
            ),
            "backup_last_success": backup_devices.get(device_id, {}).get(
                "last_success_at"
            ),
            "audit_scope": bool(device_results),
            "audit_checks": len(device_results),
            "audit_pass": sum(
                r.get("status") == "PASS" for r in device_results
            ),
            "audit_fail": sum(
                r.get("status") == "FAIL" for r in device_results
            ),
            "latest_change": (
                source_info.get("latest_change")
                if source_info else None
            ),
        })

    safe_results = [
        {
            key: result.get(key)
            for key in (
                "rule",
                "status",
                "device",
                "interface",
                "detail",
                "expected_mode",
                "observed_mode",
                "expected_vlans",
                "observed_vlans",
                "expected_native_vlan",
                "observed_native_vlan",
                "configuration_mode",
            )
            if key in result
        }
        for result in results
    ]

    report_info = None

    if report:
        report_info = {
            "filename": report_path.name,
            "generated_at": report.get("generated_at"),
            "git_revision": report.get("source", {}).get("revision"),
            "rules": report.get("rules", []),
            "total_checks": len(results),
        }

    return {
        "project": "NCA-R",
        "version": "0.1.0",
        "devices": devices,
        "backup_inventory_available": backup_inventory is not None,
        "summary": {
            "total_devices": len(devices),
            "backups_available": backup_summary.get("backups_available", 0),
            "backups_stale": backup_summary.get("backups_stale", 0),
            "backups_missing": backup_summary.get("backups_missing", 0),
            "audited_devices": sum(
                device["audit_scope"] for device in devices
            ),
            "total_checks": len(results),
            "counts": counts,
        },
        "latest_report": report_info,
        "results": safe_results,
    }
