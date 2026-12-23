"""SNMP, HTTP management, logging and ACL checks."""

from __future__ import annotations

import re
from pathlib import Path

from audit.common import ROOT, result


def parse_snmp_user_output(output: str) -> list[dict]:
    """Parse Cisco IOS 'show snmp user' output into user protocol records."""
    records: list[dict] = []
    current: dict | None = None

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        match = re.match(r"^User\s+name\s*:\s*(.+)$", line, re.IGNORECASE)
        if match:
            if current is not None:
                records.append(current)
            current = {
                "username": match.group(1).strip(),
                "authentication_protocol": None,
                "privacy_protocol": None,
                "group": None,
            }
            continue

        if current is None:
            continue

        for field, key in (
            ("Authentication Protocol", "authentication_protocol"),
            ("Privacy Protocol", "privacy_protocol"),
            ("Privacy protocol", "privacy_protocol"),
            ("Group-name", "group"),
            ("Group name", "group"),
        ):
            field_match = re.match(rf"^{re.escape(field)}\s*:\s*(.*)$", line, re.IGNORECASE)
            if field_match:
                current[key] = field_match.group(1).strip()
                break

    if current is not None:
        records.append(current)
    return records


def audit_snmp(config: dict, show_snmp_user_output: str | None = None, policy: dict | None = None) -> dict:
    """Check community strings in config and SNMPv3 authPriv from live CLI evidence."""
    snmp_policy = (policy or {}).get("snmpv3", {})
    auth_prefixes = tuple(str(x).casefold() for x in snmp_policy.get("authentication_prefixes", ["SHA"]))
    privacy_prefixes = tuple(str(x).casefold() for x in snmp_policy.get("privacy_prefixes", ["AES"]))
    snmp_lines = [
        line.casefold() for line in config["all"]
        if line.casefold().startswith("snmp-server ")
    ]
    communities = [
        line for line in snmp_lines
        if line.startswith("snmp-server community ")
    ]

    if communities:
        return result(
            "SNMP_SECURITY",
            "FAIL",
            "SNMP community configuration (v1/v2c) was detected. Remove unused communities and use SNMPv3 authPriv where SNMP is required.",
        )

    if show_snmp_user_output and re.search(
        r"%?\s*SNMP agent not enabled\b",
        show_snmp_user_output,
        re.IGNORECASE,
    ):
        if snmp_policy.get("required", False):
            return result(
                "SNMP_SECURITY",
                "FAIL",
                "The SNMP agent is disabled, but the network policy requires SNMP.",
            )
        return result(
            "SNMP_SECURITY",
            "NOT_APPLICABLE",
            "The SNMP agent is disabled and no SNMP community was found; SNMP is optional under the current policy.",
        )

    if not show_snmp_user_output or not show_snmp_user_output.strip():
        if any(line.startswith("snmp-server user ") for line in snmp_lines):
            detail = "SNMP user lines in running-config are not treated as proof of active SNMPv3 users. Capture 'show snmp user' and provide the output as audit/evidence/<device>.show-snmp-user.txt."
        else:
            detail = "No SNMP community was found, but SNMPv3 users cannot be confirmed from running-config. Capture 'show snmp user'; provide the output as audit/evidence/<device>.show-snmp-user.txt."
        return result("SNMP_SECURITY", "MANUAL_REVIEW", detail)

    users = parse_snmp_user_output(show_snmp_user_output)
    if not users:
        return result(
            "SNMP_SECURITY",
            "MANUAL_REVIEW",
            "The supplied 'show snmp user' output contained no recognizable user records; verify the command output and IOS release.",
        )

    failures = []
    reviews = []
    for user in users:
        username = user["username"]
        auth = (user.get("authentication_protocol") or "").strip().casefold()
        privacy = (user.get("privacy_protocol") or "").strip().casefold()

        if not auth or not privacy:
            reviews.append(f"{username}: authentication/privacy protocol fields are missing")
            continue
        if auth in {"none", "no authentication", "not configured"}:
            failures.append(f"{username}: no SNMPv3 authentication protocol is active")
            continue
        if privacy in {"none", "no privacy", "not configured"}:
            failures.append(f"{username}: no SNMPv3 privacy protocol is active")
            continue
        if snmp_policy.get("require_authentication", True) and not auth.startswith(auth_prefixes):
            failures.append(f"{username}: authentication protocol '{auth}' is not in the accepted set {auth_prefixes}")
            continue
        if snmp_policy.get("require_privacy", True) and not privacy.startswith(privacy_prefixes):
            failures.append(f"{username}: privacy protocol '{privacy}' is not in the accepted set {privacy_prefixes}")
            continue

    if failures:
        return result(
            "SNMP_SECURITY",
            "FAIL",
            "; ".join(failures + reviews),
        )
    if reviews:
        return result("SNMP_SECURITY", "MANUAL_REVIEW", "; ".join(reviews))

    return result(
        "SNMP_SECURITY",
        "PASS",
        f"'show snmp user' confirms {len(users)} user(s) with configured authentication/privacy policy (authPriv).",
    )


def load_snmp_user_output(device: str, evidence_dir: Path | None = None) -> str | None:
    """Read optional output captured from the live 'show snmp user' command."""
    folder = evidence_dir or (ROOT / "audit" / "evidence")
    path = folder / f"{device}.show-snmp-user.txt"
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def audit_http_management(config: dict) -> dict:
    lines = [line.lower() for line in config["global"]]

    http_enabled = "ip http server" in lines
    https_enabled = "ip http secure-server" in lines

    if http_enabled:
        detail = (
            "Plain HTTP management server is enabled. "
            "HTTPS availability does not disable HTTP. "
            "Confirm whether HTTP is required and disable it if unnecessary."
        )
        return result("HTTP_MANAGEMENT", "FAIL", detail)

    if https_enabled:
        return result(
            "HTTP_MANAGEMENT",
            "PASS",
            "Plain HTTP is not enabled in the saved configuration; HTTPS is configured. TLS settings need separate verification.",
        )

    return result(
        "HTTP_MANAGEMENT",
        "PASS",
        "Neither HTTP nor HTTPS management server is explicitly enabled.",
    )


def audit_logging(config: dict) -> dict:
    lines = [line.lower() for line in config["all"]]

    remote_syslog = any(
        line.startswith("logging host ")
        for line in lines
    )

    buffered_logging = any(
        line.startswith("logging buffered")
        for line in lines
    )

    if remote_syslog:
        return result(
            "LOGGING",
            "PASS",
            "A remote syslog host is configured.",
        )

    if buffered_logging:
        return result(
            "LOGGING",
            "MANUAL_REVIEW",
            "Local buffered logging is configured, but no remote syslog host was detected.",
        )

    return result(
        "LOGGING",
        "MANUAL_REVIEW",
        "No buffered logging or remote syslog host was detected.",
    )


def audit_acl(config: dict) -> dict:
    all_lines = [line.lower() for line in config["all"]]

    acl_defined = any(
        line.startswith("ip access-list ")
        or re.match(r"^access-list\s+\d+", line)
        for line in all_lines
    )

    acl_applied = any(
        line.startswith("ip access-group ")
        or line.startswith("access-class ")
        for line in all_lines
    )

    if acl_defined and acl_applied:
        return result(
            "ACL_POLICY",
            "PASS",
            "ACL definitions and at least one application point were detected. Rule correctness requires detailed review.",
        )

    if acl_defined:
        return result(
            "ACL_POLICY",
            "MANUAL_REVIEW",
            "ACL definitions exist, but their application to interfaces or VTY lines was not confirmed.",
        )

    return result(
        "ACL_POLICY",
        "MANUAL_REVIEW",
        "No ACL definitions were detected. Confirm whether access filtering is required by the network policy.",
    )

