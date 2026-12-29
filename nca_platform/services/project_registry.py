"""Persistent registry for independent NCA-R projects."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
REGISTRY_ENV = "NCA_R_PROJECTS_FILE"
DEFAULT_REGISTRY = (
    Path.home() / ".config" / "nca-r" / "projects.json"
)


class ProjectRegistryError(RuntimeError):
    """Raised when the project registry is invalid."""


def get_registry_path(path=None) -> Path:
    if path is not None:
        return Path(path).expanduser().resolve()

    configured = os.environ.get(REGISTRY_ENV)
    if configured:
        return Path(configured).expanduser().resolve()

    return DEFAULT_REGISTRY


def _default_registry() -> dict:
    return {
        "schema_version": 1,
        "active_project_id": "project-01",
        "projects": [
            {
                "id": "project-01",
                "name": "LAN network (Cisco GNS3)",
                "path": str(ROOT.resolve()),
                "layout": "legacy",
            }
        ],
    }


def _validate_registry(data: dict) -> None:
    if not isinstance(data, dict):
        raise ProjectRegistryError("Registry must be a JSON object.")

    if data.get("schema_version") != 1:
        raise ProjectRegistryError("Unsupported registry schema version.")

    projects = data.get("projects")
    if not isinstance(projects, list):
        raise ProjectRegistryError("Registry projects must be a list.")

    ids = set()
    for project in projects:
        if not isinstance(project, dict):
            raise ProjectRegistryError("Invalid project entry.")

        project_id = project.get("id")
        name = project.get("name")
        project_path = project.get("path")
        layout = project.get("layout")

        if not all(
            isinstance(value, str) and value.strip()
            for value in (project_id, name, project_path)
        ):
            raise ProjectRegistryError("Incomplete project entry.")

        if project_id in ids:
            raise ProjectRegistryError(
                f"Duplicate project ID: {project_id}"
            )
        ids.add(project_id)

        if layout not in ("legacy", "standard"):
            raise ProjectRegistryError(
                f"Unsupported project layout: {layout}"
            )

    active_id = data.get("active_project_id")
    if active_id not in ids:
        raise ProjectRegistryError(
            "Active project does not exist in the registry."
        )


def load_registry(path=None) -> dict:
    registry_file = get_registry_path(path)

    if not registry_file.exists():
        return _default_registry()

    try:
        data = json.loads(
            registry_file.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError) as error:
        raise ProjectRegistryError(
            "Unable to read the project registry."
        ) from error

    _validate_registry(data)
    return data


def save_registry(data: dict, path=None) -> Path:
    _validate_registry(data)

    registry_file = get_registry_path(path)
    registry_file.parent.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700,
    )

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=registry_file.parent,
            prefix=".projects-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            os.chmod(temporary, 0o600)
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")

        os.replace(temporary, registry_file)

    except OSError as error:
        if temporary:
            temporary.unlink(missing_ok=True)
        raise ProjectRegistryError(
            "Unable to save the project registry."
        ) from error

    return registry_file


def list_projects(path=None) -> list[dict]:
    return load_registry(path)["projects"]


def get_active_project(path=None) -> dict:
    registry = load_registry(path)
    active_id = registry["active_project_id"]

    return next(
        project.copy()
        for project in registry["projects"]
        if project["id"] == active_id
    )


def get_active_project_dir(path=None) -> Path | None:
    project = get_active_project(path)

    if project["layout"] == "legacy":
        return None

    return Path(project["path"]).expanduser().resolve()


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")

    if not slug:
        raise ProjectRegistryError(
            "Project name cannot produce a valid project ID."
        )

    return slug


def project_id_from_name(name: str) -> str:
    """Generate a stable project ID from its display name."""
    if not isinstance(name, str) or not name.strip():
        raise ProjectRegistryError("Project name cannot be empty.")
    return _slugify(name)


def register_project(
    name: str,
    project_dir,
    project_id: str | None = None,
    layout: str = "standard",
    path=None,
) -> dict:
    if not isinstance(name, str) or not name.strip():
        raise ProjectRegistryError("Project name cannot be empty.")

    directory = Path(project_dir).expanduser().resolve()

    if not directory.is_dir():
        raise ProjectRegistryError(
            "Project directory must already exist."
        )

    if layout not in ("legacy", "standard"):
        raise ProjectRegistryError("Invalid project layout.")

    if layout == "legacy" and directory != ROOT.resolve():
        raise ProjectRegistryError(
            "Legacy layout is reserved for the existing project."
        )

    if layout == "standard" and directory == ROOT.resolve():
        raise ProjectRegistryError(
            "The existing repository cannot be registered as a new project."
        )

    registry = load_registry(path)
    new_id = project_id or _slugify(name)

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", new_id):
        raise ProjectRegistryError("Invalid project ID.")

    for existing in registry["projects"]:
        if existing["id"] == new_id:
            raise ProjectRegistryError(
                f"Project ID already exists: {new_id}"
            )

        if Path(existing["path"]).resolve() == directory:
            raise ProjectRegistryError(
                "This directory is already registered."
            )

    project = {
        "id": new_id,
        "name": name.strip(),
        "path": str(directory),
        "layout": layout,
    }

    registry["projects"].append(project)
    save_registry(registry, path)

    return project.copy()


def set_active_project(project_id: str, path=None) -> dict:
    registry = load_registry(path)

    exists = any(
        project["id"] == project_id
        for project in registry["projects"]
    )

    if not exists:
        raise ProjectRegistryError(
            f"Unknown project ID: {project_id}"
        )

    registry["active_project_id"] = project_id
    save_registry(registry, path)

    return get_active_project(path)
