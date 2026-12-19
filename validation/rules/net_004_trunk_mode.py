from hashlib import sha256
import re

from validation.parsers.ios import get_interface_section


RULE_ID = "NET-004"


def validate_net_004(
    parsed_config,
    interface_intent,
    config_text,
    source,
):
    device = interface_intent.get("device")
    interface = interface_intent.get("name")
    expected = interface_intent.get("mode")

    evidence = {
        "source": str(source),
        "sha256": sha256(config_text.encode()).hexdigest(),
    }

    def report(status, observed, detail):
        return {
            "rule": RULE_ID,
            "status": status,
            "device": device,
            "interface": interface,
            "expected_mode": expected,
            "observed_mode": observed,
            "detail": detail,
            "evidence": evidence,
        }

    if expected != "TRUNK":
        return report(
            "NOT_APPLICABLE",
            None,
            "Interface is not intended to operate as a trunk.",
        )

    commands = get_interface_section(parsed_config, interface)

    if commands is None:
        return report(
            "UNKNOWN",
            None,
            "Interface section not found in saved configuration.",
        )

    mode_commands = []

    for command in commands:
        match = re.fullmatch(
            r"switchport\s+mode\s+(\S+)",
            command.strip(),
            re.IGNORECASE,
        )

        if match:
            mode_commands.append(match.group(1).upper())

    if len(set(mode_commands)) > 1:
        return report(
            "MANUAL_REVIEW",
            mode_commands,
            "Conflicting switchport mode commands were found.",
        )

    if len(mode_commands) == 0:
        return report(
            "FAIL",
            "UNSPECIFIED",
            "Explicit switchport mode trunk is absent. "
            "Operational trunk state cannot be established "
            "from this saved configuration.",
        )

    observed = mode_commands[0]

    if observed == "TRUNK":
        return report(
            "PASS",
            observed,
            "Explicit trunk mode matches Network Intent.",
        )

    return report(
        "FAIL",
        observed,
        f"Configured switchport mode is {observed}, not TRUNK.",
    )
