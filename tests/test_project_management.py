import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from nca_platform.cli import main as nca_main
from nca_platform.project_cli import main as project_main, _build_parser
from nca_platform.services.project_config import get_project_paths
from nca_platform.services.project_registry import (
    REGISTRY_ENV,
    ProjectRegistryError,
    get_active_project,
    get_active_project_dir,
    list_projects,
    load_registry,
    register_project,
    set_active_project,
)
from nca_platform.services.project_templates import (
    ProjectTemplateError,
    create_standard_project,
)


class ProjectManagementTestBase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.root = Path(self.temporary.name)
        self.registry = self.root / "projects.json"

        self.environment = patch.dict(os.environ, {
            REGISTRY_ENV: str(self.registry),
            "NCA_R_PROJECT_CONFIG_DIR": "",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)


class ProjectRegistryTests(ProjectManagementTestBase):

    def test_default_registry_contains_legacy_project(self):
        projects = list_projects()

        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["id"], "project-01")
        self.assertEqual(projects[0]["layout"], "legacy")
        self.assertIsNone(get_active_project_dir())

    def test_register_project_and_persist(self):
        directory = self.root / "project-02"
        directory.mkdir()

        project = register_project(
            "Second Lab",
            directory,
        )

        self.assertEqual(project["id"], "second-lab")
        self.assertTrue(self.registry.is_file())
        self.assertEqual(
            get_active_project()["id"],
            "project-01",
        )

        stored = load_registry()
        self.assertEqual(len(stored["projects"]), 2)

    def test_duplicate_project_id_is_rejected(self):
        first = self.root / "first"
        second = self.root / "second"
        first.mkdir()
        second.mkdir()

        register_project("First Lab", first)

        with self.assertRaises(ProjectRegistryError):
            register_project(
                "Another Name",
                second,
                project_id="first-lab",
            )

    def test_duplicate_project_path_is_rejected(self):
        directory = self.root / "same"
        directory.mkdir()

        register_project("First Lab", directory)

        with self.assertRaises(ProjectRegistryError):
            register_project(
                "Second Name",
                directory,
            )

    def test_selecting_project_redirects_paths(self):
        directory = self.root / "project-02"
        directory.mkdir()

        register_project("Second Lab", directory)
        set_active_project("second-lab")

        paths = get_project_paths()

        self.assertEqual(
            get_active_project()["id"],
            "second-lab",
        )
        self.assertEqual(
            paths.config.intent,
            directory / "network_intent.json",
        )
        self.assertEqual(
            paths.config_history,
            directory / "data/config-history",
        )
        self.assertEqual(
            paths.ansible_inventory,
            directory / "ansible/inventory/lab.yml",
        )

    def test_unknown_project_cannot_be_selected(self):
        with self.assertRaises(ProjectRegistryError):
            set_active_project("does-not-exist")

    def test_invalid_registry_json_is_rejected(self):
        self.registry.write_text("{invalid", encoding="utf-8")

        with self.assertRaises(ProjectRegistryError):
            load_registry()


class ProjectTemplateTests(ProjectManagementTestBase):

    def test_create_clean_cisco_project(self):
        directory = self.root / "new-project"

        create_standard_project(
            directory,
            "new-project",
            "New Project",
        )

        intent = json.loads(
            (directory / "network_intent.json").read_text()
        )
        mapping = json.loads(
            (directory / "device_mapping.local.json").read_text()
        )
        policy = yaml.safe_load(
            (directory / "policy.yml").read_text()
        )
        inventory = yaml.safe_load(
            (directory / "ansible/inventory/lab.yml").read_text()
        )

        self.assertEqual(intent["devices"], [])
        self.assertEqual(intent["interfaces"], [])
        self.assertEqual(mapping["devices"], [])
        self.assertEqual(len(policy["backup"]), 6)
        self.assertIn(
            "cisco_ios",
            inventory["all"]["children"],
        )
        self.assertTrue(
            (directory / "data/staging").is_dir()
        )

    def test_template_files_have_private_permissions(self):
        directory = self.root / "new-project"

        create_standard_project(
            directory,
            "new-project",
            "New Project",
        )

        self.assertEqual(
            (directory / "policy.yml").stat().st_mode & 0o777,
            0o600,
        )

    def test_nonempty_destination_is_never_overwritten(self):
        directory = self.root / "existing"
        directory.mkdir()

        marker = directory / "important.txt"
        marker.write_text("keep this", encoding="utf-8")

        with self.assertRaises(ProjectTemplateError):
            create_standard_project(
                directory,
                "existing",
                "Existing Project",
            )

        self.assertEqual(marker.read_text(), "keep this")


class ProjectCliTests(ProjectManagementTestBase):

    def test_all_project_commands_parse(self):
        parser = _build_parser()

        commands = [
            ["list"],
            ["current"],
            ["create", "Second Lab"],
            ["create", "Second Lab", "--path", "/tmp/second-lab"],
            ["use", "project-01"],
        ]

        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(
                    parser.parse_args(command).action,
                    command[0],
                )

    def test_project_create_and_use_workflow(self):
        directory = self.root / "second-lab"

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(
                project_main([
                    "create",
                    "Second Lab",
                    "--path",
                    str(directory),
                ]),
                0,
            )
            self.assertEqual(
                project_main(["use", "second-lab"]),
                0,
            )
            self.assertEqual(
                project_main(["current"]),
                0,
            )
            self.assertEqual(
                project_main(["list"]),
                0,
            )

        self.assertEqual(
            get_active_project()["id"],
            "second-lab",
        )
        self.assertEqual(
            get_project_paths().data_dir,
            directory / "data",
        )

    def test_main_dispatches_project_commands(self):
        with (
            patch(
                "sys.argv",
                ["nca", "project", "list"],
            ),
            patch(
                "nca_platform.project_cli.main",
                return_value=42,
            ) as project_dispatch,
        ):
            result = nca_main()

        self.assertEqual(result, 42)
        project_dispatch.assert_called_once_with(["list"])


if __name__ == "__main__":
    unittest.main()
