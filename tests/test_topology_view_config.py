import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.topology_view import load_topology_view


class TopologyViewConfigTests(unittest.TestCase):

    def test_topology_view_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)

            intent = {
                "project": {"name": "Portable Sample"},
                "devices": [
                    {
                        "id": "EDGE-01",
                        "vendor": "Cisco",
                        "platform": "IOS",
                        "role": "router",
                        "management_ip": "192.0.2.1",
                    }
                ],
                "interfaces": [
                    {
                        "device": "EDGE-01",
                        "name": "Gi0/0",
                        "role": "UPLINK",
                        "mode": "ACCESS",
                        "access_vlan": 50,
                    }
                ],
                "links": [],
                "vlans": [{"id": 50, "name": "Management"}],
            }

            mapping = {
                "gns3_project": {
                    "id": "alternate-project-id",
                    "name": "Portable Sample",
                },
                "devices": [
                    {
                        "intent_id": "EDGE-01",
                        "gns3_node_name": "Router-A",
                        "kind": "managed_network_device",
                    }
                ],
                "unmanaged_nodes": [],
                "interface_aliases": {},
            }

            (directory / "network_intent.json").write_text(
                json.dumps(intent), encoding="utf-8"
            )
            (directory / "device_mapping.local.json").write_text(
                json.dumps(mapping), encoding="utf-8"
            )

            discovered = {
                "nodes": [
                    {
                        "id": "node-01",
                        "name": "Router-A",
                        "status": "started",
                        "node_type": "qemu",
                        "ports": [
                            {
                                "short_name": "Gi0/0",
                                "connected": True,
                                "link_id": "link-01",
                            }
                        ],
                    }
                ],
                "links": [],
                "warnings": [],
                "discovered_at": "2026-12-24T12:00:00Z",
            }

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": temporary},
            ):
                with patch(
                    "nca_platform.services.topology_view.get_project_topology",
                    return_value=discovered,
                ), patch(
                    "nca_platform.services.topology_view.load_configuration_inventory",
                    return_value={"devices": []},
                ):
                    result = load_topology_view()

            self.assertEqual(result["project"], "Portable Sample")
            self.assertEqual(result["summary"]["nodes"], 1)
            self.assertEqual(result["nodes"][0]["intent_id"], "EDGE-01")
            self.assertEqual(result["nodes"][0]["name"], "Router-A")
            self.assertEqual(
                result["nodes"][0]["ports"][0]["intent_interfaces"][0]["access_vlan"],
                50,
            )


if __name__ == "__main__":
    unittest.main()
