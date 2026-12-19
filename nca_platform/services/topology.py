import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INTENT_FILE = ROOT / "intent" / "network_intent.json"


def load_topology():
    intent = json.loads(INTENT_FILE.read_text())

    nodes = {}

    for device in intent["devices"]:
        nodes[device["id"]] = {
            "id": device["id"],
            "vendor": device.get("vendor"),
            "platform": device.get("platform"),
            "role": device.get("role"),
            "management_ip": device.get("management_ip"),
            "management_interface": device.get("management_interface"),
            "interfaces": [],
        }

    server = intent.get("management_server")

    if server:
        nodes[server["id"]] = {
            "id": server["id"],
            "vendor": "Infrastructure",
            "platform": server.get("os"),
            "role": server.get("role"),
            "management_ip": server.get("management_ip"),
            "management_interface": server.get("interface"),
            "interfaces": [],
        }

    for interface in intent["interfaces"]:
        device_id = interface["device"]

        if device_id not in nodes:
            raise ValueError(
                f"Interface references unknown device: {device_id}"
            )

        nodes[device_id]["interfaces"].append(interface.copy())

    links = []

    for link in intent["links"]:
        endpoints = []

        for key in ("endpoint_a", "endpoint_b"):
            value = link[key]

            if ":" not in value:
                raise ValueError(f"Invalid link endpoint: {value}")

            device_id, interface_name = value.split(":", 1)

            if device_id not in nodes:
                raise ValueError(
                    f"Link {link['id']} references unknown device: {device_id}"
                )

            matching_interface = next(
                (
                    item for item in nodes[device_id]["interfaces"]
                    if item["name"] == interface_name
                ),
                None,
            )

            if matching_interface is None:
                if device_id == (server or {}).get("id") and (
                    interface_name == server.get("interface")
                ):
                    matching_interface = {
                        "device": device_id,
                        "name": interface_name,
                        "role": "SERVER_UPLINK",
                        "mode": "ACCESS",
                        "access_vlan": link.get("vlan"),
                        "expected_state": "UP",
                    }
                    nodes[device_id]["interfaces"].append(
                        matching_interface
                    )
                else:
                    raise ValueError(
                        f"Link {link['id']} references unknown interface: "
                        f"{device_id}:{interface_name}"
                    )

            endpoints.append({
                "device": device_id,
                "interface": interface_name,
                "role": matching_interface.get("role"),
            })

        links.append({
            "id": link["id"],
            "endpoint_a": endpoints[0],
            "endpoint_b": endpoints[1],
            "type": link.get("type"),
            "vlans": link.get("vlans", []),
            "vlan": link.get("vlan"),
            "view": "INTENT_DESIGN",
        })

    return {
        "project": intent["project"]["name"]
        if isinstance(intent.get("project"), dict)
        else "NCA-R",
        "source": "intent/network_intent.json",
        "view": "INTENT_DESIGN",
        "live_state_available": False,
        "nodes": list(nodes.values()),
        "links": links,
        "vlans": intent.get("vlans", []),
        "interface_count": sum(
            len(node["interfaces"]) for node in nodes.values()
        ),
    }
