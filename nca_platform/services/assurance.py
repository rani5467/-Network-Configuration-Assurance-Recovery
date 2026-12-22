import json
import re
from pathlib import Path

from validation.engine.validator import run_validation


ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "validation" / "reports"
REPORT_PATTERN = "NCA-R_validation_*.json"


def _read_report(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Unable to read validation report.") from error

    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise RuntimeError("Invalid validation report format.")

    return data


def _report_summary(path, data):
    summary = data.get("summary", {})
    return {
        "report_id": path.name,
        "generated_at": data.get("generated_at"),
        "git_revision": data.get("source", {}).get("revision"),
        "rules": data.get("rules", []),
        "interfaces_checked": summary.get("interfaces_checked", 0),
        "total_checks": summary.get("total", len(data["results"])),
        "counts": summary.get("counts", {}),
    }


def list_assurance_reports(limit=30):
    if not 1 <= limit <= 100:
        raise ValueError("Report limit must be between 1 and 100.")

    files = sorted(
        REPORT_DIR.glob(REPORT_PATTERN),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    reports = []
    for path in files[:limit]:
        try:
            data = _read_report(path)
            reports.append(_report_summary(path, data))
        except RuntimeError:
            continue

    return {
        "total_reports": len(files),
        "reports_returned": len(reports),
        "reports": reports,
    }


def get_assurance_report(report_id):
    if not re.fullmatch(
        r"NCA-R_validation_[A-Za-z0-9T_.-]+\.json",
        report_id or "",
    ):
        raise ValueError("Invalid report identifier.")

    path = REPORT_DIR / report_id

    if not path.is_file() or path.parent.resolve() != REPORT_DIR.resolve():
        return None

    data = _read_report(path)

    return {
        **_report_summary(path, data),
        "project": data.get("project"),
        "schema_version": data.get("schema_version"),
        "source": data.get("source", {}),
        "device_sources": data.get("device_sources", {}),
        "results": data["results"],
    }


def get_latest_assurance_report():
    history = list_assurance_reports(limit=1)
    if not history["reports"]:
        return None

    return get_assurance_report(history["reports"][0]["report_id"])


def execute_assurance():
    report, path = run_validation()
    return {
        **_report_summary(path, report),
        "project": report.get("project"),
        "schema_version": report.get("schema_version"),
        "source": report.get("source", {}),
        "device_sources": report.get("device_sources", {}),
        "results": report.get("results", []),
    }
