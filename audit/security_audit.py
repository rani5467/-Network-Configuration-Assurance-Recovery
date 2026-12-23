#!/usr/bin/env python3
"""
Cisco Configuration Security Audit Engine
Version 1.0

Reads saved Cisco IOS configurations.
Does not connect to devices or modify configurations.
Creates JSON and Markdown audit reports.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

import yaml

from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "audit" / "input"
REPORT_DIR = ROOT / "audit" / "reports"
POLICY_FILE = ROOT / "config" / "policy.yml"

EXPECTED_MGMT_VLAN = 99
EXPECTED_TRUNK_VLANS = {10, 20, 99, 999}
MAX_VTY_IDLE_SECONDS = 600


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

VALID_STATUSES = {
    "PASS",
    "FAIL",
    "MANUAL_REVIEW",
    "NOT_APPLICABLE",
}


def parse_ios_config(text: str) -> dict:
    """Separate global configuration and interface/VTY sections."""

    global_lines = []
    sections = {}
    current_section = None

    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue

        stripped = raw_line.strip()

        if stripped.startswith("!"):
            current_section = None
            continue

        if raw_line[0].isspace():
            if current_section:
                sections[current_section].append(stripped)
            continue

        current_section = None

        if re.match(
            r"^(interface\s+\S+|line\s+(?:vty\s+\d+(?:\s+\d+)?|con\s+\d+|aux\s+\d+))$",
            stripped,
            re.IGNORECASE,
        ):
            current_section = stripped
            sections[current_section] = []
        else:
            global_lines.append(stripped)

    all_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("!")
    ]

    return {
        "global": global_lines,
        "sections": sections,
        "all": all_lines,
    }


def result(rule: str, status: str, detail: str) -> dict:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid audit status: {status}")

    return {
        "rule": rule,
        "status": status,
        "detail": detail,
    }


def audit_ssh_version(config: dict) -> dict:
    commands = [
        line for line in config["global"]
        if line.lower().startswith("ip ssh version ")
    ]

    if any(line.lower() == "ip ssh version 2" for line in commands):
        return result(
            "SSH_VERSION",
            "PASS",
            "SSH version 2 is explicitly configured.",
        )

    if any(line.lower() == "ip ssh version 1" for line in commands):
        return result(
            "SSH_VERSION",
            "FAIL",
            "SSH version 1 is configured.",
        )

    return result(
        "SSH_VERSION",
        "MANUAL_REVIEW",
        "No explicit SSH version command found. Verify operational status with 'show ip ssh'.",
    )


def audit_vty(config: dict, policy: dict | None = None) -> list[dict]:
    sections = config["sections"]
    max_idle_seconds = int((policy or {}).get("vty_max_idle_seconds", MAX_VTY_IDLE_SECONDS))

    vty_blocks = [
        (name, commands)
        for name, commands in sections.items()
        if re.match(r"^line\s+vty\s+\d+", name, re.IGNORECASE)
    ]

    if not vty_blocks:
        return [
            result(
                "VTY_ACCESS",
                "MANUAL_REVIEW",
                "No VTY configuration blocks were found.",
            )
        ]

    transport_issues = []
    authentication_findings: list[tuple[str, str, str]] = []
    timeout_issues = []

    for name, commands in vty_blocks:
        lower = [command.lower() for command in commands]

        transport = next(
            (cmd for cmd in lower if cmd.startswith("transport input ")),
            None,
        )

        if transport is None:
            transport_issues.append(f"{name}: transport input is not explicit")
        else:
            methods = transport.split()[2:]

            if "all" in methods or "telnet" in methods:
                transport_issues.append(
                    f"{name}: Telnet or unrestricted transport is permitted"
                )
            elif "ssh" not in methods:
                transport_issues.append(
                    f"{name}: SSH is not permitted"
                )

        auth_status, auth_detail = evaluate_line_authentication(config, name, commands)
        authentication_findings.append((name, auth_status, auth_detail))

        timeout = next(
            (cmd for cmd in lower if cmd.startswith("exec-timeout ")),
            None,
        )

        if timeout is None:
            timeout_issues.append(
                f"{name}: no explicit EXEC timeout"
            )
        else:
            parts = timeout.split()

            try:
                minutes = int(parts[1])
                seconds = int(parts[2]) if len(parts) > 2 else 0
                total = minutes * 60 + seconds

                if total > max_idle_seconds:
                    timeout_issues.append(
                        f"{name}: idle timeout exceeds {max_idle_seconds // 60} minutes"
                    )
            except (ValueError, IndexError):
                timeout_issues.append(
                    f"{name}: timeout value could not be parsed"
                )

    if transport_issues:
        transport_result = result(
            "VTY_TRANSPORT",
            "FAIL",
            "; ".join(transport_issues),
        )
    else:
        transport_result = result(
            "VTY_TRANSPORT",
            "PASS",
            "All detected VTY blocks explicitly permit SSH without Telnet.",
        )

    auth_failures = [item for item in authentication_findings if item[1] == "FAIL"]
    auth_reviews = [item for item in authentication_findings if item[1] == "MANUAL_REVIEW"]
    if auth_failures:
        auth_status = "FAIL"
        auth_detail = "; ".join(f"{name}: {detail}" for name, _, detail in auth_failures)
    elif auth_reviews:
        auth_status = "MANUAL_REVIEW"
        auth_detail = "; ".join(f"{name}: {detail}" for name, _, detail in auth_reviews)
    else:
        auth_status = "PASS"
        auth_detail = "All detected VTY blocks use a validated local or AAA authentication method."

    auth_result = result("VTY_AUTHENTICATION", auth_status, auth_detail)

    if timeout_issues:
        timeout_result = result(
            "VTY_TIMEOUT",
            "MANUAL_REVIEW",
            "; ".join(timeout_issues),
        )
    else:
        timeout_result = result(
            "VTY_TIMEOUT",
            "PASS",
            f"All detected VTY blocks have an idle timeout of {max_idle_seconds} seconds or less.",
        )

    return [transport_result, auth_result, timeout_result]


def _aaa_login_method_lists(config: dict) -> dict[str, list[str]]:
    """Return configured AAA login method lists keyed by list name."""
    method_lists: dict[str, list[str]] = {}
    for line in config["global"]:
        match = re.match(
            r"^aaa\s+authentication\s+login\s+(\S+)\s+(.+)$",
            line,
            re.IGNORECASE,
        )
        if match:
            method_lists[match.group(1).casefold()] = match.group(2).casefold().split()
    return method_lists


def _aaa_is_enabled(config: dict) -> bool:
    return any(line.casefold() == "aaa new-model" for line in config["global"])


def _evaluate_aaa_method_list(config: dict, list_name: str) -> tuple[str, str]:
    if not _aaa_is_enabled(config):
        return "FAIL", "AAA method list is referenced, but 'aaa new-model' is not enabled"

    methods = _aaa_login_method_lists(config).get(list_name.casefold())
    if not methods:
        return "FAIL", f"AAA login method list '{list_name}' is not defined"

    if "none" in methods:
        return "FAIL", f"AAA login method list '{list_name}' contains 'none', which permits unauthenticated access after method errors"

    if "local" in methods or "local-case" in methods or "group" in methods:
        return "PASS", f"AAA login method list '{list_name}' is defined with an authenticated local or server-group method"

    return "MANUAL_REVIEW", f"AAA login method list '{list_name}' uses methods that this audit does not automatically validate: {' '.join(methods)}"


def evaluate_line_authentication(
    config: dict,
    section_name: str,
    commands: list[str],
) -> tuple[str, str]:
    """Validate the authentication command applied to one IOS line section."""
    lower = [command.casefold().strip() for command in commands]

    aaa_commands = [
        command for command in lower
        if command.startswith("login authentication")
    ]
    if aaa_commands:
        command = aaa_commands[-1]
        parts = command.split()
        if len(parts) != 3:
            return "MANUAL_REVIEW", "'login authentication' does not name a method list"
        return _evaluate_aaa_method_list(config, parts[2])

    if "login local" in lower:
        return "PASS", "local username authentication is enabled"

    if "login" in lower:
        if any(command.startswith("password ") for command in lower):
            return "FAIL", "shared line-password authentication is configured; use local users or a validated AAA method list"
        return "FAIL", "'login' is present without a line password or validated authentication method"

    return "FAIL", "authentication is not configured; use 'login local' or 'login authentication <list>'"


def audit_aaa_configuration(config: dict) -> dict:
    """Validate the global AAA prerequisites and login method-list definitions."""
    enabled = _aaa_is_enabled(config)
    method_lists = _aaa_login_method_lists(config)

    if not enabled and not method_lists:
        return result(
            "AAA_CONFIGURATION",
            "NOT_APPLICABLE",
            "AAA login method lists are not configured; line authentication is checked separately.",
        )

    if not enabled and method_lists:
        return result(
            "AAA_CONFIGURATION",
            "FAIL",
            "AAA login method lists are present but 'aaa new-model' is missing.",
        )

    if enabled and not method_lists:
        return result(
            "AAA_CONFIGURATION",
            "MANUAL_REVIEW",
            "'aaa new-model' is enabled, but no 'aaa authentication login' method list was found.",
        )

    insecure_lists = [name for name, methods in method_lists.items() if "none" in methods]
    if insecure_lists:
        return result(
            "AAA_CONFIGURATION",
            "FAIL",
            "The following AAA login method lists contain 'none': " + ", ".join(sorted(insecure_lists)),
        )

    unverified = [
        name for name, methods in method_lists.items()
        if not ({"local", "local-case", "group"} & set(methods))
    ]
    if unverified:
        return result(
            "AAA_CONFIGURATION",
            "MANUAL_REVIEW",
            "Method lists need manual review because their methods are not validated by this audit: " + ", ".join(sorted(unverified)),
        )

    return result(
        "AAA_CONFIGURATION",
        "PASS",
        f"AAA is enabled and {len(method_lists)} login method list(s) use a local or server-group authentication method; server reachability is not tested.",
    )


def audit_line_authentication(config: dict, line_type: str) -> dict:
    """Check console or auxiliary line authentication, including AAA lists."""
    matches = [
        (name, commands)
        for name, commands in config["sections"].items()
        if re.fullmatch(rf"line\s+{line_type}\s+\d+", name, re.IGNORECASE)
    ]
    rule_name = f"{line_type.upper()}_AUTHENTICATION"

    if not matches:
        return result(
            rule_name,
            "MANUAL_REVIEW",
            f"No {line_type} line configuration was found.",
        )

    findings = [
        (name, *evaluate_line_authentication(config, name, commands))
        for name, commands in matches
    ]
    failures = [item for item in findings if item[1] == "FAIL"]
    reviews = [item for item in findings if item[1] == "MANUAL_REVIEW"]

    if failures:
        status = "FAIL"
        detail = "; ".join(f"{name}: {message}" for name, _, message in failures)
    elif reviews:
        status = "MANUAL_REVIEW"
        detail = "; ".join(f"{name}: {message}" for name, _, message in reviews)
    else:
        status = "PASS"
        detail = f"Explicit validated authentication is configured on all detected {line_type} lines."

    return result(rule_name, status, detail)


def audit_local_users(config: dict, policy: dict | None = None) -> dict:
    """Require every configured local username to use an accepted secret type."""
    policy = policy or {}
    accepted_types = {str(value) for value in policy.get("local_user_secret_types", [8, 9])}
    legacy_type_5_status = policy.get("legacy_secret_type_5", "MANUAL_REVIEW")
    usernames = [
        line for line in config["global"]
        if re.match(r"^username\s+\S+", line, re.IGNORECASE)
    ]

    if not usernames:
        return result(
            "LOCAL_USER_SECRET",
            "FAIL",
            "No local username entries were found.",
        )

    failures: list[str] = []
    reviews: list[str] = []
    accepted: list[str] = []

    for line in usernames:
        match = re.match(r"^username\s+(\S+)\s+(.+)$", line, re.IGNORECASE)
        if not match:
            failures.append("an unparseable username entry was found")
            continue

        username, remainder = match.groups()
        tokens = remainder.split()
        secret_index = next((i for i, token in enumerate(tokens) if token.casefold() == "secret"), None)
        password_index = next((i for i, token in enumerate(tokens) if token.casefold() == "password"), None)

        if password_index is not None:
            failures.append(f"{username}: uses a 'password' field instead of a 'secret' field")
            continue

        if secret_index is None:
            failures.append(f"{username}: has no secret field")
            continue

        if secret_index + 1 >= len(tokens):
            failures.append(f"{username}: secret field has no value")
            continue

        secret_type = tokens[secret_index + 1]
        if secret_type.isdigit():
            if secret_index + 2 >= len(tokens):
                failures.append(f"{username}: secret type {secret_type} has no hash value")
                continue
            if secret_type in accepted_types:
                accepted.append(username)
            elif secret_type == "5":
                message = f"{username}: Type 5 (MD5) secret is legacy; migrate to an accepted type where supported"
                if legacy_type_5_status == "FAIL":
                    failures.append(message)
                else:
                    reviews.append(message)
            elif secret_type == "0":
                failures.append(f"{username}: Type 0 secret is stored in clear text")
            else:
                reviews.append(f"{username}: secret type {secret_type} is not recognized by this policy")
        else:
            reviews.append(f"{username}: secret type is not explicit; verify the device's IOS hashing behavior")

    if failures:
        return result(
            "LOCAL_USER_SECRET",
            "FAIL",
            "; ".join(failures + reviews),
        )

    if reviews:
        return result(
            "LOCAL_USER_SECRET",
            "MANUAL_REVIEW",
            "; ".join(reviews),
        )

    return result(
        "LOCAL_USER_SECRET",
        "PASS",
        f"All {len(accepted)} local user account(s) use accepted secret types {sorted(accepted_types)}. Password strength and account necessity are not assessed.",
    )

def audit_enable_secret(config: dict) -> dict:
    lines = [line.lower() for line in config["global"]]

    if any(re.match(r"^enable secret(?:\s+\d+)?\s+\S+", line) for line in lines):
        return result(
            "ENABLE_SECRET",
            "PASS",
            "An enable secret is configured. Its strength is not assessed.",
        )

    if any(line.startswith("enable password ") for line in lines):
        return result(
            "ENABLE_SECRET",
            "FAIL",
            "An enable password is configured without a detected enable secret.",
        )

    return result(
        "ENABLE_SECRET",
        "MANUAL_REVIEW",
        "No enable secret was detected. Confirm the privileged EXEC access policy.",
    )



def load_device_evidence(device: str) -> dict | None:
    """Load manually recorded evidence for a device."""

    evidence_path = ROOT / "audit" / "evidence" / f"{device}.json"

    if not evidence_path.is_file():
        return None

    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if evidence.get("device") != device:
        return None

    if evidence.get("evidence_type") != "manual_live_verification":
        return None

    return evidence


def load_device_role(device: str) -> str | None:
    """Read the logical device role from the local Network Intent."""
    intent_path = ROOT / "intent" / "network_intent.json"
    if not intent_path.is_file():
        return None
    try:
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    for item in intent.get("devices", []):
        if isinstance(item, dict) and item.get("id") == device:
            role = item.get("role")
            return role.strip().upper() if isinstance(role, str) and role.strip() else None
    return None


def audit_management_vlan(
    config: dict,
    device: str,
    evidence: dict | None,
    policy: dict | None = None,
    device_role: str | None = None,
) -> dict:
    audit_policy = policy or {}
    applicable_roles = {
        str(role).strip().upper()
        for role in audit_policy.get(
            "management_vlan_applicable_roles",
            ["DISTRIBUTION_SWITCH", "ACCESS_SWITCH"],
        )
        if str(role).strip()
    }
    if not device_role:
        return result(
            "MANAGEMENT_VLAN",
            "MANUAL_REVIEW",
            "Device role is unavailable in Network Intent; cannot determine whether an SVI is required.",
        )
    if device_role.strip().upper() not in applicable_roles:
        return result(
            "MANAGEMENT_VLAN",
            "NOT_APPLICABLE",
            f"Device role {device_role} does not use the switch management-SVI check.",
        )

    vlan_id = int(audit_policy.get("management_vlan", EXPECTED_MGMT_VLAN))
    svi = None

    for name, commands in config["sections"].items():
        if re.fullmatch(
            rf"interface\s+Vlan\s*{vlan_id}",
            name,
            re.IGNORECASE,
        ):
            svi = commands
            break

    if svi is None:
        return result(
            "MANAGEMENT_VLAN",
            "FAIL",
            f"Interface Vlan{vlan_id} was not found.",
        )

    ip_match = None

    for command in svi:
        match = re.match(
            r"ip address\s+(\d{1,3}(?:\.\d{1,3}){3})\s+",
            command,
            re.IGNORECASE,
        )
        if match:
            ip_match = match.group(1)
            break

    if ip_match is None:
        return result(
            "MANAGEMENT_VLAN",
            "FAIL",
            f"Interface Vlan{vlan_id} has no explicit IPv4 address.",
        )

    vlan_declared = any(
        re.fullmatch(
            rf"vlan\s+{vlan_id}",
            line,
            re.IGNORECASE,
        )
        for line in config["global"]
    )

    if vlan_declared:
        return result(
            "MANAGEMENT_VLAN",
            "PASS",
            f"VLAN {vlan_id} and its management SVI are configured.",
        )

    if evidence is not None:
        observations = {
            item.get("rule"): item
            for item in evidence.get("observations", [])
            if isinstance(item, dict)
        }

        vlan_evidence = observations.get("MANAGEMENT_VLAN")
        svi_evidence = observations.get("MANAGEMENT_SVI")

        matching_ip = evidence.get("management_ip") == ip_match

        both_pass = (
            vlan_evidence is not None
            and svi_evidence is not None
            and vlan_evidence.get("status") == "PASS"
            and svi_evidence.get("status") == "PASS"
        )

        if matching_ip and both_pass:
            return result(
                "MANAGEMENT_VLAN",
                "PASS",
                (
                    f"Recorded manual verification on "
                    f"{evidence.get('observed_on', 'unknown date')} "
                    f"confirms VLAN {vlan_id} active and SVI up/up. "
                    f"IP {ip_match} matches the configuration. "
                    "This is historical evidence, not a current live query."
                ),
            )

        return result(
            "MANAGEMENT_VLAN",
            "MANUAL_REVIEW",
            "Evidence is incomplete or the management IP does not match.",
        )

    return result(
        "MANAGEMENT_VLAN",
        "MANUAL_REVIEW",
        f"SVI Vlan{vlan_id} exists, but VLAN database status is not confirmed.",
    )

def parse_vlan_list(value: str) -> set[int] | None:
    """Parse a simple Cisco VLAN list, e.g. 10,20,99 or 10-12,99."""

    vlans = set()

    if not value or value.lower() in {"all", "none", "except"}:
        return None

    try:
        for item in value.split(","):
            item = item.strip()

            if "-" in item:
                first, last = item.split("-", 1)
                start = int(first)
                end = int(last)

                if start > end:
                    return None

                vlans.update(range(start, end + 1))
            else:
                vlans.add(int(item))

        return vlans

    except ValueError:
        return None


def audit_trunks(config: dict, policy: dict | None = None) -> dict:
    expected_vlans = set((policy or {}).get("trunk_allowed_vlans", EXPECTED_TRUNK_VLANS))
    trunks = []

    for interface, commands in config["sections"].items():
        lower = [command.lower() for command in commands]

        if "switchport mode trunk" not in lower:
            continue

        allowed_commands = [
            command
            for command in commands
            if command.lower().startswith("switchport trunk allowed vlan ")
        ]

        if not allowed_commands:
            return result(
                "TRUNK_VLAN_RESTRICTION",
                "FAIL",
                f"{interface}: no explicit allowed VLAN list; default VLAN allowance requires review.",
            )

        # Start from the first non-"add" command, then apply "add" commands.
        allowed = set()
        has_base = False

        for command in allowed_commands:
            value = command.split("vlan", 1)[1].strip()
            lower_value = value.lower()

            if lower_value.startswith("add "):
                parsed = parse_vlan_list(value[4:])
                if parsed is None:
                    return result(
                        "TRUNK_VLAN_RESTRICTION",
                        "MANUAL_REVIEW",
                        f"{interface}: could not parse an additive VLAN list.",
                    )
                allowed.update(parsed)

            elif lower_value.startswith("remove "):
                parsed = parse_vlan_list(value[7:])
                if parsed is None:
                    return result(
                        "TRUNK_VLAN_RESTRICTION",
                        "MANUAL_REVIEW",
                        f"{interface}: could not parse a VLAN removal list.",
                    )
                allowed.difference_update(parsed)

            else:
                parsed = parse_vlan_list(value)
                if parsed is None:
                    return result(
                        "TRUNK_VLAN_RESTRICTION",
                        "FAIL",
                        f"{interface}: allowed VLAN list is unrestricted or unsupported.",
                    )
                allowed = parsed
                has_base = True

        if not has_base:
            return result(
                "TRUNK_VLAN_RESTRICTION",
                "MANUAL_REVIEW",
                f"{interface}: only additive VLAN commands were found; verify the effective allowed list.",
            )

        if allowed != expected_vlans:
            return result(
                "TRUNK_VLAN_RESTRICTION",
                "FAIL",
                f"{interface}: configured VLAN set {sorted(allowed)} differs from expected {sorted(expected_vlans)}.",
            )

        trunks.append(interface)

    if not trunks:
        return result(
            "TRUNK_VLAN_RESTRICTION",
            "NOT_APPLICABLE",
            "No switchport mode trunk interfaces were found.",
        )

    return result(
        "TRUNK_VLAN_RESTRICTION",
        "PASS",
        f"Trunk interfaces {', '.join(trunks)} explicitly allow only VLANs {sorted(expected_vlans)}.",
    )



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
        r"%?\\s*SNMP agent not enabled\\b",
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


def audit_device(path: Path, snmp_evidence_dir: Path | None = None, policy: dict | None = None) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    config = parse_ios_config(text)
    evidence = load_device_evidence(path.stem)
    snmp_user_output = load_snmp_user_output(path.stem, snmp_evidence_dir)
    device_role = load_device_role(path.stem)

    results = [
        audit_ssh_version(config),
        *audit_vty(config, policy),
        audit_line_authentication(config, "con"),
        audit_line_authentication(config, "aux"),
        audit_local_users(config, policy),
        audit_aaa_configuration(config),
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

    for config_file in files:
        try:
            report = audit_device(config_file, args.snmp_user_output_dir.resolve(), audit_policy)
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
