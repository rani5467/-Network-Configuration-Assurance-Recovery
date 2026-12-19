import json
import os
import stat
from pathlib import Path

from nca_platform.services.gns3_discovery import GNS3Client


CONFIG_FILE = Path.home() / ".config" / "nca-r" / "gns3.json"


def load_gns3_client():
    if not CONFIG_FILE.exists() or CONFIG_FILE.is_symlink():
        raise RuntimeError("GNS3 credentials configuration is unavailable.")

    file_stat = CONFIG_FILE.stat()

    if file_stat.st_uid != os.getuid():
        raise RuntimeError("GNS3 configuration has an unexpected owner.")

    permissions = stat.S_IMODE(file_stat.st_mode)

    if permissions & 0o077:
        raise RuntimeError("GNS3 configuration permissions must be 600 or stricter.")

    data = json.loads(CONFIG_FILE.read_text())

    required = ("base_url", "username", "password")
    if not all(data.get(key) for key in required):
        raise RuntimeError("GNS3 configuration is incomplete.")

    return GNS3Client(
        base_url=data["base_url"],
        username=data["username"],
        password=data["password"],
    )


def get_projects():
    client = load_gns3_client()

    try:
        projects = client.list_projects()

        return [
            {
                "project_id": project["project_id"],
                "name": project.get("name"),
                "status": project.get("status"),
                "auto_start": project.get("auto_start"),
            }
            for project in projects
        ]
    finally:
        client.authorization = None


def get_project_topology(project_id):
    client = load_gns3_client()

    try:
        return client.discover_topology(project_id)
    finally:
        client.authorization = None
