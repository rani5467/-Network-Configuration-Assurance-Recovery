import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.topology_reconciliation import (
    load_link_reconciliation,
)


class TopologyReconciliationConfigTests(unittest.TestCase):

    def test_reconciliation_uses_selected_project_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)

            intent = {
                "devices": [],
                "links": [
                    {
                        "id": "LINK-01",
                        "endpoint_a": "EDGE-01:Gi0/0",
                        "endpoint_b": "EDGE-02:Gi0/1",
                    }
                ]
            }

            mapping = {
                "gns3_project": {
                    "id": "alternate-project-id",
                    "name": "Alternate Lab",
                },
                "devices": [
                    {
                        "intent_id": "EDGE-01",
                        "gns3_node_name": "Router-A",
                    },
                    {
                        "intent_id": "EDGE-02",
                        "gns3_node_name": "Router-B",
                    },
                ],
                "interface_aliases": {},
            }

            (directory / "network_intent.json").write_text(
                json.dumps(intent), encoding="utf-8"
            )
            (directory / "device_mapping.local.json").write_text(
                json.dumps(mapping), encoding="utf-8"
            )

            discovered_topology = {
                "links": [
                    {
                        "id": "gns3-link-01",
                        "state": "started",
                        "suspended": False,
                        "endpoints": [
                            {
                                "node_name": "Router-A",
                                "interface": "Gi0/0",
                            },
                            {
                                "node_name": "Router-B",
                                "interface": "Gi0/1",
                            },
                        ],
                    }
                ]
            }

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": temporary},
            ):
                result = load_link_reconciliation(
                    topology=discovered_topology
                )

            self.assertEqual(result["project"], "Alternate Lab")
            self.assertEqual(result["summary"]["matched"], 1)
            self.assertEqual(result["summary"]["missing"], 0)
            self.assertEqual(
                result["expected_links"][0]["status"],
                "MATCHED",
            )


if __name__ == "__main__":
    unittest.main()
