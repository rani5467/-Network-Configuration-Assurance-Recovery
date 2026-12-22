import json
from datetime import datetime, timezone
from pathlib import Path

from nca_platform.services.gns3_service import get_project_topology


ROOT = Path(__file__).resolve().parents[2]
INTENT_FILE = ROOT / "intent" / "network_intent.json"
MAPPING_FILE = (
    ROOT / "nca_platform" / "config" / "device_mapping.local.json"
)


def edge_key(endpoint_a, endpoint_b):
    return tuple(sorted((tuple(endpoint_a), tuple(endpoint_b))))


def normalize_intent_endpoint(value, device_map, aliases):
    if ":" not in value:
        raise ValueError(f"Invalid intent endpoint: {value}")

    device_id, interface = value.split(":", 1)

    if device_id not in device_map:
        raise ValueError(f"No GNS3 mapping for device: {device_id}")

    gns3_name = device_map[device_id]
    gns3_interface = aliases.get(device_id, {}).get(
        interface, interface
    )

    return gns3_name, gns3_interface


def build_link_reconciliation(intent, mapping, topology):
    device_map = {
        item["intent_id"]: item["gns3_node_name"]
        for item in mapping["devices"]
    }
    aliases = mapping.get("interface_aliases", {})

    discovered_index = {}
    warnings = []

    for link in topology.get("links", []):
        endpoints = link.get("endpoints", [])

        if len(endpoints) != 2:
            warnings.append(
                f"GNS3 link {link.get('id')} has invalid endpoints"
            )
            continue

        a = (endpoints[0]["node_name"], endpoints[0]["interface"])
        b = (endpoints[1]["node_name"], endpoints[1]["interface"])

        key = edge_key(a, b)
        discovered_index.setdefault(key, []).append(link)

    expected_links = []
    expected_keys = set()

    for item in intent.get("links", []):
        a = normalize_intent_endpoint(
            item["endpoint_a"], device_map, aliases
        )
        b = normalize_intent_endpoint(
            item["endpoint_b"], device_map, aliases
        )
        key = edge_key(a, b)

        if key in expected_keys:
            warnings.append(
                f"Duplicate expected link: {item.get('id')}"
            )
        expected_keys.add(key)

        candidates = discovered_index.get(key, [])
        discovered = candidates[0] if candidates else None

        expected_links.append({
            "intent_link_id": item.get("id"),
            "endpoint_a": item["endpoint_a"],
            "endpoint_b": item["endpoint_b"],
            "status": "MATCHED" if discovered else "MISSING",
            "gns3_link": {
                "id": discovered.get("id"),
                "state": discovered.get("state", "UNKNOWN"),
                "suspended": discovered.get("suspended")
            } if discovered else None
        })

    discovered_only = []

    for key, candidates in discovered_index.items():
        if key in expected_keys:
            continue

        for link in candidates:
            endpoints = link["endpoints"]
            discovered_only.append({
                "link_id": link.get("id"),
                "endpoint_a": {
                    "node": endpoints[0]["node_name"],
                    "interface": endpoints[0]["interface"]
                },
                "endpoint_b": {
                    "node": endpoints[1]["node_name"],
                    "interface": endpoints[1]["interface"]
                },
                "status": "DISCOVERED_ONLY",
                "gns3_state": link.get("state", "UNKNOWN"),
                "suspended": link.get("suspended")
            })

    matched = sum(
        item["status"] == "MATCHED" for item in expected_links
    )
    missing = sum(
        item["status"] == "MISSING" for item in expected_links
    )

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": mapping["gns3_project"]["name"],
        "sources": {
            "expected": "NETWORK_INTENT",
            "discovered": "GNS3_API"
        },
        "summary": {
            "expected_links": len(expected_links),
            "discovered_links": sum(
                len(items) for items in discovered_index.values()
            ),
            "matched": matched,
            "missing": missing,
            "discovered_only": len(discovered_only)
        },
        "expected_links": expected_links,
        "discovered_only_links": discovered_only,
        "warnings": warnings,
        "operational_state_verified": False
    }


def load_link_reconciliation(topology=None):
    if not INTENT_FILE.exists():
        raise FileNotFoundError(f"Intent file not found: {INTENT_FILE}")

    if not MAPPING_FILE.exists():
        raise FileNotFoundError(
            f"Local device mapping not found: {MAPPING_FILE}"
        )

    intent = json.loads(INTENT_FILE.read_text())
    mapping = json.loads(MAPPING_FILE.read_text())

    if topology is None:
        project_id = mapping["gns3_project"]["id"]
        topology = get_project_topology(project_id)

    return build_link_reconciliation(intent, mapping, topology)
