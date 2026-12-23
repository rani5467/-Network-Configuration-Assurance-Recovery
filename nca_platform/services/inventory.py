import json
from datetime import datetime, timezone
from pathlib import Path

from nca_platform.services.configuration import (
    load_configuration_inventory,
)
from nca_platform.services.dashboard import load_latest_report
from nca_platform.services.topology_view import load_topology_view


ROOT = Path(__file__).resolve().parents[2]
INTENT_FILE = ROOT / "intent" / "network_intent.json"
MAPPING_FILE = ROOT / "nca_platform" / "config" / "device_mapping.local.json"

SAFE_RESULT_FIELDS = (
    "rule",
    "status",
    "device",
    "interface",
    "detail",
    "expected_mode",
    "observed_mode",
    "expected_vlans",
    "observed_vlans",
    "expected_native_vlan",
    "observed_native_vlan",
    "configuration_mode",
)


def load_inventory_data(topology=None):
    intent = json.loads(INTENT_FILE.read_text(encoding="utf-8"))
    mapping = json.loads(MAPPING_FILE.read_text(encoding="utf-8"))

    if topology is None:
        topology = load_topology_view()

    nodes = {
        node.get("intent_id"): node
        for node in topology.get("nodes", [])
        if node.get("intent_id")
    }

    try:
        report_path, report = load_latest_report()
    except (OSError, ValueError):
        report_path, report = None, None

    configuration_inventory = load_configuration_inventory()
    backups_by_device = {
        item["device_id"]: item
        for item in configuration_inventory["devices"]
    }

    results = report.get("results", []) if report else []
    devices = []

    for identity in mapping["devices"]:
        device_id = identity["intent_id"]
        gns3_name = identity.get("gns3_node_name", device_id)
        node = nodes.get(device_id, {})

        expected = next(
            (
                item for item in intent.get("devices", [])
                if item.get("id") == device_id
            ),
            None,
        )

        if device_id == intent.get("management_server", {}).get("id"):
            expected = intent["management_server"]

        device_results = [
            result for result in results
            if result.get("device") == device_id
        ]

        counts = {
            status: sum(result.get("status") == status for result in device_results)
            for status in (
                "PASS", "FAIL", "MANUAL_REVIEW",
                "UNKNOWN", "UNSUPPORTED", "NOT_APPLICABLE"
            )
        }

        if not device_results:
            audit_status = "NOT_AUDITED"
        elif counts["FAIL"]:
            audit_status = "ATTENTION_REQUIRED"
        elif any(counts[s] for s in ("MANUAL_REVIEW", "UNKNOWN", "UNSUPPORTED")):
            audit_status = "REVIEW_REQUIRED"
        else:
            audit_status = "PASS_WITHIN_SCOPE"

        backup_info = backups_by_device.get(device_id)
        if backup_info is None:
            backup = {"status": "NOT_APPLICABLE"}
            inventory_hostname = None
        else:
            backup = {
                "status": backup_info["backup_status"],
                "freshness": backup_info["freshness"],
                "last_success_at": backup_info.get("last_success_at"),
                "last_change_at": backup_info.get("last_change_at"),
                "version_count": backup_info.get("version_count", 0),
                "snmp_evidence": backup_info.get("snmp_evidence", "UNKNOWN"),
            }
            inventory_hostname = backup_info["inventory_hostname"]

        safe_results = [
            {key: result[key] for key in SAFE_RESULT_FIELDS if key in result}
            for result in device_results
        ]

        ports = node.get("ports", [])
        linked_ports = sum(bool(port.get("connected_in_gns3")) for port in ports)

        connected_links = [
            link for link in topology.get("links", [])
            if (
                link.get("endpoint_a", {}).get("node") == gns3_name
                or link.get("endpoint_b", {}).get("node") == gns3_name
            )
        ]

        devices.append({
            "id": device_id,
            "name": device_id,
            "gns3_name": gns3_name,
            "kind": identity["kind"],
            "role": expected.get("role") if expected else None,
            "vendor": expected.get("vendor") if expected else None,
            "platform": expected.get("platform") if expected else node.get("platform"),
            "management_ip": expected.get("management_ip") if expected else None,
            "gns3": {
                "status": node.get("gns3_runtime", "NOT_DISCOVERED"),
                "discovered": bool(node),
                "port_count": len(ports),
                "linked_ports": linked_ports,
            },
            "configuration": {
                "inventory_hostname": inventory_hostname,
                "backup": backup,
            },
            "assurance": {
                "status": audit_status,
                "checks": len(device_results),
                "counts": counts,
                "results": safe_results,
            },
            "ports": ports,
            "links": connected_links,
        })

    summary = {
        "total_devices": len(devices),
        "network_devices": sum(d["kind"] == "managed_network_device" for d in devices),
        "infrastructure_servers": sum(d["kind"] == "management_server" for d in devices),
        "discovered_devices": sum(d["gns3"]["discovered"] for d in devices),
        "backups_available": configuration_inventory["summary"]["backups_available"],
        "backups_missing": configuration_inventory["summary"]["backups_missing"],
        "backups_stale": configuration_inventory["summary"]["backups_stale"],
        "devices_requiring_attention": sum(
            d["assurance"]["status"] == "ATTENTION_REQUIRED" for d in devices
        ),
    }

    return {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "intent": "NETWORK_INTENT",
            "discovery": topology.get("source"),
            "configuration": "ANSIBLE_LOCAL_GIT",
            "configuration_revision": configuration_inventory.get("repository_revision"),
            "validation_report": report_path.name if report_path else None,
            "validation_generated_at": report.get("generated_at") if report else None,
        },
        "summary": summary,
        "devices": devices,
    }


def get_device_details(device_id):
    inventory = load_inventory_data()

    for device in inventory["devices"]:
        if device["id"] == device_id:
            return {
                "generated_at": inventory["generated_at"],
                "device": device,
                "sources": inventory["sources"],
            }

    return None
