"""Shared Cisco IOS configuration parsing helpers."""

from __future__ import annotations

import re


def parse_ios_config(text: str) -> dict:
    """Split an IOS running-config into global commands and named sections."""
    global_lines: list[str] = []
    sections: dict[str, list[str]] = {}
    current_section: str | None = None

    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue

        stripped = raw_line.strip()
        if stripped.startswith("!"):
            current_section = None
            continue

        if raw_line[0].isspace():
            if current_section is not None:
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
    return {"global": global_lines, "sections": sections, "all": all_lines}


def parse_vlan_list(value: str) -> set[int] | None:
    """Parse IOS VLAN lists and ranges; return None for unsupported input."""
    if not isinstance(value, str):
        return None

    normalized = value.strip().casefold()
    if not normalized or normalized in {"all", "none", "except"}:
        return None

    vlans: set[int] = set()
    try:
        for item in normalized.split(","):
            item = item.strip()
            if not item:
                return None
            if "-" in item:
                first_text, last_text = item.split("-", 1)
                first, last = int(first_text.strip()), int(last_text.strip())
                if not 1 <= first <= last <= 4094:
                    return None
                vlans.update(range(first, last + 1))
            else:
                vlan = int(item)
                if not 1 <= vlan <= 4094:
                    return None
                vlans.add(vlan)
    except ValueError:
        return None

    return vlans
