"""Management SVI and Layer-2 trunk configuration checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

from audit.common import EXPECTED_MGMT_VLAN, EXPECTED_TRUNK_VLANS, ROOT, result
from network.ios_parser import parse_vlan_list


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


def load_device_roles() -> dict[str, str]:
    """Load and normalize all device roles from Network Intent once per audit run."""
    intent_path = ROOT / "intent" / "network_intent.json"
    if not intent_path.is_file():
        return {}
    try:
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    devices = intent.get("devices", [])
    if not isinstance(devices, list):
        return {}

    roles = {}
    for item in devices:
        if not isinstance(item, dict):
            continue
        device_id = item.get("id")
        role = item.get("role")
        if (
            isinstance(device_id, str)
            and device_id
            and isinstance(role, str)
            and role.strip()
        ):
            roles[device_id] = role.strip().upper()
    return roles


def load_device_role(
    device: str,
    device_roles: dict[str, str] | None = None,
) -> str | None:
    """Read one device role, optionally from an already-loaded Intent mapping."""
    roles = device_roles if device_roles is not None else load_device_roles()
    return roles.get(device)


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

