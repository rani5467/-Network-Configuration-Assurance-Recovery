#!/usr/bin/env python3
"""Cisco IOS security-audit CLI and orchestration layer.

Rule implementations live in audit.rules; this module retains the historical
import surface used by the CLI, tests and platform integration.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audit.common import (
    EXPECTED_MGMT_VLAN,
    EXPECTED_TRUNK_VLANS,
    MAX_VTY_IDLE_SECONDS,
    ROOT,
    VALID_STATUSES,
    result,
)
from audit.rules.access import (
    _aaa_is_enabled,
    _aaa_login_method_lists,
    _evaluate_aaa_method_list,
    audit_aaa_configuration,
    build_aaa_context,
    audit_line_authentication,
    audit_ssh_version,
    audit_vty,
    evaluate_line_authentication,
)
from audit.rules.identity import audit_enable_secret, audit_local_users
from audit.rules.network import (
    audit_management_vlan,
    audit_trunks,
    load_device_evidence,
    load_device_role,
    load_device_roles,
)
from audit.rules.services import (
    audit_acl,
    audit_http_management,
    audit_logging,
    audit_snmp,
    load_snmp_user_output,
    parse_snmp_user_output,
)
from network.ios_parser import parse_ios_config, parse_vlan_list


INPUT_DIR = ROOT / "audit" / "input"
REPORT_DIR = ROOT / "audit" / "reports"
POLICY_FILE = ROOT / "config" / "policy.yml"


def load_audit_policy(path: Path | None = None) -> dict:
    """Load the shared audit section from config/policy.yml."""
    policy_path = path or POLICY_FILE
    try:
        data = yaml.safe_load(policy_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"Unable to load policy file: {policy_path}") from error
    audit_policy = data.get("audit", {})
    if not isinstance(audit_policy, dict):
        raise ValueError("The audit policy section must be a YAML mapping.")
    return audit_policy

def overall_status(results: list[dict]) -> str:
    statuses = {item["status"] for item in results}

    if not statuses or statuses == {"NOT_APPLICABLE"}:
        return "NOT_APPLICABLE"
    if "FAIL" in statuses:
        return "FAIL"
    if statuses.intersection({"MANUAL_REVIEW", "UNKNOWN", "UNSUPPORTED"}):
        return "MANUAL_REVIEW"
    if statuses.issubset({"PASS", "NOT_APPLICABLE"}):
        return "PASS"

    # Unknown future status values must never be silently treated as PASS.
    return "MANUAL_REVIEW"


def audit_device(
    path: Path,
    snmp_evidence_dir: Path | None = None,
    policy: dict | None = None,
    device_roles: dict[str, str] | None = None,
) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    config = parse_ios_config(text)
    aaa_context = build_aaa_context(config)
    evidence = load_device_evidence(path.stem)
    snmp_user_output = load_snmp_user_output(path.stem, snmp_evidence_dir)
    device_role = (
        device_roles.get(path.stem)
        if device_roles is not None
        else load_device_role(path.stem)
    )

    results = [
        audit_ssh_version(config),
        *audit_vty(config, policy, aaa_context),
        audit_line_authentication(config, "con", aaa_context),
        audit_line_authentication(config, "aux", aaa_context),
        audit_local_users(config, policy),
        audit_aaa_configuration(config, aaa_context),
        audit_enable_secret(config),
        audit_management_vlan(
            config, path.stem, evidence, policy, device_role=device_role
        ),
        audit_trunks(config, policy),
        audit_snmp(config, snmp_user_output, policy),
        audit_http_management(config),
        audit_logging(config),
        audit_acl(config),
    ]

    return {
        "device": path.stem,
        "device_role": device_role,
        "source_file": str(path.relative_to(ROOT)),
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "audit_type": (
            "Configuration audit with manually recorded live evidence"
            if evidence or snmp_user_output is not None else "Offline configuration audit"
        ),
        "evidence_file": (
            f"audit/evidence/{path.stem}.json" if evidence else None
        ),
        "evidence_observed_on": (
            evidence.get("observed_on") if evidence else None
        ),
        "evidence_type": (
            evidence.get("evidence_type") if evidence else None
        ),
        "snmp_user_output_file": (
            f"{path.stem}.show-snmp-user.txt" if snmp_user_output is not None else None
        ),
        "overall_status": overall_status(results),
        "checks": results,
    }


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


def markdown_report(report: dict) -> str:
    lines = [
        f"# Security Audit — {report['device']}",
        "",
        f"- Date: {report['audited_at']}",
        f"- Source: `{report['source_file']}`",
        f"- Audit type: {report.get('audit_type', 'Offline configuration audit')}",
        f"- Evidence file: {report.get('evidence_file') or 'Not available'}",
        f"- Evidence observed on: {report.get('evidence_observed_on') or 'Not available'}",
        f"- SNMP user output: {report.get('snmp_user_output_file') or 'Not available'}",
        f"- Overall status: **{report['overall_status']}**",
        "",
        "## Audit Results",
        "",
        "| Rule | Status | Detail |",
        "|---|---|---|",
    ]

    for check in report["checks"]:
        detail = check["detail"].replace("|", "\\|")
        lines.append(
            f"| `{check['rule']}` | **{check['status']}** | {detail} |"
        )

    lines.extend([
        "",
        "## Limitations",
        "",
        "- Configuration-based checks use the saved configuration; SNMP_SECURITY also uses the supplied show snmp user output when available.",
        "- SNMP user output is captured separately and may become stale; refresh it before each audit run.",
        "- Operational state must be checked separately on the live device.",
        "- PASS does not guarantee that the entire device is secure.",
        "- MANUAL_REVIEW requires administrator assessment.",
        "- No device configuration was changed by this audit.",
        "",
    ])

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cisco IOS configuration audit with optional captured show snmp user evidence."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=INPUT_DIR,
        help="Directory containing .cfg files.",
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=POLICY_FILE,
        help="Shared YAML policy file.",
    )
    parser.add_argument(
        "--snmp-user-output-dir",
        type=Path,
        default=ROOT / "audit" / "evidence",
        help="Directory containing <device>.show-snmp-user.txt files captured from live devices.",
    )
    args = parser.parse_args()

    try:
        audit_policy = load_audit_policy(args.policy)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    input_dir = args.input_dir.resolve()

    if not input_dir.is_dir():
        print(f"ERROR: Input directory not found: {input_dir}", file=sys.stderr)
        return 1

    files = sorted(input_dir.glob("*.cfg"))

    if not files:
        print(f"ERROR: No .cfg files found in {input_dir}", file=sys.stderr)
        return 1

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    all_reports = []
    device_roles = load_device_roles()
    snmp_evidence_dir = args.snmp_user_output_dir.resolve()

    for config_file in files:
        try:
            report = audit_device(
                config_file,
                snmp_evidence_dir,
                audit_policy,
                device_roles=device_roles,
            )
            all_reports.append(report)

            md_path = REPORT_DIR / f"{report['device']}-{timestamp}.md"
            json_path = REPORT_DIR / f"{report['device']}-{timestamp}.json"

            write_private(md_path, markdown_report(report))
            write_private(
                json_path,
                json.dumps(report, indent=2) + "\n",
            )

            print(f"\nDevice: {report['device']}")
            print(f"Overall: {report['overall_status']}")

            for check in report["checks"]:
                print(
                    f"  {check['status']:16} "
                    f"{check['rule']}"
                )

            print(f"Markdown: {md_path.relative_to(ROOT)}")
            print(f"JSON:     {json_path.relative_to(ROOT)}")

        except OSError as error:
            print(f"ERROR reading {config_file.name}: {error}", file=sys.stderr)
            return 1

    summary_path = REPORT_DIR / f"audit-summary-{timestamp}.json"
    write_private(
        summary_path,
        json.dumps(all_reports, indent=2) + "\n",
    )

    print("\nAUDIT COMPLETED")
    print(f"Devices audited: {len(all_reports)}")
    print(f"Summary: {summary_path.relative_to(ROOT)}")
    print("No device configuration was modified.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
