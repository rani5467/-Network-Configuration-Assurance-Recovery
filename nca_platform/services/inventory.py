import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from nca_platform.services.dashboard import load_latest_report
from nca_platform.services.topology_view import load_topology_view
from validation.sources.oxidized_git import OxidizedGitSource


ROOT = Path(__file__).resolve().parents[2]
INTENT_FILE = ROOT / "intent/network_intent.json"
MAPPING_FILE = ROOT / "nca_platform/config/device_mapping.local.json"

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
    intent = json.loads(INTENT_FILE.read_text())
    mapping = json.loads(MAPPING_FILE.read_text())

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

    results = report.get("results", []) if report else []
    revision = None
    oxidized_devices = set()
    oxidized_changes = {}
    oxidized_state = "AVAILABLE"

    try:
        source = OxidizedGitSource()
        revision = source.head()
        oxidized_devices = set(source.list_devices(revision))

        for device in mapping["devices"]:
            name = device.get("oxidized_node_name")
            if name and name in oxidized_devices:
                try:
                    oxidized_changes[name] = source.latest_change(
                        name, revision
                    )
                except (RuntimeError, subprocess.SubprocessError):
                    oxidized_changes[name] = None

    except (OSError, RuntimeError, subprocess.SubprocessError):
        oxidized_state = "UNAVAILABLE"

    devices = []

    for identity in mapping["devices"]:
        device_id = identity["intent_id"]
        gns3_name = identity["gns3_node_name"]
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
            status: sum(
                result.get("status") == status
                for result in device_results
            )
            for status in (
                "PASS", "FAIL", "MANUAL_REVIEW",
                "UNKNOWN", "UNSUPPORTED", "NOT_APPLICABLE"
            )
        }

        if not device_results:
            audit_status = "NOT_AUDITED"
        elif counts["FAIL"]:
            audit_status = "ATTENTION_REQUIRED"
        elif any(counts[s] for s in (
            "MANUAL_REVIEW", "UNKNOWN", "UNSUPPORTED"
        )):
            audit_status = "REVIEW_REQUIRED"
        else:
            audit_status = "PASS_WITHIN_SCOPE"

        oxidized_name = identity.get("oxidized_node_name")

        if not oxidized_name:
            backup = {"status": "NOT_APPLICABLE"}
        elif oxidized_state == "UNAVAILABLE":
            backup = {"status": "UNKNOWN"}
        elif oxidized_name not in oxidized_devices:
            backup = {"status": "MISSING"}
        elif oxidized_changes.get(oxidized_name) is None:
            backup = {"status": "UNKNOWN"}
        else:
            backup = {
                "status": "AVAILABLE",
                "revision": revision,
                "latest_change": oxidized_changes[oxidized_name],
            }

        safe_results = [
            {key: result[key] for key in SAFE_RESULT_FIELDS if key in result}
            for result in device_results
        ]

        ports = node.get("ports", [])
        linked_ports = sum(
            bool(port.get("connected_in_gns3"))
            for port in ports
        )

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
                "oxidized_node": oxidized_name,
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
        "network_devices": sum(
            d["kind"] == "managed_network_device" for d in devices
        ),
        "infrastructure_servers": sum(
            d["kind"] == "management_server" for d in devices
        ),
        "discovered_devices": sum(d["gns3"]["discovered"] for d in devices),
        "backups_available": sum(
            d["configuration"]["backup"]["status"] == "AVAILABLE"
            for d in devices
        ),
        "devices_requiring_attention": sum(
            d["assurance"]["status"] == "ATTENTION_REQUIRED"
            for d in devices
        ),
    }

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "intent": "NETWORK_INTENT",
            "discovery": topology.get("source"),
            "configuration": "OXIDIZED_GIT",
            "oxidized_revision": revision,
            "validation_report": report_path.name if report_path else None,
            "validation_generated_at": (
                report.get("generated_at") if report else None
            ),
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
