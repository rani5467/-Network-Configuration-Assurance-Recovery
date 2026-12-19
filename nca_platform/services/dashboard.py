import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INTENT_FILE = ROOT / "intent" / "network_intent.json"
REPORT_DIR = ROOT / "validation" / "reports"

STATUSES = (
    "PASS",
    "FAIL",
    "MANUAL_REVIEW",
    "NOT_APPLICABLE",
    "UNKNOWN",
    "UNSUPPORTED",
)


def load_latest_report():
    reports = sorted(
        REPORT_DIR.glob("NCA-R_validation_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not reports:
        return None, None

    path = reports[0]
    data = json.loads(path.read_text())

    return path, data


def load_dashboard_data():
    intent = json.loads(INTENT_FILE.read_text())
    report_path, report = load_latest_report()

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
        "summary": {
            "total_devices": len(devices),
            "audited_devices": sum(
                device["audit_scope"] for device in devices
            ),
            "total_checks": len(results),
            "counts": counts,
        },
        "latest_report": report_info,
        "results": safe_results,
    }
