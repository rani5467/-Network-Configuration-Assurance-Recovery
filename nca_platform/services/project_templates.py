"""Create clean, independent Cisco IOS NCA-R project templates."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class ProjectTemplateError(RuntimeError):
    """Raised when a project template cannot be created."""


def _templates(project_id: str, name: str) -> dict[str, str]:
    intent = {
        "schema_version": "1.0",
        "project": {
            "id": project_id,
            "name": name,
            "environment": "lab",
            "architecture": "unspecified",
            "initial_vendor": "cisco_ios",
            "last_verified": None,
        },
        "devices": [],
        "management_server": {
            "id": None,
            "os": None,
            "management_ip": None,
            "interface": None,
            "role": None,
        },
        "vlans": [],
        "interfaces": [],
        "links": [],
        "policies": {
            "inter_vlan": {},
        },
        "validation": {
            "initial_rule": "NET-004",
            "rule_description": "Cisco IOS trunk configuration assurance",
            "scope": [],
            "result_states": [
                "PASS",
                "FAIL",
                "MANUAL_REVIEW",
                "NOT_APPLICABLE",
                "UNKNOWN",
                "UNSUPPORTED",
            ],
        },
    }

    mapping = {
        "schema_version": 1,
        "gns3_project": {
            "name": "",
            "id": "",
        },
        "devices": [],
        "unmanaged_nodes": [],
        "interface_aliases": {},
    }

    policy = """# NCA-R Cisco IOS project policy.
# Review these values before running an audit.

backup:
  interval_minutes: 60
  stale_after_minutes: 90
  connect_timeout_seconds: 30
  command_timeout_seconds: 45
  retries: 2
  serial: 1

audit:
  vty_max_idle_seconds: 600
  management_vlan: 99
  trunk_allowed_vlans: []
  local_user_secret_types:
    - 8
    - 9
  legacy_secret_type_5: MANUAL_REVIEW
  snmpv3:
    authentication_prefixes:
      - SHA
    privacy_prefixes:
      - AES
    require_authentication: true
    require_privacy: true
"""

    inventory = """---
# Add your Cisco IOS devices under cisco_ios.hosts.
# Example:
#     ROUTER-01:
#       ansible_host: 192.0.2.10
#
# Configure credentials securely through Ansible Vault
# or your approved Ansible credential mechanism.

all:
  children:
    cisco_ios:
      hosts: {}
"""

    return {
        "network_intent.json": json.dumps(
            intent, indent=2, ensure_ascii=False
        ) + "\n",
        "device_mapping.local.json": json.dumps(
            mapping, indent=2, ensure_ascii=False
        ) + "\n",
        "policy.yml": policy,
        "ansible/inventory/lab.yml": inventory,
    }


def create_standard_project(
    project_dir: str | Path,
    project_id: str,
    name: str,
) -> Path:
    """Create a new project without overwriting existing data."""
    root = Path(project_dir).expanduser().resolve()

    if root == ROOT:
        raise ProjectTemplateError(
            "Cannot replace or initialize the existing NCA-R repository."
        )

    if root.exists() and (
        not root.is_dir() or any(root.iterdir())
    ):
        raise ProjectTemplateError(
            "Project destination must be a new or empty directory."
        )

    parent = root.parent
    parent.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(
            prefix=".nca-project-",
            dir=parent,
        ) as temporary:
            staging = Path(temporary) / "project"
            staging.mkdir(mode=0o700)

            for relative, content in _templates(
                project_id, name
            ).items():
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                os.chmod(target, 0o600)

            directories = (
                "data",
                "data/staging",
                "data/evidence",
                "data/reports/audit",
                "data/reports/validation",
                "data/operations",
            )

            for relative in directories:
                directory = staging / relative
                directory.mkdir(parents=True, exist_ok=True)
                os.chmod(directory, 0o700)

            if root.exists():
                root.rmdir()

            os.replace(staging, root)
            os.chmod(root, 0o700)

    except OSError as error:
        raise ProjectTemplateError(
            "Unable to create the project template."
        ) from error

    return root
