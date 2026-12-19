from hashlib import sha256

from validation.parsers.ios import (
    get_interface_section,
    get_trunk_settings,
)


RULE_ID = "NET-005"


def validate_net_005(
    parsed_config,
    interface_intent,
    config_text,
    source,
):
    device = interface_intent.get("device")
    interface = interface_intent.get("name")
    expected = interface_intent.get("allowed_vlans", [])

    evidence = {
        "source": str(source),
        "sha256": sha256(config_text.encode()).hexdigest(),
    }

    def report(status, detail, observed=None,
               missing=None, unexpected=None):
        return {
            "rule": RULE_ID,
            "status": status,
            "device": device,
            "interface": interface,
            "expected_vlans": sorted(expected),
            "observed_vlans": observed,
            "missing_vlans": missing or [],
            "unexpected_vlans": unexpected or [],
            "detail": detail,
            "evidence": evidence,
        }

    if interface_intent.get("mode") != "TRUNK":
        return report("NOT_APPLICABLE", "Interface is not intended as a trunk.")

    if not isinstance(expected, list) or not all(
        isinstance(vlan, int) and 1 <= vlan <= 4094
        for vlan in expected
    ):
        return report("UNKNOWN", "Invalid VLAN list in Network Intent.")

    commands = get_interface_section(parsed_config, interface)

    if commands is None:
        return report("UNKNOWN", "Interface section not found in saved configuration.")

    settings = get_trunk_settings(commands)

    # Trunk mode is validated separately by NET-004.
    # NET-005 evaluates allowed VLANs independently.

    allowed_commands = settings["allowed_vlan_commands"]

    if len(allowed_commands) > 1:
        return report("MANUAL_REVIEW", "Multiple allowed-VLAN commands require manual interpretation.")

    if not allowed_commands:
        return report(
            "FAIL",
            "No explicit allowed-VLAN restriction is configured. If this interface operates as a trunk, the IOS default permits VLANs 1-4094; operational trunk state is not established by this saved configuration.",
            observed={"mode": "IMPLICIT_DEFAULT_IF_TRUNK", "range": [1, 4094]},
            unexpected=["ALL_OUTSIDE_INTENT"],
        )

    raw = allowed_commands[0]["raw"].strip().casefold()

    if raw == "all":
        return report(
            "FAIL",
            "Allowed-VLAN command explicitly permits all VLANs, exceeding the intended list if the interface operates as a trunk.",
            observed={"mode": "ALL", "range": [1, 4094]},
            unexpected=["ALL_OUTSIDE_INTENT"],
        )

    if raw == "none":
        actual = set()
    else:
        actual = allowed_commands[0]["parsed_vlans"]

    if actual is None:
        return report(
            "MANUAL_REVIEW",
            f"Unsupported or unparsed allowed-VLAN syntax: {raw}",
        )

    expected_set = set(expected)
    missing = sorted(expected_set - actual)
    unexpected = sorted(actual - expected_set)

    if missing or unexpected:
        return report(
            "FAIL",
            "Configured allowed VLANs do not exactly match Network Intent.",
            observed=sorted(actual),
            missing=missing,
            unexpected=unexpected,
        )

    return report(
        "PASS",
        "Configured allowed VLANs exactly match Network Intent.",
        observed=sorted(actual),
    )
