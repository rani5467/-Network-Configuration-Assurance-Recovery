from audit.security_audit import parse_vlan_list


def get_interface_section(parsed_config, interface_name):
    expected = f"interface {interface_name}".casefold()

    for name, commands in parsed_config.get("sections", {}).items():
        if name.casefold() == expected:
            return list(commands)

    return None


def get_trunk_settings(commands):
    explicit_trunk = any(
        line.strip().casefold() == "switchport mode trunk"
        for line in commands
    )

    allowed = []
    prefix = "switchport trunk allowed vlan "

    for line in commands:
        line = line.strip()

        if line.casefold().startswith(prefix):
            raw = line[len(prefix):].strip()
            allowed.append({
                "raw": raw,
                "parsed_vlans": parse_vlan_list(raw),
            })

    return {
        "explicit_trunk": explicit_trunk,
        "allowed_vlan_commands": allowed,
    }
