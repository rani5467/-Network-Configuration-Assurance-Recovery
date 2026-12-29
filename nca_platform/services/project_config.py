"""Centralized loading of NCA-R project configuration."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PROJECT_CONFIG_ENV = "NCA_R_PROJECT_CONFIG_DIR"


def _selected_project_dir(project_dir=None):
    """Resolve an explicit, environment-selected, or registered project."""
    if project_dir:
        return project_dir

    configured = os.environ.get(PROJECT_CONFIG_ENV)
    if configured:
        return configured

    from nca_platform.services.project_registry import get_active_project_dir
    return get_active_project_dir()


class ProjectConfigError(RuntimeError):
    """Raised when project configuration is missing or invalid."""


@dataclass(frozen=True)
class ProjectConfigPaths:
    intent: Path
    mapping: Path
    policy: Path


def get_project_config_paths(project_dir=None) -> ProjectConfigPaths:
    """Resolve project configuration paths.

    When no project directory is selected, preserve the existing
    NCA-R configuration locations.
    """
    selected_dir = _selected_project_dir(project_dir)

    if selected_dir:
        directory = Path(selected_dir).expanduser().resolve()
        return ProjectConfigPaths(
            intent=directory / "network_intent.json",
            mapping=directory / "device_mapping.local.json",
            policy=directory / "policy.yml",
        )

    return ProjectConfigPaths(
        intent=ROOT / "intent" / "network_intent.json",
        mapping=ROOT / "nca_platform" / "config" / "device_mapping.local.json",
        policy=ROOT / "config" / "policy.yml",
    )


def _load_json_object(path: Path, label: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ProjectConfigError(
            f"Unable to load {label} configuration."
        ) from error

    if not isinstance(data, dict):
        raise ProjectConfigError(
            f"{label} configuration must be a JSON object."
        )

    return data


def load_network_intent(paths=None) -> dict:
    paths = paths or get_project_config_paths()
    data = _load_json_object(paths.intent, "Network intent")

    if not isinstance(data.get("devices"), list):
        raise ProjectConfigError(
            "Network intent must contain a devices list."
        )

    return data


def load_device_mapping(paths=None) -> dict:
    paths = paths or get_project_config_paths()
    data = _load_json_object(paths.mapping, "Device mapping")

    if not isinstance(data.get("devices"), list):
        raise ProjectConfigError(
            "Device mapping must contain a devices list."
        )

    return data


def load_security_policy(paths=None) -> dict:
    paths = paths or get_project_config_paths()

    try:
        data = yaml.safe_load(paths.policy.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ProjectConfigError(
            "Unable to load security policy."
        ) from error

    if data is None:
        return {}

    if not isinstance(data, dict):
        raise ProjectConfigError(
            "Security policy must be a YAML mapping."
        )

    return data


@dataclass(frozen=True)
class ProjectPaths:
    config: ProjectConfigPaths
    data_dir: Path
    config_history: Path
    backup_state: Path
    operations_dir: Path
    staging_dir: Path
    evidence_dir: Path
    audit_evidence_dir: Path
    audit_reports_dir: Path
    validation_reports_dir: Path
    ansible_inventory: Path
    ansible_playbook: Path
    ansible_config: Path


def get_project_paths(project_dir=None) -> ProjectPaths:
    """Resolve configuration and runtime storage for the active project."""
    selected_dir = _selected_project_dir(project_dir)
    custom_project = bool(selected_dir)

    project_root = (
        Path(selected_dir).expanduser().resolve()
        if custom_project else ROOT
    )

    config = (
        get_project_config_paths(project_root)
        if custom_project else get_project_config_paths()
    )

    data_dir = project_root / "data"

    if custom_project:
        audit_reports = data_dir / "reports" / "audit"
        validation_reports = data_dir / "reports" / "validation"
        audit_evidence = data_dir / "evidence"
        inventory = project_root / "ansible" / "inventory" / "lab.yml"
    else:
        audit_reports = ROOT / "audit" / "reports"
        validation_reports = ROOT / "validation" / "reports"
        audit_evidence = ROOT / "audit" / "evidence"
        inventory = ROOT / "ansible" / "inventory" / "lab.yml"

    return ProjectPaths(
        config=config,
        data_dir=data_dir,
        config_history=data_dir / "config-history",
        backup_state=data_dir / "backup-state.json",
        operations_dir=data_dir / "operations",
        staging_dir=data_dir / "staging",
        evidence_dir=data_dir / "evidence",
        audit_evidence_dir=audit_evidence,
        audit_reports_dir=audit_reports,
        validation_reports_dir=validation_reports,
        ansible_inventory=inventory,
        ansible_playbook=ROOT / "ansible" / "playbooks" / "backup.yml",
        ansible_config=ROOT / "ansible" / "ansible.cfg",
    )
