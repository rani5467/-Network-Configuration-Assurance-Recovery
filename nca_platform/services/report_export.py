"""Génération des rapports consolidés NCA-R en HTML et PDF."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    LongTable,
    HRFlowable,
)


STATUS_FR = {
    "SUCCESS": "RÉUSSIE",
    "FAILED_LAST_ATTEMPT": "ÉCHEC DE LA DERNIÈRE TENTATIVE",
    "HISTORY_ERROR": "ERREUR D'HISTORIQUE",
    "MISSING": "ABSENTE",
    "PASS": "CONFORME",
    "FAIL": "NON CONFORME",
    "MANUAL_REVIEW": "À VÉRIFIER MANUELLEMENT",
    "NOT_APPLICABLE": "NON APPLICABLE",
    "UNKNOWN": "INCONNU",
    "UNSUPPORTED": "NON PRIS EN CHARGE",
    "FRESH": "À JOUR",
    "STALE": "PÉRIMÉE",
    "AVAILABLE": "DISPONIBLE",
    "MISSING_EVIDENCE": "PREUVE ABSENTE",
}

STATUS_COLORS = {
    "SUCCESS": "#16804A",
    "PASS": "#16804A",
    "FRESH": "#16804A",
    "FAIL": "#C0392B",
    "FAILED_LAST_ATTEMPT": "#C0392B",
    "HISTORY_ERROR": "#C0392B",
    "STALE": "#C27C0E",
    "MANUAL_REVIEW": "#C27C0E",
    "MISSING": "#C0392B",
    "UNKNOWN": "#65758B",
    "NOT_APPLICABLE": "#65758B",
    "UNSUPPORTED": "#65758B",
}


def _status(value):
    key = str(value or "UNKNOWN")
    return STATUS_FR.get(key, key)


def _date(value):
    if not value:
        return "Non disponible"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%d/%m/%Y à %H:%M UTC")
    except (ValueError, TypeError):
        return str(value)


def _text(value, default="Non renseigné"):
    if value is None or value == "":
        return default
    return str(value)



DETAILS_FR = {
    "SSH version 2 is explicitly configured.":
        "La version 2 de SSH est explicitement configurée.",

    "All detected VTY blocks explicitly permit SSH without Telnet.":
        "Tous les blocs VTY détectés autorisent SSH sans autoriser Telnet.",

    "All detected VTY blocks use a validated local or AAA authentication method.":
        "Tous les blocs VTY détectés utilisent une méthode d'authentification locale ou AAA validée.",

    "All detected VTY blocks have an idle timeout of 600 seconds or less.":
        "Le délai d'inactivité de chaque bloc VTY détecté est inférieur ou égal à 600 secondes.",

    "Explicit validated authentication is configured on all detected con lines.":
        "Une méthode d'authentification validée est explicitement configurée sur toutes les lignes console détectées.",

    "AAA login method lists are not configured; line authentication is checked separately.":
        "Aucune liste de méthodes d'authentification AAA n'est configurée. L'authentification des lignes est vérifiée séparément.",

    "An enable secret is configured. Its strength is not assessed.":
        "Un secret enable est configuré. Sa robustesse n'est pas évaluée.",

    "Interface Vlan99 was not found.":
        "L'interface Vlan99 est introuvable dans la configuration.",

    "No switchport mode trunk interfaces were found.":
        "Aucune interface configurée en mode trunk n'a été détectée.",

    "No SNMP community was found, but SNMPv3 users cannot be confirmed from running-config. Capture 'show snmp user'; provide the output as audit/evidence/<device>.show-snmp-user.txt.":
        "Aucune communauté SNMP n'a été trouvée. Toutefois, la présence d'utilisateurs SNMPv3 ne peut pas être confirmée à partir de running-config. Exécuter « show snmp user » et enregistrer le résultat dans « audit/evidence/<device>.show-snmp-user.txt ».",

    "Neither HTTP nor HTTPS management server is explicitly enabled.":
        "Aucun serveur d'administration HTTP ou HTTPS n'est explicitement activé.",

    "Local buffered logging is configured, but no remote syslog host was detected.":
        "La journalisation locale en mémoire tampon est configurée, mais aucun serveur Syslog distant n'a été détecté.",

    "ACL definitions and at least one application point were detected. Rule correctness requires detailed review.":
        "Des ACL ainsi qu'au moins un point d'application ont été détectés. La validité des règles nécessite une vérification détaillée.",

    "No enable secret was detected. Confirm the privileged EXEC access policy.":
        "Aucun secret enable n'a été détecté. Vérifier la politique d'accès au mode privilégié EXEC.",

    "SVI Vlan99 exists, but VLAN database status is not confirmed.":
        "L'interface virtuelle SVI Vlan99 existe, mais l'état du VLAN dans la base de données n'est pas confirmé.",

    "Plain HTTP management server is enabled. HTTPS availability does not disable HTTP. Confirm whether HTTP is required and disable it if unnecessary.":
        "Le serveur d'administration HTTP non chiffré est activé. La disponibilité de HTTPS ne désactive pas HTTP. Vérifier si HTTP est nécessaire et le désactiver dans le cas contraire.",

    "No buffered logging or remote syslog host was detected.":
        "Aucune journalisation en mémoire tampon ni aucun serveur Syslog distant n'ont été détectés.",

    "No ACL definitions were detected. Confirm whether access filtering is required by the network policy.":
        "Aucune définition d'ACL n'a été détectée. Vérifier si un filtrage des accès est exigé par la politique réseau.",

    "Explicit trunk mode matches Network Intent.":
        "Le mode trunk explicitement configuré correspond au référentiel de configuration réseau.",

    "Configured allowed VLANs exactly match Network Intent.":
        "La liste des VLAN autorisés correspond exactement au référentiel de configuration réseau.",

    "Configured native VLAN matches Network Intent.":
        "Le VLAN natif configuré correspond au référentiel de configuration réseau.",
}


def _detail_fr(value):
    """Traduit les descriptions connues sans modifier les identifiants techniques."""

    if value is None or value == "":
        return "Non renseigné"

    raw = str(value)

    if raw in DETAILS_FR:
        return DETAILS_FR[raw]

    # Authentification des lignes auxiliaire et console.
    for line_name in ("aux 0", "con 0"):
        prefix = f"line {line_name}: authentication is not configured;"
        if raw.startswith(prefix):
            line_type = "auxiliaire" if line_name == "aux 0" else "console"
            return (
                f"Sur la ligne {line_type} « line {line_name} », aucune "
                "authentification n'est configurée. Configurer « login local » "
                "ou « login authentication <list> »."
            )

    # Comptes utilisateurs locaux et types de secrets acceptés.
    count_marker = " local user account(s) use accepted secret types "
    count_suffix = ". Password strength and account necessity are not assessed."

    if raw.startswith("All ") and count_marker in raw and raw.endswith(count_suffix):
        remainder = raw[4:]
        count, accepted = remainder.split(count_marker, 1)
        accepted = accepted[:-len(count_suffix)]

        if count == "1":
            return (
                f"Le compte utilisateur local utilise le type de secret accepté "
                f"{accepted}. La robustesse du mot de passe et la nécessité de "
                "ce compte ne sont pas évaluées."
            )

        return (
            f"Les {count} comptes utilisateurs locaux utilisent les types de "
            f"secrets acceptés {accepted}. La robustesse des mots de passe et "
            "la nécessité de ces comptes ne sont pas évaluées."
        )

    # Secret de type 5 (MD5) associé à un compte.
    type5_suffix = (
        ": Type 5 (MD5) secret is legacy; migrate to an accepted type where supported"
    )
    if raw.endswith(type5_suffix):
        username = raw[:-len(type5_suffix)]
        return (
            f"Le secret de type 5 (MD5) du compte « {username} » est obsolète. "
            "Le remplacer par un type accepté lorsque l'équipement le permet."
        )

    # Liste dynamique des interfaces trunk et VLAN autorisés.
    trunk_prefix = "Trunk interfaces "
    trunk_separator = " explicitly allow only VLANs "

    if raw.startswith(trunk_prefix) and trunk_separator in raw and raw.endswith("."):
        interfaces, vlans = raw[len(trunk_prefix):].split(trunk_separator, 1)
        interfaces = interfaces.replace("interface ", "")
        vlans = vlans[:-1]
        return (
            f"Les interfaces trunk {interfaces} autorisent explicitement "
            f"uniquement les VLAN {vlans}."
        )

    # Ne pas altérer une description inconnue.
    return raw



CHANGE_TYPE_FR = {
    "CONFIGURATION_CHANGED": "MODIFICATION DE CONFIGURATION",
    "METADATA_ONLY": "MÉTADONNÉES UNIQUEMENT",
    "NO_CHANGE": "AUCUNE DIFFÉRENCE",
    "INSUFFICIENT_HISTORY": "HISTORIQUE INSUFFISANT",
    "COMPARISON_UNAVAILABLE": "COMPARAISON INDISPONIBLE",
}


def _comparison_explanation(change_type):
    explanations = {
        "CONFIGURATION_CHANGED":
            "Des lignes de configuration diffèrent entre les deux versions. "
            "Les lignes présentées ci-dessous proviennent d'une comparaison "
            "expurgée des valeurs sensibles.",

        "METADATA_ONLY":
            "Seules des métadonnées, telles que la date ou la taille indiquée "
            "par l'équipement, ont changé. Aucune commande de configuration "
            "ajoutée ou supprimée n'a été détectée.",

        "NO_CHANGE":
            "Aucune différence de configuration ou de métadonnées n'a été détectée.",

        "INSUFFICIENT_HISTORY":
            "Deux versions sauvegardées sont nécessaires pour effectuer une comparaison. "
            "L'historique disponible est insuffisant.",

        "COMPARISON_UNAVAILABLE":
            "La comparaison n'a pas pu être effectuée. Consulter les journaux "
            "de NCA-R pour identifier la cause.",
    }
    return explanations.get(change_type, explanations["COMPARISON_UNAVAILABLE"])


def _comparison_line_rows(lines):
    rows = []
    for line in lines or []:
        if not line or line[0] not in "+-":
            continue
        rows.append([
            "Ajoutée" if line[0] == "+" else "Supprimée",
            line[1:].strip(),
        ])
    return rows


def _html_status(value):
    key = str(value or "UNKNOWN")
    color = STATUS_COLORS.get(key, "#65758B")
    label = escape(_status(key))
    return (
        f'<span class="status" style="--status-color:{color}">'
        f'{label}</span>'
    )


def _html_table(headers, rows):
    head = "".join(f"<th>{escape(str(item))}</th>" for item in headers)
    body = []
    for row in rows:
        cells = "".join(f"<td>{cell}</td>" for cell in row)
        body.append(f"<tr>{cells}</tr>")
    if not body:
        body.append(
            f'<tr><td colspan="{len(headers)}" class="empty">'
            "Aucune donnée disponible</td></tr>"
        )
    return (
        '<div class="table-wrap"><table><thead><tr>'
        + head
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


def build_html(report):
    """Construit le rapport HTML autonome à partir du rapport consolidé."""

    generated = _date(report.get("generated_at"))

    backup_rows = []
    for device, item in sorted(report.get("backup", {}).items()):
        backup_rows.append([
            escape(str(device)),
            _html_status(item.get("status")),
            escape(_date(item.get("last_success_at"))),
            escape(_date(item.get("last_change_at"))),
            _html_status(item.get("freshness", {}).get("status"))
            if isinstance(item.get("freshness"), dict)
            else "Non disponible",
            _html_status(item.get("snmp_evidence")),
            escape(str(item.get("version_count", "Non disponible"))),
        ])

    comparison_sections = []
    for device, backup_item in sorted(report.get("backup", {}).items()):
        comparison = backup_item.get("comparison") or {}
        change_type = comparison.get("change_type", "COMPARISON_UNAVAILABLE")
        label = escape(CHANGE_TYPE_FR.get(change_type, "COMPARAISON INDISPONIBLE"))
        explanation = escape(_comparison_explanation(change_type))

        if comparison.get("status") != "AVAILABLE":
            message = (
                '<p class="comparison-note">'
                + explanation
                + "</p>"
            )
            comparison_sections.append(
                f'<article class="device-report"><h3>{escape(str(device))} — '
                f'{label}</h3>{message}</article>'
            )
            continue

        previous = comparison.get("previous_version") or {}
        current = comparison.get("current_version") or {}
        summary = comparison.get("summary") or {}

        version_rows = [
            [
                "Précédente",
                escape(_date(previous.get("timestamp"))),
                escape(str(previous.get("short_commit") or "Non disponible")),
            ],
            [
                "Actuelle",
                escape(_date(current.get("timestamp"))),
                escape(str(current.get("short_commit") or "Non disponible")),
            ],
        ]

        metric_rows = [[
            escape(str(summary.get("added_lines", 0))),
            escape(str(summary.get("removed_lines", 0))),
            escape(str(summary.get("metadata_added_lines", 0))),
            escape(str(summary.get("metadata_removed_lines", 0))),
            escape(str(summary.get("redacted_values", 0))),
        ]]

        metadata_rows = [
            [escape(kind), escape(detail)]
            for kind, detail in _comparison_line_rows(
                comparison.get("metadata_changes")
            )
        ]

        configuration_rows = [
            [escape(kind), f'<code>{escape(detail)}</code>']
            for kind, detail in _comparison_line_rows(
                comparison.get("configuration_changes")
            )
        ]

        details = (
            _html_table(
                ["Opération", "Métadonnée retournée par l'équipement"],
                metadata_rows,
            )
            if metadata_rows else
            "<p>Aucune modification de métadonnées détectée.</p>"
        )

        configuration_details = (
            _html_table(["Opération", "Ligne de configuration"], configuration_rows)
            if configuration_rows else
            "<p>Aucune commande de configuration ajoutée ou supprimée.</p>"
        )

        redaction_note = (
            "<p class=\"comparison-note\">Le nombre de valeurs masquées "
            "correspond aux occurrences expurgées dans les deux configurations "
            "comparées. Il ne représente pas nécessairement des secrets modifiés.</p>"
        )

        truncation_note = (
            '<p class="comparison-note">Attention : le diff a été tronqué '
            'par la limite de sécurité du moteur de comparaison.</p>'
            if summary.get("diff_truncated") else ""
        )

        comparison_sections.append(
            f'<article class="device-report">'
            f'<h3>{escape(str(device))} — {label}</h3>'
            f'<p>{explanation}</p>'
            f'<h4>Versions comparées</h4>'
            + _html_table(
                ["Version", "Date", "Identifiant Git"],
                version_rows,
            )
            + '<h4>Résumé des différences</h4>'
            + _html_table(
                [
                    "Ajouts configuration",
                    "Suppressions configuration",
                    "Métadonnées ajoutées",
                    "Métadonnées supprimées",
                    "Valeurs masquées",
                ],
                metric_rows,
            )
            + '<h4>Différences de métadonnées</h4>'
            + details
            + '<h4>Modifications de configuration</h4>'
            + configuration_details
            + redaction_note
            + truncation_note
            + "</article>"
        )

    comparison_sections_html = (
        "".join(comparison_sections)
        or "<p>Aucune comparaison de sauvegarde disponible.</p>"
    )

    audit_sections = []
    for device_report in report.get("security_audit", []):
        device = escape(str(device_report.get("device", "Équipement")))
        overall = _html_status(device_report.get("overall_status"))
        checks = device_report.get("checks", [])

        rows = []
        for check in checks:
            rows.append([
                escape(str(check.get("rule", ""))),
                _html_status(check.get("status")),
                escape(_detail_fr(check.get("detail"))),
            ])

        audit_sections.append(
            f'<article class="device-report">'
            f'<h3>{device} — {overall}</h3>'
            + _html_table(["Contrôle", "Résultat", "Détail"], rows)
            + "</article>"
        )

    compliance = report.get("compliance", {})
    compliance_summary = compliance.get("summary") or {}
    compliance_counts = compliance_summary.get("counts") or {}

    count_items = "".join(
        f'<div class="metric"><strong>{int(count)}</strong>'
        f'<span>{escape(_status(status))}</span></div>'
        for status, count in compliance_counts.items()
    )

    compliance_rows = []
    for item in compliance.get("results", []):
        compliance_rows.append([
            escape(str(item.get("rule", ""))),
            escape(str(item.get("device", ""))),
            escape(str(item.get("interface", ""))),
            _html_status(item.get("status")),
            escape(_detail_fr(item.get("detail", item.get("message")))),
        ])

    audit_totals = {}
    for device_report in report.get("security_audit", []):
        for status, count in (device_report.get("counts") or {}).items():
            audit_totals[status] = audit_totals.get(status, 0) + count

    audit_metrics = "".join(
        f'<div class="metric"><strong>{count}</strong>'
        f'<span>{escape(_status(status))}</span></div>'
        for status, count in audit_totals.items()
    )

    note = escape(_text(report.get("note")))
    compliance_revision = escape(
        str(compliance.get("source_revision") or "Non renseignée")
    )

    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rapport consolidé NCA-R</title>
<style>
:root {{
  color-scheme: light;
  --navy:#14243a; --blue:#245b8f; --pale:#edf3f8;
  --line:#dbe3eb; --text:#243447; --muted:#627286;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; background:#eef2f6; color:var(--text);
  font-family:Arial,Helvetica,sans-serif; line-height:1.5;
}}
main {{ max-width:1180px; margin:32px auto; padding:0 22px; }}
header {{
  background:linear-gradient(130deg,#14243a,#245b8f);
  color:white; padding:38px; border-radius:14px;
}}
header .eyebrow {{ letter-spacing:2px; font-size:12px; opacity:.8; }}
h1 {{ margin:10px 0; font-size:30px; }}
header p {{ margin:5px 0; opacity:.9; }}
section,.notice {{
  background:white; margin:22px 0; padding:25px;
  border:1px solid var(--line); border-radius:12px;
}}
h2 {{ color:var(--navy); margin-top:0; font-size:21px; }}
h3 {{ color:var(--blue); margin:22px 0 10px; }}
.notice {{ border-left:5px solid #c27c0e; }}
.table-wrap {{ overflow-x:auto; margin-top:12px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th {{ background:var(--navy); color:white; text-align:left; }}
th,td {{ border:1px solid var(--line); padding:10px; vertical-align:top; }}
tbody tr:nth-child(even) {{ background:#f7f9fb; }}
.status {{
  display:inline-block; color:var(--status-color);
  background:color-mix(in srgb,var(--status-color) 11%, white);
  border-radius:20px; padding:3px 9px; font-size:11px;
  font-weight:bold; white-space:normal;
}}
.metrics {{ display:flex; gap:12px; flex-wrap:wrap; margin:12px 0; }}
.metric {{
  background:var(--pale); border:1px solid var(--line);
  border-radius:9px; padding:12px 17px; min-width:110px;
}}
.metric strong {{ display:block; font-size:22px; color:var(--navy); }}
.metric span {{ color:var(--muted); font-size:11px; }}
.device-report {{ margin-top:20px; }}
.empty {{ text-align:center; color:var(--muted); }}
footer {{ text-align:center; color:var(--muted); padding:20px; font-size:12px; }}
code {{ overflow-wrap:anywhere; }}
@media print {{
  body {{ background:white; }}
  main {{ max-width:none; margin:0; padding:0; }}
  header {{ border-radius:0; print-color-adjust:exact; }}
  section,.notice {{ break-inside:auto; box-shadow:none; }}
  table {{ font-size:10px; }}
  tr {{ break-inside:avoid; }}
}}
</style>
</head>
<body>
<main>
<header>
  <div class="eyebrow">NCA-R · ASSURANCE ET RÉCUPÉRATION DES CONFIGURATIONS RÉSEAU</div>
  <h1>Rapport technique consolidé</h1>
  <p>Assurance des configurations réseau, audit de sécurité et conformité</p>
  <p>Généré le : {escape(generated)}</p>
</header>

<div class="notice">
  <strong>Portée du rapport</strong><br>{note}
</div>

<section>
<h2>1. État des sauvegardes</h2>
{_html_table(
    ["Équipement", "Sauvegarde", "Dernier succès", "Dernier changement",
     "Fraîcheur", "Preuve SNMP", "Versions Git"],
    backup_rows
)}
</section>

<section>
<h2>2. Historique et comparaison des sauvegardes</h2>
{comparison_sections_html}
<p>Les valeurs sensibles sont masquées dans les comparaisons.</p>
</section>

<section>
<h2>3. Synthèse de l'audit de sécurité</h2>
<div class="metrics">{audit_metrics or '<span>Aucun résultat</span>'}</div>
{''.join(audit_sections) or '<p>Aucun rapport d’audit disponible.</p>'}
</section>

<section>
<h2>4. Contrôle de conformité réseau</h2>
<p>
Interfaces vérifiées :
<strong>{int(compliance_summary.get("interfaces_checked", 0))}</strong>
&nbsp; | &nbsp;
Contrôles effectués :
<strong>{int(compliance_summary.get("total", 0))}</strong>
</p>
<p>Révision Git source : <code>{compliance_revision}</code></p>
<div class="metrics">{count_items or '<span>Aucun résultat</span>'}</div>
{_html_table(
    ["Règle", "Équipement", "Interface", "Résultat", "Détail"],
    compliance_rows
)}
<p>Règles évaluées :
{escape(", ".join(compliance.get("rules") or []))}
</p>
</section>

<section>
<h2>5. Limites et précautions</h2>
<ul>
<li>Le rapport repose sur les dernières configurations sauvegardées localement.</li>
<li>La génération du rapport ne lance pas de nouvelle sauvegarde réseau.</li>
<li>Un résultat « À vérifier manuellement » nécessite une vérification par l'administrateur.</li>
<li>Un résultat conforme ne constitue pas une garantie de sécurité exhaustive.</li>
<li>L'assistant de récupération prépare une proposition ; il ne déploie aucune configuration.</li>
</ul>
</section>

<footer>
NCA-R — Rapport généré automatiquement · Document interne
</footer>
</main>
</body>
</html>"""


def _register_fonts():
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

    if not Path(regular).is_file() or not Path(bold).is_file():
        raise RuntimeError(
            "Polices DejaVu Sans introuvables ; impossible de garantir "
            "l'affichage des caractères français dans le PDF."
        )

    registered = set(pdfmetrics.getRegisteredFontNames())
    if "NCA-DejaVu" not in registered:
        pdfmetrics.registerFont(TTFont("NCA-DejaVu", regular))
    if "NCA-DejaVu-Bold" not in registered:
        pdfmetrics.registerFont(TTFont("NCA-DejaVu-Bold", bold))


def _pdf_text(value):
    text = _text(value)
    return xml_escape(text).replace("\n", "<br/>")


def _pdf_table(headers, rows, widths, styles):
    cell_style = styles["table_cell"]
    header_style = styles["table_header"]

    data = [[Paragraph(_pdf_text(item), header_style) for item in headers]]
    for row in rows:
        data.append([
            cell if isinstance(cell, Paragraph)
            else Paragraph(_pdf_text(cell), cell_style)
            for cell in row
        ])

    table = LongTable(
        data,
        colWidths=widths,
        repeatRows=1,
        hAlign="LEFT",
        splitByRow=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14243a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dbe3eb")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white, colors.HexColor("#f2f5f8")
        ]),
    ]))
    return table


def build_pdf(report, output_path):
    """Construit un rapport avec synthèse administrateur et annexes techniques."""

    from reportlab.platypus import PageBreak

    _register_fonts()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
        title="Rapport de supervision et d'assurance réseau - NCA-R",
        author="NCA-R",
        subject="Synthèse administrateur, sauvegardes, audit et conformité",
    )

    sample = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "NCANewTitle", parent=sample["Title"],
            fontName="NCA-DejaVu-Bold", fontSize=20,
            leading=25, textColor=colors.HexColor("#14243a"),
            alignment=TA_CENTER, spaceAfter=5,
        ),
        "subtitle": ParagraphStyle(
            "NCANewSubtitle", parent=sample["Normal"],
            fontName="NCA-DejaVu", fontSize=9,
            leading=13, alignment=TA_CENTER,
            textColor=colors.HexColor("#52657a"), spaceAfter=7,
        ),
        "h1": ParagraphStyle(
            "NCANewH1", parent=sample["Heading1"],
            fontName="NCA-DejaVu-Bold", fontSize=13,
            leading=17, textColor=colors.HexColor("#245b8f"),
            spaceBefore=9, spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "NCANewH2", parent=sample["Heading2"],
            fontName="NCA-DejaVu-Bold", fontSize=10,
            leading=13, textColor=colors.HexColor("#245b8f"),
            spaceBefore=7, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "NCANewBody", parent=sample["BodyText"],
            fontName="NCA-DejaVu", fontSize=8,
            leading=11, spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "NCANewSmall", parent=sample["BodyText"],
            fontName="NCA-DejaVu", fontSize=6.8,
            leading=9, spaceAfter=3,
        ),
        "metric": ParagraphStyle(
            "NCANewMetric", parent=sample["BodyText"],
            fontName="NCA-DejaVu", fontSize=8,
            leading=12, alignment=TA_CENTER,
        ),
        "table_cell": ParagraphStyle(
            "NCANewCell", parent=sample["BodyText"],
            fontName="NCA-DejaVu", fontSize=6.3,
            leading=8,
        ),
        "table_header": ParagraphStyle(
            "NCANewHeader", parent=sample["BodyText"],
            fontName="NCA-DejaVu-Bold", fontSize=6.2,
            leading=8, textColor=colors.white,
        ),
    }

    story = []
    backup_data = report.get("backup", {})
    audit_reports = report.get("security_audit", [])
    compliance = report.get("compliance", {})
    compliance_summary = compliance.get("summary") or {}
    compliance_counts = compliance_summary.get("counts") or {}

    # ---------------------------------------------------------
    # PAGE 1 — SYNTHÈSE DESTINÉE À L'ADMINISTRATEUR
    # ---------------------------------------------------------

    story.append(Paragraph("NCA-R", styles["title"]))
    story.append(Paragraph(
        "Rapport de supervision et d'assurance réseau",
        styles["title"],
    ))
    story.append(Paragraph(
        "Synthèse pour l'administrateur",
        styles["subtitle"],
    ))
    story.append(HRFlowable(
        width="100%", thickness=1.2,
        color=colors.HexColor("#245b8f"),
    ))
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph(
        f"<b>Projet :</b> {_pdf_text(report.get('project', 'NCA-R'))}"
        f"&nbsp;&nbsp;&nbsp; <b>Généré le :</b> {_pdf_text(_date(report.get('generated_at')))}",
        styles["body"],
    ))
    story.append(Paragraph(
        "Ce rapport analyse les dernières configurations sauvegardées "
        "localement. Sa génération ne lance pas de nouvelle sauvegarde "
        "sur les équipements.",
        styles["body"],
    ))

    total_devices = len(backup_data)
    successful_backups = sum(
        item.get("status") == "SUCCESS"
        for item in backup_data.values()
    )
    stale_devices = [
        name for name, item in backup_data.items()
        if (item.get("freshness") or {}).get("status") == "STALE"
    ]
    nonconforming_devices = [
        item.get("device", "Équipement")
        for item in audit_reports
        if item.get("overall_status") == "FAIL"
    ]
    manual_review_count = sum(
        check.get("status") == "MANUAL_REVIEW"
        for item in audit_reports
        for check in item.get("checks", [])
    )
    changed_devices = [
        name for name, item in backup_data.items()
        if (item.get("comparison") or {}).get("change_type")
        == "CONFIGURATION_CHANGED"
    ]

    compliance_passed = int(
        compliance_counts.get("PASS", compliance_counts.get("CONFORME", 0))
    )
    compliance_total = int(
        compliance_summary.get("total", sum(compliance_counts.values()))
    )

    metrics = [
        ("SAUVEGARDES RÉUSSIES", f"{successful_backups}/{total_devices}"),
        ("SAUVEGARDES PÉRIMÉES", str(len(stale_devices))),
        ("ÉQUIPEMENTS AVEC ÉCARTS", str(len(nonconforming_devices))),
        ("CONFORMITÉ RÉSEAU", f"{compliance_passed}/{compliance_total}"),
    ]

    metric_cells = [
        [
            Paragraph(
                f"<b>{value}</b><br/>{label}",
                styles["metric"],
            )
            for label, value in metrics[:2]
        ],
        [
            Paragraph(
                f"<b>{value}</b><br/>{label}",
                styles["metric"],
            )
            for label, value in metrics[2:]
        ],
    ]

    metric_table = Table(
        metric_cells,
        colWidths=[250, 250],
        hAlign="LEFT",
    )
    metric_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#edf3f8")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#dbe3eb")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dbe3eb")),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(metric_table)

    story.append(Paragraph("1. État opérationnel des sauvegardes", styles["h1"]))

    backup_rows = []
    for device, item in sorted(backup_data.items()):
        freshness = item.get("freshness") or {}
        latest = item.get("latest_version") or {}
        backup_rows.append([
            device,
            _status(item.get("status")),
            _status(freshness.get("status")) if freshness else "INCONNUE",
            _date(item.get("last_success_at")),
            str(item.get("version_count", 0)),
            latest.get("short_commit") or "Non disponible",
        ])

    story.append(_pdf_table(
        ["Équipement", "Sauvegarde", "Fraîcheur",
         "Dernier succès", "Versions", "Version actuelle"],
        backup_rows,
        [62, 58, 58, 118, 42, 154],
        styles,
    ))

    story.append(Paragraph("2. Modifications détectées", styles["h1"]))

    change_rows = []
    for device, item in sorted(backup_data.items()):
        comparison = item.get("comparison") or {}
        summary = comparison.get("summary") or {}
        change_type = comparison.get("change_type", "COMPARISON_UNAVAILABLE")

        change_rows.append([
            device,
            CHANGE_TYPE_FR.get(change_type, "INDISPONIBLE"),
            str(summary.get("added_lines", 0)),
            str(summary.get("removed_lines", 0)),
        ])

    story.append(_pdf_table(
        ["Équipement", "Résultat de la comparaison",
         "Lignes ajoutées", "Lignes supprimées"],
        change_rows,
        [65, 245, 95, 95],
        styles,
    ))

    story.append(Paragraph(
        "Les lignes ajoutées ou supprimées correspondent aux différences "
        "de configuration après séparation des métadonnées. Les changements "
        "d'horodatage et de taille ne sont pas présentés comme des modifications "
        "de commandes réseau.",
        styles["small"],
    ))

    story.append(Paragraph("3. Actions recommandées", styles["h1"]))

    if stale_devices:
        story.append(Paragraph(
            "<b>Sauvegardes :</b> actualiser les sauvegardes de "
            + _pdf_text(", ".join(stale_devices))
            + " et vérifier leur réussite.",
            styles["body"],
        ))

    failed_by_rule = {}
    manual_by_rule = {}

    for device_report in audit_reports:
        device = str(device_report.get("device", "Équipement"))
        for check in device_report.get("checks", []):
            rule = str(check.get("rule", "CONTRÔLE"))
            status = check.get("status")

            target = failed_by_rule if status == "FAIL" else (
                manual_by_rule if status == "MANUAL_REVIEW" else None
            )
            if target is not None:
                target.setdefault(rule, []).append(device)

    recommendations = {
        "AUX_AUTHENTICATION":
            "Configurer l'authentification de la ligne auxiliaire selon la politique d'accès.",
        "CON_AUTHENTICATION":
            "Configurer l'authentification de la ligne console selon la politique d'accès.",
        "MANAGEMENT_VLAN":
            "Vérifier le VLAN de gestion attendu et corriger sa configuration si nécessaire.",
        "HTTP_MANAGEMENT":
            "Vérifier si HTTP est nécessaire ; sinon, désactiver ce service et privilégier HTTPS.",
    }

    rule_names = {
        "AUX_AUTHENTICATION": "Authentification de la ligne auxiliaire",
        "CON_AUTHENTICATION": "Authentification de la console",
        "MANAGEMENT_VLAN": "VLAN de gestion",
        "HTTP_MANAGEMENT": "Administration HTTP non chiffrée",
        "SNMP_SECURITY": "Sécurité SNMP",
        "LOGGING": "Journalisation",
        "LOCAL_USER_SECRET": "Secrets des comptes locaux",
        "ENABLE_SECRET": "Secret du mode privilégié",
        "ACL_POLICY": "Politique de filtrage par ACL",
    }

    for rule, devices in list(failed_by_rule.items())[:5]:
        rule_label = rule_names.get(rule, rule)
        action = recommendations.get(
            rule,
            "Examiner le contrôle en échec et appliquer la correction adaptée.",
        )
        story.append(Paragraph(
            f"<b>{_pdf_text(rule_label)} ({_pdf_text(rule)}) — {_pdf_text(', '.join(sorted(set(devices))))} :</b> "
            f"{_pdf_text(action)}",
            styles["body"],
        ))

    if manual_review_count:
        review_rules = ", ".join(
            f"{rule_names.get(rule, rule)} ({rule}) — {', '.join(sorted(set(devices)))}"
            for rule, devices in manual_by_rule.items()
        )
        story.append(Paragraph(
            f"<b>Vérifications manuelles :</b> {manual_review_count} contrôle(s) "
            f"nécessitent des preuves ou une validation humaine. "
            f"Contrôles concernés : {_pdf_text(review_rules)}. "
            "Consulter l'annexe B.",
            styles["body"],
        ))

    if compliance_counts.get("FAIL", 0):
        story.append(Paragraph(
            "<b>Conformité :</b> examiner les règles réseau non conformes "
            "et corriger les écarts avant validation.",
            styles["body"],
        ))

    if not stale_devices and not failed_by_rule and not manual_review_count:
        story.append(Paragraph(
            "Aucune action prioritaire n'a été identifiée dans les résultats disponibles.",
            styles["body"],
        ))

    story.append(Paragraph(
        "<b>Interprétation :</b> « NON CONFORME » signifie qu'au moins un "
        "contrôle de sécurité a échoué. Cela ne signifie pas que l'équipement "
        "est en panne ou que le réseau est indisponible. "
        "« À VÉRIFIER MANUELLEMENT » signifie que les preuves disponibles "
        "ne permettent pas une conclusion automatique.",
        styles["small"],
    ))


    # ---------------------------------------------------------
    # ANNEXE A — HISTORIQUE ET COMPARAISON DES SAUVEGARDES
    # ---------------------------------------------------------

    story.append(PageBreak())
    story.append(Paragraph(
        "ANNEXE A — Sauvegardes et historique des configurations",
        styles["h1"],
    ))

    for device_index, (device, item) in enumerate(
        sorted(backup_data.items())
    ):
        if device_index:
            story.append(PageBreak())

        comparison = item.get("comparison") or {}
        change_type = comparison.get("change_type", "COMPARISON_UNAVAILABLE")
        summary = comparison.get("summary") or {}

        story.append(Paragraph(
            f"{_pdf_text(device)} — "
            f"{_pdf_text(CHANGE_TYPE_FR.get(change_type, 'INDISPONIBLE'))}",
            styles["h2"],
        ))

        story.append(Paragraph(
            f"Dernière sauvegarde réussie : {_pdf_text(_date(item.get('last_success_at')))}"
            f" &nbsp; | &nbsp; Dernier changement enregistré : "
            f"{_pdf_text(_date(item.get('last_change_at')))}",
            styles["small"],
        ))

        if comparison.get("status") != "AVAILABLE":
            story.append(Paragraph(
                _pdf_text(_comparison_explanation(change_type)),
                styles["body"],
            ))
            continue

        previous = comparison.get("previous_version") or {}
        current = comparison.get("current_version") or {}

        versions = [
            [
                "Précédente",
                _date(previous.get("timestamp")),
                previous.get("short_commit") or "Non disponible",
            ],
            [
                "Actuelle",
                _date(current.get("timestamp")),
                current.get("short_commit") or "Non disponible",
            ],
        ]

        story.append(_pdf_table(
            ["Version", "Date de sauvegarde", "Identifiant Git court"],
            versions,
            [75, 205, 220],
            styles,
        ))

        story.append(Spacer(1, 2 * mm))

        metrics_row = [[
            str(summary.get("added_lines", 0)),
            str(summary.get("removed_lines", 0)),
            str(summary.get("metadata_added_lines", 0)),
            str(summary.get("metadata_removed_lines", 0)),
            str(summary.get("redacted_values", 0)),
        ]]

        story.append(_pdf_table(
            ["Commandes +", "Commandes -", "Métadonnées +",
             "Métadonnées -", "Occurrences masquées"],
            metrics_row,
            [85, 85, 105, 105, 120],
            styles,
        ))

        metadata_rows = _comparison_line_rows(
            comparison.get("metadata_changes")
        )
        story.append(Paragraph("Différences de métadonnées", styles["small"]))

        if metadata_rows:
            story.append(_pdf_table(
                ["Opération", "Information retournée par l'équipement"],
                metadata_rows,
                [75, 425],
                styles,
            ))
        else:
            story.append(Paragraph(
                "Aucune différence de métadonnées détectée.",
                styles["small"],
            ))

        config_rows = _comparison_line_rows(
            comparison.get("configuration_changes")
        )
        story.append(Paragraph("Différences de configuration", styles["small"]))

        if config_rows:
            story.append(_pdf_table(
                ["Opération", "Ligne de configuration expurgée"],
                config_rows,
                [75, 425],
                styles,
            ))
        else:
            story.append(Paragraph(
                "Aucune commande de configuration ajoutée ou supprimée.",
                styles["small"],
            ))

        story.append(Paragraph(
            "Les valeurs sensibles sont masquées avant comparaison. "
            "Le nombre d'occurrences masquées ne signifie pas que ces secrets "
            "ont été modifiés. Les identifiants Git complets restent disponibles "
            "dans le rapport JSON.",
            styles["small"],
        ))

        if summary.get("diff_truncated"):
            story.append(Paragraph(
                "Attention : la comparaison a été tronquée par la limite "
                "de sécurité du moteur.",
                styles["body"],
            ))

        story.append(Spacer(1, 4 * mm))

    # ---------------------------------------------------------
    # ANNEXE B — AUDIT DE SÉCURITÉ DÉTAILLÉ
    # ---------------------------------------------------------

    story.append(PageBreak())
    story.append(Paragraph(
        "ANNEXE B — Résultats détaillés de l'audit de sécurité",
        styles["h1"],
    ))
    story.append(Paragraph(
        "Un résultat NON CONFORME identifie une règle qui n'est pas satisfaite. "
        "Un résultat À VÉRIFIER MANUELLEMENT nécessite des preuves supplémentaires "
        "ou une validation de l'administrateur.",
        styles["body"],
    ))

    if not audit_reports:
        story.append(Paragraph(
            "Aucun rapport d'audit disponible.",
            styles["body"],
        ))

    for device_report in audit_reports:
        device = _text(device_report.get("device"))
        story.append(Paragraph(
            f"{device} — {_status(device_report.get('overall_status'))}",
            styles["h2"],
        ))

        rows = []
        for check in device_report.get("checks", []):
            rows.append([
                check.get("rule", ""),
                _status(check.get("status")),
                _detail_fr(check.get("detail", "")),
            ])

        story.append(_pdf_table(
            ["Contrôle", "Résultat", "Explication et preuve"],
            rows,
            [85, 105, 310],
            styles,
        ))
        story.append(Spacer(1, 4 * mm))

    # ---------------------------------------------------------
    # ANNEXE C — CONFORMITÉ RÉSEAU
    # ---------------------------------------------------------

    story.append(PageBreak())
    story.append(Paragraph(
        "ANNEXE C — Résultats détaillés de la conformité réseau",
        styles["h1"],
    ))

    story.append(Paragraph(
        f"Interfaces vérifiées : <b>{compliance_summary.get('interfaces_checked', 0)}</b>"
        f" &nbsp; | &nbsp; Contrôles effectués : "
        f"<b>{compliance_summary.get('total', 0)}</b>",
        styles["body"],
    ))

    if compliance_counts:
        story.append(Paragraph(
            "Résultats : " + " · ".join(
                f"{_status(key)} : {value}"
                for key, value in compliance_counts.items()
            ),
            styles["body"],
        ))

    story.append(Paragraph(
        "Règles évaluées : "
        + _pdf_text(", ".join(compliance.get("rules") or [])),
        styles["body"],
    ))

    compliance_rows = []
    for item in compliance.get("results", []):
        compliance_rows.append([
            item.get("rule", ""),
            item.get("device", ""),
            item.get("interface", ""),
            _status(item.get("status")),
            _detail_fr(item.get("detail", item.get("message", ""))),
        ])

    story.append(_pdf_table(
        ["Règle", "Équipement", "Interface", "Résultat", "Explication"],
        compliance_rows,
        [45, 55, 95, 75, 230],
        styles,
    ))

    # ---------------------------------------------------------
    # ANNEXE D — MÉTHODOLOGIE ET LIMITES
    # ---------------------------------------------------------

    story.append(PageBreak())
    story.append(Paragraph(
        "ANNEXE D — Méthodologie et limites",
        styles["h1"],
    ))

    limitations = [
        "Les analyses reposent sur les dernières configurations sauvegardées localement.",
        "La génération du rapport ne lance pas de nouvelle sauvegarde réseau.",
        "La comparaison utilise les versions conservées dans le dépôt Git privé de NCA-R.",
        "Les valeurs sensibles sont masquées dans les différences affichées.",
        "Un résultat conforme ne constitue pas une garantie de sécurité exhaustive.",
        "Un résultat à vérifier manuellement nécessite des preuves complémentaires.",
        "L'assistant de récupération prépare une proposition ; il ne déploie aucune configuration.",
        "Aucune configuration brute Cisco ni aucun mot de passe ne sont inclus dans ce rapport.",
    ]

    for item in limitations:
        story.append(Paragraph("• " + _pdf_text(item), styles["body"]))

    story.append(Paragraph(
        "Sources des résultats",
        styles["h2"],
    ))
    story.append(Paragraph(
        "Les sections de sauvegarde et d'historique utilisent le dépôt Git local "
        "et l'état enregistré des sauvegardes. L'audit de sécurité utilise les "
        "dernières configurations disponibles et les preuves associées. "
        "La conformité réseau évalue les règles définies dans le référentiel "
        "de configuration réseau.",
        styles["body"],
    ))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("NCA-DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            16 * mm, 10 * mm,
            "NCA-R — Rapport de supervision et d'assurance réseau",
        )
        canvas.drawRightString(
            A4[0] - 16 * mm,
            10 * mm,
            f"Page {document.page}",
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    os.chmod(output_path, 0o600)
    return output_path

def export_report(report, output_dir, stem):
    """Génère les versions HTML et PDF du même rapport consolidé."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output_dir, 0o700)

    html_path = output_dir / f"{stem}.html"
    pdf_path = output_dir / f"{stem}.pdf"

    html_path.write_text(build_html(report), encoding="utf-8")
    os.chmod(html_path, 0o600)

    build_pdf(report, pdf_path)

    return html_path, pdf_path
