import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.project_config import (
    ProjectConfigError,
    get_project_config_paths,
    load_device_mapping,
    load_network_intent,
    load_security_policy,
)


class ProjectConfigTests(unittest.TestCase):

    def test_default_paths_preserve_existing_locations(self):
        paths = get_project_config_paths()

        self.assertEqual(
            paths.intent,
            Path("intent/network_intent.json").resolve(),
        )
        self.assertEqual(
            paths.mapping,
            Path(
                "nca_platform/config/device_mapping.local.json"
            ).resolve(),
        )
        self.assertEqual(
            paths.policy,
            Path("config/policy.yml").resolve(),
        )

    def test_project_directory_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = get_project_config_paths(temporary)

            self.assertEqual(
                paths.intent,
                Path(temporary) / "network_intent.json",
            )
            self.assertEqual(
                paths.mapping,
                Path(temporary) / "device_mapping.local.json",
            )
            self.assertEqual(
                paths.policy,
                Path(temporary) / "policy.yml",
            )

    def test_environment_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.dict(
                "os.environ",
                {"NCA_R_PROJECT_CONFIG_DIR": temporary},
            ):
                paths = get_project_config_paths()

            self.assertEqual(
                paths.intent,
                Path(temporary) / "network_intent.json",
            )

    def test_load_project_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)

            (directory / "network_intent.json").write_text(
                json.dumps({"devices": [{"id": "EDGE-01"}]}),
                encoding="utf-8",
            )
            (directory / "device_mapping.local.json").write_text(
                json.dumps({"devices": [{"intent_id": "EDGE-01"}]}),
                encoding="utf-8",
            )
            (directory / "policy.yml").write_text(
                "audit:\n  management_vlan: 50\n",
                encoding="utf-8",
            )

            paths = get_project_config_paths(directory)

            self.assertEqual(
                load_network_intent(paths)["devices"][0]["id"],
                "EDGE-01",
            )
            self.assertEqual(
                load_device_mapping(paths)["devices"][0]["intent_id"],
                "EDGE-01",
            )
            self.assertEqual(
                load_security_policy(paths)["audit"]["management_vlan"],
                50,
            )

    def test_missing_configuration_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = get_project_config_paths(temporary)

            with self.assertRaises(ProjectConfigError):
                load_network_intent(paths)


if __name__ == "__main__":
    unittest.main()
