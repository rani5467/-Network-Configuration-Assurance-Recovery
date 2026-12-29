from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


# Traduction des statuts techniques pour l'affichage uniquement.
STATUS_FR = {
    "SUCCESS": "RÉUSSIE",
    "FAILED_LAST_ATTEMPT": "ÉCHEC DE LA DERNIÈRE TENTATIVE",
    "HISTORY_ERROR": "ERREUR D'HISTORIQUE",
    "MISSING": "ABSENTE",
    "PASS": "CONFORME",
    "FAIL": "NON CONFORME",
    "MANUAL_REVIEW": "À VÉRIFIER MANUELLEMENT",
    "NOT_APPLICABLE": "NON APPLICABLE",
    "STALE": "PÉRIMÉE",
    "FRESH": "À JOUR",
    "AVAILABLE": "DISPONIBLE",
    "UNKNOWN": "INCONNUE",
    "APPLIED": "APPLIQUÉ",
}


def status_fr(value):
    return STATUS_FR.get(str(value), str(value))


class FrenchArgumentParser(argparse.ArgumentParser):
    """Analyseur argparse avec messages en français."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._optionals.title = "Options"

    def format_usage(self):
        return super().format_usage().replace("usage:", "utilisation :", 1)

    def format_help(self):
        output = super().format_help()
        output = output.replace(
            "show this help message and exit",
            "Afficher ce message d'aide et quitter.",
        )
        output = output.replace(
            "show program's version number and exit",
            "Afficher la version du programme et quitter.",
        )
        return output

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog} : erreur : {message}\n")


def paths():
    from nca_platform.services.project_config import get_project_paths
    return get_project_paths()


def print_backup_result(result: dict) -> None:
    print("\nBILAN DE LA SAUVEGARDE NCA-R")
    print("=" * 38)
    print(
        "Résultat global :",
        "RÉUSSITE" if result.get("success") else "ÉCHEC",
    )

    for device, item in result.get("devices", {}).items():
        print(f"\nÉquipement : {device}")
        print("État :", status_fr(item.get("status")))
        print(
            "Dernière sauvegarde réussie :",
            item.get("last_success_at") or "AUCUNE",
        )
        print(
            "Dernière modification :",
            item.get("last_change_at") or "INCONNUE",
        )
        print(
            "Configuration modifiée :",
            "OUI" if item.get("configuration_changed") else "NON",
        )
        print(
            "Preuve SNMP :",
            status_fr(item.get("snmp_evidence", "UNKNOWN")),
        )

    print("\nDépôt Git local :", result.get("local_git_repository"))
    print("Fichier d'état :", result.get("state_file"))

    failed = result.get("failed_devices", [])
    if failed:
        print("Équipements en échec :", ", ".join(failed))


def backup(device: str | None, vault_file: str | None) -> int:
    from scripts.backup import BackupError, run_backup

    temporary = None
    try:
        password_path = Path(vault_file).expanduser() if vault_file else None

        if password_path is None:
            password = getpass.getpass("Mot de passe Ansible Vault : ")
            if not password:
                print(
                    "ERREUR : le mot de passe Vault ne peut pas être vide.",
                    file=sys.stderr,
                )
                return 2

            fd, name = tempfile.mkstemp(prefix="nca-vault-")
            temporary = Path(name)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(password)

            password_path = temporary

        project_paths = paths()

        result = run_backup(
            inventory=project_paths.ansible_inventory,
            playbook=project_paths.ansible_playbook,
            policy_path=project_paths.config.policy,
            data_dir=project_paths.data_dir,
            audit_report_dir=project_paths.audit_reports_dir,
            limit=None if not device or device == "ALL" else device,
            vault_password_file=password_path,
            run_audit=True,
        )
        print_backup_result(result)
        return 0 if result.get("success") else 1

    except (BackupError, OSError, ValueError) as error:
        print(f"ERREUR DE SAUVEGARDE : {error}", file=sys.stderr)
        return 1

    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def audit() -> tuple[int, Path | None]:
    p = paths()
    configs = p.config_history / "devices"

    if not configs.is_dir() or not list(configs.glob("*.cfg")):
        print(
            "Aucune configuration sauvegardée. "
            "Exécutez d'abord « nca -b ».",
            file=sys.stderr,
        )
        return 1, None

    command = [
        sys.executable,
        str(ROOT / "audit/security_audit.py"),
        "--input-dir", str(configs),
        "--policy", str(p.config.policy),
        "--snmp-user-output-dir", str(p.evidence_dir),
        "--report-dir", str(p.audit_reports_dir),
    ]

    code = subprocess.run(command, cwd=ROOT, check=False).returncode

    reports = sorted(
        p.audit_reports_dir.glob("audit-summary-*.json"),
        key=lambda file: file.stat().st_mtime,
        reverse=True,
    )

    return code, reports[0] if code == 0 and reports else None


def compliance() -> tuple[dict, Path]:
    from validation.engine.validator import run_validation

    report, report_path = run_validation()

    print("\nCONTRÔLE DE CONFORMITÉ RÉSEAU — NCA-R")
    print("Règles :", ", ".join(report["rules"]))
    print("Interfaces vérifiées :", report["summary"]["interfaces_checked"])
    print("Contrôles effectués :", report["summary"]["total"])

    print("Résultats :")
    for status, count in report["summary"]["counts"].items():
        print(f"  {status_fr(status)} : {count}")

    print("\nDétail des contrôles :")
    for item in report["results"]:
        print(
            f'{item["rule"]} | {item["device"]} '
            f'{item["interface"]} | {status_fr(item["status"])}'
        )

    print("\nRapport :", report_path)
    return report, report_path


def history(device: str) -> int:
    from nca_platform.services.configuration import get_configuration_history

    try:
        data = get_configuration_history(device, limit=20)
    except (ValueError, RuntimeError) as error:
        print(f"ERREUR D'HISTORIQUE : {error}", file=sys.stderr)
        return 1

    print(f"\nHISTORIQUE DE CONFIGURATION — {device}")
    print("État de la sauvegarde :", status_fr(data["backup_status"]))
    print("Fraîcheur :", status_fr(data["freshness"]["status"]))
    print("Dernière sauvegarde réussie :", data.get("last_success_at"))
    print("Dernière modification :", data.get("last_change_at"))
    print("Preuve SNMP :", status_fr(data.get("snmp_evidence")))
    print("Nombre de versions :", data.get("version_count", 0))

    print("\nHistorique Git :")
    for version in data.get("versions", []):
        print(
            f'{version["short_commit"]} | '
            f'{version["timestamp"]} | {version["subject"]}'
        )

    return 0


def diff(device: str, base: str, target: str) -> int:
    from nca_platform.services.configuration_diff import (
        compare_configuration_versions,
    )

    try:
        result = compare_configuration_versions(device, base, target)
    except (ValueError, RuntimeError) as error:
        print(f"ERREUR DE COMPARAISON : {error}", file=sys.stderr)
        return 1

    summary = result["summary"]

    print(f"\nCOMPARAISON DE CONFIGURATION — {device}")
    print("Version de référence :", result["from_version"]["short_commit"])
    print("Version cible :", result["to_version"]["short_commit"])
    print("Lignes ajoutées :", summary["added_lines"])
    print("Lignes supprimées :", summary["removed_lines"])
    print("Valeurs masquées :", summary["redacted_values"])
    print(
        "Masquage des secrets :",
        status_fr(result["secret_redaction"]),
    )
    print(
        "Configuration brute exposée :",
        "OUI" if result["raw_configuration_exposed"] else "NON",
    )

    print("\nDIFF :")
    print(result["diff"])
    return 0


def recovery(
    device: str,
    baseline: str | None,
    current: str | None,
) -> int:
    if not baseline or not current:
        print(
            "Utilisation : nca -r ÉQUIPEMENT "
            "--baseline CHEMIN --current CHEMIN "
            "(chemins relatifs au projet).",
            file=sys.stderr,
        )
        return 2

    project_root = paths().ansible_inventory.parents[2]

    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "recovery/recovery_assistant.py"),
            "--device", device,
            "--baseline", baseline,
            "--current", current,
            "--project-dir", str(project_root),
        ],
        cwd=ROOT,
        check=False,
    ).returncode



def full_report() -> int:
    from nca_platform.services.configuration import load_configuration_inventory
    from nca_platform.services.report_export import export_report

    p = paths()

    print("Génération du nouvel audit de sécurité...")
    code, audit_path = audit()
    if code or not audit_path:
        print("ERREUR : impossible de générer le rapport d'audit.", file=sys.stderr)
        return code or 1

    print("\\nGénération du nouveau rapport de conformité réseau...")
    try:
        comp, comp_path = compliance()
    except Exception as error:
        print(f"ERREUR DE CONFORMITÉ : {error}", file=sys.stderr)
        return 1

    try:
        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        if not isinstance(audit_data, list):
            raise ValueError("Format du rapport d'audit invalide.")
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(f"ERREUR DE LECTURE DE L'AUDIT : {error}", file=sys.stderr)
        return 1

    # Récupération de l'état des sauvegardes et de leur fraîcheur.
    backup_data = {}
    try:
        inventory_data = load_configuration_inventory()
        for item in inventory_data.get("devices", []):
            device = item.get("device_id")
            if not device:
                continue

            backup_data[device] = {
                "status": item.get("backup_status", "UNKNOWN"),
                "last_success_at": item.get("last_success_at"),
                "last_change_at": item.get("last_change_at"),
                "snmp_evidence": item.get("snmp_evidence", "UNKNOWN"),
                "freshness": item.get("freshness", {}),
                "version_count": item.get("version_count", 0),
                "latest_version": item.get("latest_version"),
            }

    except Exception as error:
        print(
            f"AVERTISSEMENT : état détaillé des sauvegardes indisponible : {error}",
            file=sys.stderr,
        )
        try:
            raw = json.loads(p.backup_state.read_text(encoding="utf-8"))
            for name, item in raw.get("devices", {}).items():
                backup_data[name] = {
                    key: item.get(key)
                    for key in (
                        "status",
                        "last_success_at",
                        "last_change_at",
                        "snmp_evidence",
                    )
                }
        except (OSError, json.JSONDecodeError):
            pass


    # Comparaison des deux dernières versions de chaque configuration.
    from nca_platform.services.configuration import get_configuration_history
    from nca_platform.services.configuration_diff import compare_configuration_versions

    def version_info(version):
        if not version:
            return None
        return {
            "commit": version.get("commit"),
            "short_commit": version.get("short_commit"),
            "timestamp": version.get("timestamp"),
        }

    for device, backup_item in backup_data.items():
        comparison_data = {
            "status": "INSUFFICIENT_HISTORY",
            "change_type": "INSUFFICIENT_HISTORY",
            "previous_version": None,
            "current_version": None,
            "summary": {},
            "metadata_changes": [],
            "configuration_changes": [],
        }

        try:
            history = get_configuration_history(device, limit=2)
            versions = history.get("versions", [])

            backup_item["history_version_count"] = history.get(
                "version_count", 0
            )

            if versions:
                comparison_data["current_version"] = version_info(versions[0])
                backup_item["latest_version"] = versions[0]

            if len(versions) >= 2:
                comparison_data["previous_version"] = version_info(versions[1])

                result = compare_configuration_versions(
                    device,
                    versions[1]["commit"],
                    versions[0]["commit"],
                )

                metadata_changes = []
                configuration_changes = []

                for line in result.get("diff", "").splitlines():
                    if not (
                        (line.startswith("+") and not line.startswith("+++"))
                        or (line.startswith("-") and not line.startswith("---"))
                    ):
                        continue

                    content = line[1:].strip()

                    is_metadata = (
                        content.startswith("Current configuration :")
                        or content.startswith("! Last configuration change at")
                        or content == "Building configuration..."
                    )

                    if is_metadata:
                        metadata_changes.append(line)
                    else:
                        configuration_changes.append(line)

                def count_added(lines):
                    return sum(line.startswith("+") for line in lines)

                def count_removed(lines):
                    return sum(line.startswith("-") for line in lines)

                has_config_changes = bool(configuration_changes)
                has_metadata_changes = bool(metadata_changes)

                if has_config_changes:
                    change_type = "CONFIGURATION_CHANGED"
                elif has_metadata_changes:
                    change_type = "METADATA_ONLY"
                else:
                    change_type = "NO_CHANGE"

                comparison_data.update({
                    "status": "AVAILABLE",
                    "change_type": change_type,
                    "summary": {
                        "added_lines": count_added(configuration_changes),
                        "removed_lines": count_removed(configuration_changes),
                        "metadata_added_lines": count_added(metadata_changes),
                        "metadata_removed_lines": count_removed(metadata_changes),
                        "redacted_values": result["summary"].get(
                            "redacted_values", 0
                        ),
                        "configuration_changed": has_config_changes,
                        "metadata_changed": has_metadata_changes,
                        "diff_truncated": result.get("diff_truncated", False),
                        "secret_redaction": result.get("secret_redaction"),
                    },
                    "metadata_changes": metadata_changes,
                    "configuration_changes": configuration_changes,
                })

        except Exception as error:
            comparison_data.update({
                "status": "ERROR",
                "change_type": "COMPARISON_UNAVAILABLE",
                "message": "La comparaison des versions n'a pas pu être effectuée.",
            })
            print(
                f"AVERTISSEMENT : comparaison indisponible pour {device} "
                f"({type(error).__name__}).",
                file=sys.stderr,
            )

        backup_item["comparison"] = comparison_data

    # Conservation des contrôles individuels de chaque équipement.
    security_reports = []
    for item in audit_data:
        checks = item.get("checks", [])
        counts = dict(Counter(
            check.get("status", "UNKNOWN")
            for check in checks
        ))

        security_reports.append({
            "device": item.get("device"),
            "audited_at": item.get("audited_at"),
            "overall_status": item.get("overall_status"),
            "counts": counts,
            "checks": checks,
        })

    # Conservation des résultats individuels de conformité.
    compliance_results = []
    for item in comp.get("results", []):
        result = dict(item)
        if not result.get("detail"):
            result["detail"] = (
                result.get("message")
                or result.get("reason")
                or "Détail non fourni par la règle."
            )
        compliance_results.append(result)

    generated_at = datetime.now(timezone.utc)
    stamp = generated_at.strftime("%Y%m%dT%H%M%SZ")

    report = {
        "schema_version": "1.1",
        "project": "NCA-R",
        "generated_at": generated_at.isoformat(),
        "note": (
            "Les rapports d'audit et de conformité sont générés à partir "
            "des dernières configurations sauvegardées localement. "
            "La section Sauvegarde présente le dernier état enregistré. "
            "Cette commande ne lance aucune nouvelle sauvegarde réseau."
        ),
        "backup": backup_data,
        "security_audit": security_reports,
        "compliance": {
            "report": str(comp_path),
            "generated_at": comp.get("generated_at"),
            "source_revision": (
                comp.get("source", {}).get("revision")
                if isinstance(comp.get("source"), dict)
                else None
            ),
            "summary": comp.get("summary", {}),
            "rules": comp.get("rules", []),
            "results": compliance_results,
        },
        "audit_report": str(audit_path),
    }

    out_dir = p.data_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(out_dir, 0o700)

    stem = f"NCA-R_rapport_complet_{stamp}"
    json_path = out_dir / f"{stem}.json"

    try:
        json_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.chmod(json_path, 0o600)

        html_path, pdf_path = export_report(report, out_dir, stem)

    except Exception as error:
        print(f"ERREUR DE GÉNÉRATION DES EXPORTS : {error}", file=sys.stderr)
        return 1

    print("\\nRAPPORT CONSOLIDÉ GÉNÉRÉ AVEC SUCCÈS")
    print("=" * 43)
    print("JSON :", json_path)
    print("HTML :", html_path)
    print("PDF  :", pdf_path)
    print("\\nLes trois formats utilisent les mêmes données.")
    print(
        "Aucune nouvelle sauvegarde n'a été lancée. "
        "Les dates affichées proviennent du dernier état enregistré."
    )
    return 0


def main() -> int:
    # Route project-management commands to their dedicated CLI.
    argv = sys.argv[1:]
    if argv and argv[0] == "project":
        from nca_platform.project_cli import main as project_main
        return project_main(argv[1:])

    # Preserve the existing NCA-R command parser.
    parser = FrenchArgumentParser(
        prog="nca",
        description=(
            "NCA-R — Assurance et récupération "
            "des configurations réseau"
        ),
        epilog=(
            "Exemples : nca -b | nca -b R1 | nca -s | "
            "nca -c | nca -d R1 | nca -R -F"
        ),
    )

    group = parser.add_mutually_exclusive_group()

    group.add_argument(
        "-b", "--backup",
        nargs="?",
        const="ALL",
        metavar="ÉQUIPEMENT",
        help=(
            "Sauvegarder tous les équipements ou un seul ; "
            "demande le mot de passe Vault."
        ),
    )
    group.add_argument(
        "-s", "--security-audit",
        action="store_true",
        help="Auditer les dernières configurations sauvegardées.",
    )
    group.add_argument(
        "-c", "--compliance",
        action="store_true",
        help="Exécuter les contrôles NET-004, NET-005 et NET-006.",
    )
    group.add_argument(
        "-d", "--history",
        metavar="ÉQUIPEMENT",
        help="Afficher l'état des sauvegardes et l'historique Git.",
    )
    group.add_argument(
        "-r", "--recovery",
        metavar="ÉQUIPEMENT",
        help="Générer un plan de récupération à valider manuellement.",
    )
    group.add_argument(
        "-R", "--report",
        action="store_true",
        help="Générer le rapport consolidé avec l'option -F.",
    )
    group.add_argument(
        "--diff",
        metavar="ÉQUIPEMENT",
        help="Comparer deux versions de configuration.",
    )

    parser.add_argument(
        "-F", "--full",
        action="store_true",
        help=(
            "Avec -R, générer les rapports Audit et Conformité "
            "et réunir les dernières données de sauvegarde."
        ),
    )
    parser.add_argument(
        "--vault-password-file",
        help="Fichier facultatif contenant le mot de passe Ansible Vault.",
    )
    parser.add_argument(
        "--baseline",
        help="Fichier de référence (chemin relatif au projet).",
    )
    parser.add_argument(
        "--current",
        help="Fichier actuel (chemin relatif au projet).",
    )
    parser.add_argument(
        "--from-commit",
        help="Empreinte complète du commit de référence.",
    )
    parser.add_argument(
        "--to-commit",
        help="Empreinte complète du commit cible.",
    )
    parser.add_argument(
        "-v", "--version",
        action="version",
        version="NCA-R — version 0.1.0",
        help="Afficher la version du programme et quitter.",
    )

    args = parser.parse_args()

    if args.full and not args.report:
        parser.error("-F doit être utilisé avec -R.")

    if args.report and not args.full:
        parser.error("Utilisez -R -F pour générer le rapport consolidé.")

    if args.recovery and not (args.baseline and args.current):
        parser.error(
            "-r ÉQUIPEMENT nécessite --baseline CHEMIN et --current CHEMIN."
        )

    if (args.baseline or args.current) and not args.recovery:
        parser.error("--baseline et --current sont réservés à l'option -r.")

    if args.from_commit or args.to_commit:
        if not (
            args.from_commit
            and args.to_commit
            and (args.history or args.diff)
        ):
            parser.error(
                "La comparaison nécessite un équipement, "
                "--from-commit et --to-commit."
            )

    try:
        if args.backup is not None:
            return backup(args.backup, args.vault_password_file)

        if args.security_audit:
            return audit()[0]

        if args.compliance:
            compliance()
            return 0

        if args.history:
            if args.from_commit:
                return diff(
                    args.history,
                    args.from_commit,
                    args.to_commit,
                )
            return history(args.history)

        if args.diff:
            if not (args.from_commit and args.to_commit):
                parser.error(
                    "--diff nécessite --from-commit et --to-commit."
                )
            return diff(
                args.diff,
                args.from_commit,
                args.to_commit,
            )

        if args.recovery:
            return recovery(
                args.recovery,
                args.baseline,
                args.current,
            )

        if args.report:
            return full_report()

    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"ERREUR NCA-R : {error}", file=sys.stderr)
        return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
