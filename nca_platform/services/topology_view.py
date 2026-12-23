import json
from pathlib import Path

from nca_platform.services.gns3_service import get_project_topology
from nca_platform.services.topology_reconciliation import (
    load_link_reconciliation,
)
from nca_platform.services.configuration import load_configuration_inventory

ROOT = Path(__file__).resolve().parents[2]
INTENT = ROOT / "intent/network_intent.json"
MAPPING = ROOT / "nca_platform/config/device_mapping.local.json"


def load_topology_view():
    intent = json.loads(INTENT.read_text())
    mapping = json.loads(MAPPING.read_text())

    topology = get_project_topology(mapping["gns3_project"]["id"])
    reconciliation = load_link_reconciliation(topology=topology)

    mapped = {
        item["gns3_node_name"]: item
        for item in mapping["devices"]
    }
    unmanaged = {
        item["gns3_node_name"]: item
        for item in mapping.get("unmanaged_nodes", [])
    }
    expected_devices = {
        item["id"]: item for item in intent.get("devices", [])
    }
    configuration = load_configuration_inventory()
    backups_by_device = {
        item["device_id"]: item
        for item in configuration.get("devices", [])
    }
    server = intent.get("management_server", {})

    interface_data = {}

    for item in intent.get("interfaces", []):
        device = item["device"]
        name = item["name"]
        base, dot, suffix = name.partition(".")

        alias = mapping.get("interface_aliases", {}).get(
            device, {}
        ).get(base, base)

        # Physical and logical IOS interfaces share their GNS3 parent port.
        port_name = alias

        interface_data.setdefault((device, port_name), []).append({
            "name": name,
            "role": item.get("role"),
            "mode": item.get("mode"),
            "access_vlan": item.get("access_vlan"),
            "allowed_vlans": item.get("allowed_vlans"),
            "native_vlan": item.get("native_vlan"),
        })

    nodes = []

    for node in topology.get("nodes", []):
        name = node["name"]
        identity = mapped.get(name)
        endpoint = unmanaged.get(name)

        device_id = identity["intent_id"] if identity else None
        expected = expected_devices.get(device_id, {})

        if identity:
            kind = identity["kind"]
        elif endpoint:
            kind = endpoint["kind"]
        else:
            kind = "unmapped"

        ports = []

        for port in node.get("ports", []):
            short_name = port["short_name"]

            ports.append({
                "name": short_name,
                "connected_in_gns3": bool(port.get("connected")),
                "link_id": port.get("link_id"),
                "intent_interfaces": interface_data.get(
                    (device_id, short_name), []
                ) if device_id else [],
            })

        management_ip = expected.get("management_ip")
        if device_id == server.get("id"):
            management_ip = server.get("management_ip")

        backup = backups_by_device.get(device_id, {})
        nodes.append({
            "id": device_id or name,
            "name": name,
            "intent_id": device_id,
            "kind": kind,
            "role": expected.get("role") or (
                server.get("role") if device_id == server.get("id")
                else None
            ),
            "vendor": expected.get("vendor"),
            "platform": expected.get("platform") or node.get("node_type"),
            "management_ip": management_ip,
            "backup_status": backup.get("backup_status", "NOT_APPLICABLE"),
            "backup_freshness": backup.get("freshness", {}).get("status", "UNKNOWN"),
            "backup_version_count": backup.get("version_count", 0),
            "gns3_runtime": node.get("status", "unknown").upper(),
            "ports": ports,
        })

    classifications = {}

    for item in reconciliation["expected_links"]:
        if item.get("gns3_link"):
            classifications[item["gns3_link"]["id"]] = "MATCHED"

    for item in reconciliation["discovered_only_links"]:
        classifications[item["link_id"]] = "DISCOVERED_ONLY"

    links = []

    for link in topology.get("links", []):
        endpoints = link["endpoints"]

        links.append({
            "id": link["id"],
            "endpoint_a": {
                "node": endpoints[0]["node_name"],
                "interface": endpoints[0]["interface"],
            },
            "endpoint_b": {
                "node": endpoints[1]["node_name"],
                "interface": endpoints[1]["interface"],
            },
            "classification": classifications.get(
                link["id"], "UNCLASSIFIED"
            ),
            "gns3_state": link.get("state", "UNKNOWN"),
            "suspended": link.get("suspended"),
        })

    all_ports = [p for n in nodes for p in n["ports"]]

    return {
        "schema_version": "1.0",
        "project": mapping["gns3_project"]["name"],
        "discovered_at": topology.get("discovered_at"),
        "view": "RECONCILED_TOPOLOGY",
        "source": "GNS3_API + NETWORK_INTENT + DEVICE_MAPPING",
        "operational_state_verified": False,
        "summary": {
            "nodes": len(nodes),
            "started_nodes": sum(
                n["gns3_runtime"] == "STARTED" for n in nodes
            ),
            "stopped_nodes": sum(
                n["gns3_runtime"] == "STOPPED" for n in nodes
            ),
            "ports": len(all_ports),
            "linked_ports": sum(
                p["connected_in_gns3"] for p in all_ports
            ),
            "links": len(links),
            **reconciliation["summary"],
        },
        "nodes": nodes,
        "links": links,
        "expected_links": reconciliation["expected_links"],
        "warnings": topology.get("warnings", []),
    }
