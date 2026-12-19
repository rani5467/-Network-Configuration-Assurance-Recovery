from hashlib import sha256
import re

from validation.parsers.ios import get_interface_section


RULE_ID = "NET-006"
NATIVE_DEFAULT = 1


def validate_net_006(
    parsed_config,
    interface_intent,
    config_text,
    source,
):
    device = interface_intent.get("device")
    interface = interface_intent.get("name")
    expected = interface_intent.get("native_vlan")

    evidence = {
        "source": str(source),
        "sha256": sha256(config_text.encode()).hexdigest(),
    }

    def report(status, observed, mode, detail):
        return {
            "rule": RULE_ID,
            "status": status,
            "device": device,
            "interface": interface,
            "expected_native_vlan": expected,
            "observed_native_vlan": observed,
            "configuration_mode": mode,
            "detail": detail,
            "evidence": evidence,
        }

    if interface_intent.get("mode") != "TRUNK":
        return report(
            "NOT_APPLICABLE",
            None,
            None,
            "Interface is not intended to operate as a trunk.",
        )

    if type(expected) is not int or not 1 <= expected <= 4094:
        return report(
            "UNKNOWN",
            None,
            None,
            "Invalid native_vlan value in Network Intent.",
        )

    commands = get_interface_section(parsed_config, interface)

    if commands is None:
        return report(
            "UNKNOWN",
            None,
            None,
            "Interface section not found in saved configuration.",
        )

    trunk_mode = any(
        command.strip().casefold() == "switchport mode trunk"
        for command in commands
    )

    native_prefix = "switchport trunk native vlan"
    native_commands = [
        command.strip()
        for command in commands
        if command.strip().casefold().startswith(native_prefix)
    ]

    if len(native_commands) > 1:
        return report(
            "MANUAL_REVIEW",
            None,
            "MULTIPLE_COMMANDS",
            "Multiple native VLAN commands require manual interpretation.",
        )

    if not native_commands:
        if not trunk_mode:
            return report(
                "MANUAL_REVIEW",
                None,
                "NOT_ESTABLISHED",
                "Native VLAN default cannot be evaluated reliably because "
                "explicit trunk mode is absent.",
            )

        observed = NATIVE_DEFAULT

        if observed == expected:
            return report(
                "PASS",
                observed,
                "IMPLICIT_DEFAULT",
                "Native VLAN is the IOS default VLAN 1 and matches Intent.",
            )

        return report(
            "FAIL",
            observed,
            "IMPLICIT_DEFAULT",
            "No explicit native VLAN command exists. "
            "The default native VLAN 1 differs from Network Intent.",
        )

    match = re.fullmatch(
        r"switchport\s+trunk\s+native\s+vlan\s+(\d+)",
        native_commands[0],
        re.IGNORECASE,
    )

    if not match:
        return report(
            "MANUAL_REVIEW",
            None,
            "UNPARSED",
            f"Native VLAN command cannot be parsed: {native_commands[0]}",
        )

    observed = int(match.group(1))

    if not 1 <= observed <= 4094:
        return report(
            "MANUAL_REVIEW",
            observed,
            "INVALID_VALUE",
            "Configured native VLAN is outside the valid VLAN ID range.",
        )

    if observed != expected:
        return report(
            "FAIL",
            observed,
            "EXPLICIT",
            "Configured native VLAN does not match Network Intent.",
        )

    return report(
        "PASS",
        observed,
        "EXPLICIT",
        "Configured native VLAN matches Network Intent.",
    )
