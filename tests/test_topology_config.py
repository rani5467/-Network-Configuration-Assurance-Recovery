import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.topology import load_topology


class TopologyConfigTests(unittest.TestCase):

    def test_topology_uses_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)

            intent = {
                "project": {"name": "Alternate Lab"},
                "devices": [
                    {
                        "id": "EDGE-01",
                        "vendor": "Cisco",
                        "platform": "IOS",
                        "role": "router",
                        "management_ip": "192.0.2.1",
                        "management_interface": "GigabitEthernet0/0"
                    }
                ],
                "interfaces": [
                    {
                        "device": "EDGE-01",
                        "name": "GigabitEthernet0/0",
                        "role": "UPLINK",
                        "mode": "ACCESS",
                        "access_vlan": 50
                    }
                ],
                "links": [],
                "vlans": [{"id": 50, "name": "Management"}]
            }

            (directory / "network_intent.json").write_text(
                json.dumps(intent),
                encoding="utf-8"
            )

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": temporary}
            ):
                result = load_topology()

            self.assertEqual(result["project"], "Alternate Lab")
            self.assertEqual(result["nodes"][0]["id"], "EDGE-01")
            self.assertEqual(result["nodes"][0]["interfaces"][0]["access_vlan"], 50)


if __name__ == "__main__":
    unittest.main()
