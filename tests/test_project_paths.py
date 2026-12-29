import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nca_platform.services.project_config import get_project_paths


class ProjectPathsTests(unittest.TestCase):

    def test_default_paths_preserve_current_lab(self):
        paths = get_project_paths()
        root = Path.cwd()

        self.assertEqual(paths.config_history, root / "data/config-history")
        self.assertEqual(paths.backup_state, root / "data/backup-state.json")
        self.assertEqual(paths.operations_dir, root / "data/operations")
        self.assertEqual(paths.audit_reports_dir, root / "audit/reports")
        self.assertEqual(paths.validation_reports_dir, root / "validation/reports")
        self.assertEqual(paths.ansible_inventory, root / "ansible/inventory/lab.yml")

    def test_custom_project_storage_is_isolated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            paths = get_project_paths(root)

            self.assertEqual(paths.config.intent, root / "network_intent.json")
            self.assertEqual(paths.config_history, root / "data/config-history")
            self.assertEqual(paths.backup_state, root / "data/backup-state.json")
            self.assertEqual(paths.audit_reports_dir, root / "data/reports/audit")
            self.assertEqual(paths.validation_reports_dir, root / "data/reports/validation")
            self.assertEqual(paths.ansible_inventory, root / "ansible/inventory/lab.yml")

    def test_two_projects_have_separate_storage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            lab_a = get_project_paths(root / "lab-a")
            lab_b = get_project_paths(root / "lab-b")

            self.assertNotEqual(lab_a.config_history, lab_b.config_history)
            self.assertNotEqual(lab_a.backup_state, lab_b.backup_state)
            self.assertNotEqual(lab_a.audit_reports_dir, lab_b.audit_reports_dir)
            self.assertNotEqual(lab_a.operations_dir, lab_b.operations_dir)

    def test_environment_selects_project_storage(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.dict(os.environ, {
                "NCA_R_PROJECT_CONFIG_DIR": temporary
            }):
                paths = get_project_paths()

            self.assertEqual(
                paths.data_dir,
                Path(temporary) / "data"
            )


if __name__ == "__main__":
    unittest.main()
