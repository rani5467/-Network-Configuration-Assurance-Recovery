"""Command-line interface for NCA-R project management."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from nca_platform.services.project_registry import (
    ProjectRegistryError,
    get_active_project,
    list_projects,
    load_registry,
    project_id_from_name,
    register_project,
    set_active_project,
)
from nca_platform.services.project_templates import (
    ProjectTemplateError,
    create_standard_project,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nca project",
        description="Gestion des projets NCA-R.",
    )

    commands = parser.add_subparsers(dest="action", required=True)

    commands.add_parser(
        "list",
        help="Lister les projets enregistrés.",
    )

    commands.add_parser(
        "current",
        help="Afficher le projet actif.",
    )

    create = commands.add_parser(
        "create",
        help="Créer un nouveau projet Cisco IOS.",
    )
    create.add_argument("name", help="Nom du nouveau projet.")
    create.add_argument(
        "--path",
        type=Path,
        help="Dossier de destination (facultatif).",
    )

    use = commands.add_parser(
        "use",
        help="Sélectionner le projet actif.",
    )
    use.add_argument("project_id", help="Identifiant du projet.")

    return parser


def _print_project(project: dict, active: bool = False) -> None:
    marker = "*" if active else " "
    print(f"{marker} {project['id']} — {project['name']}")
    print(f"    Type : {project['layout']}")
    print(f"    Chemin : {project['path']}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.action == "list":
            active = get_active_project()
            projects = list_projects()

            print("PROJETS NCA-R")
            for project in projects:
                _print_project(
                    project,
                    active=project["id"] == active["id"],
                )
            print("\n* Projet actif")
            return 0

        if args.action == "current":
            project = get_active_project()
            print("PROJET ACTIF")
            _print_project(project, active=True)

            override = os.environ.get("NCA_R_PROJECT_CONFIG_DIR")
            if override:
                print(
                    "\nAVERTISSEMENT : NCA_R_PROJECT_CONFIG_DIR "
                    "remplace actuellement la sélection du registre."
                )
                print("Chemin imposé par cette variable :", override)
            return 0

        if args.action == "use":
            project = set_active_project(args.project_id)
            print("Projet actif modifié :")
            _print_project(project, active=True)

            if os.environ.get("NCA_R_PROJECT_CONFIG_DIR"):
                print(
                    "\nAVERTISSEMENT : NCA_R_PROJECT_CONFIG_DIR "
                    "reste prioritaire sur le registre."
                )
            return 0

        if args.action == "create":
            project_id = project_id_from_name(args.name)

            destination = (
                args.path.expanduser().resolve()
                if args.path
                else (
                    Path.home() / "nca-projects" / project_id
                ).resolve()
            )

            registry = load_registry()

            if any(
                item["id"] == project_id
                for item in registry["projects"]
            ):
                raise ProjectRegistryError(
                    f"Cet identifiant existe déjà : {project_id}"
                )

            if any(
                Path(item["path"]).resolve() == destination
                for item in registry["projects"]
            ):
                raise ProjectRegistryError(
                    "Ce dossier est déjà enregistré."
                )

            create_standard_project(
                destination,
                project_id,
                args.name.strip(),
            )

            try:
                project = register_project(
                    name=args.name,
                    project_dir=destination,
                    project_id=project_id,
                    layout="standard",
                )
            except ProjectRegistryError:
                print(
                    "Le modèle a été créé, mais son enregistrement "
                    "a échoué. Dossier :",
                    destination,
                )
                raise

            print("Projet créé et enregistré avec succès :")
            _print_project(project)
            print("\nLe projet actif n'a pas été modifié.")
            return 0

    except (ProjectRegistryError, ProjectTemplateError, OSError) as error:
        print(f"ERREUR PROJET : {error}")
        return 1

    return 0
