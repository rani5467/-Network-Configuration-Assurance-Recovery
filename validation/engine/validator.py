import json
from datetime import datetime, timezone

from audit.security_audit import parse_ios_config
from validation.sources.local_git import LocalGitSource
from nca_platform.services.project_config import (
    get_project_paths,
    load_network_intent,
)
from validation.rules.net_004_trunk_mode import validate_net_004
from validation.rules.net_005_trunk_allowed_vlans import validate_net_005
from validation.rules.net_006_native_vlan import validate_net_006


RULES = {
    "NET-004": validate_net_004,
    "NET-005": validate_net_005,
    "NET-006": validate_net_006,
}


def run_validation():
    project_paths = get_project_paths()
    intent = load_network_intent()
    report_dir = project_paths.validation_reports_dir
    scope = intent["validation"]["scope"]

    targets = {}
    for item in intent["interfaces"]:
        key = f'{item["device"]}:{item["name"]}'

        if key in scope:
            if key in targets:
                raise ValueError(f"Duplicate interface in Intent: {key}")
            if item.get("mode") != "TRUNK":
                raise ValueError(f"Non-trunk interface in scope: {key}")
            targets[key] = item

    missing = set(scope) - set(targets)
    if missing:
        raise ValueError(f"Intent scope interfaces not found: {sorted(missing)}")

    devices = sorted({item["device"] for item in targets.values()})

    source = LocalGitSource(repo=project_paths.config_history)
    snapshot = source.load_snapshot(devices)
    revision = snapshot["revision"]

    parsed_configs = {}
    for device in devices:
        raw = snapshot["devices"][device]["config"]
        parsed_configs[device] = parse_ios_config(raw)

    results = []

    for key in scope:
        item = targets[key]
        device = item["device"]
        raw = snapshot["devices"][device]["config"]
        source_label = f"local-git:{revision}:{device}"

        for rule_id, validator in RULES.items():
            result = validator(
                parsed_configs[device],
                item,
                raw,
                source_label,
            )
            results.append(result)

    statuses = intent["validation"]["result_states"]

    counts = {
        status: sum(r["status"] == status for r in results)
        for status in statuses
    }

    rule_counts = {}
    for rule_id in RULES:
        rule_results = [r for r in results if r["rule"] == rule_id]
        rule_counts[rule_id] = {
            status: sum(r["status"] == status for r in rule_results)
            for status in statuses
        }

    device_sources = {}
    for device, item in snapshot["devices"].items():
        device_sources[device] = {
            "blob_id": item["blob_id"],
            "latest_change": item["latest_change"],
            "config_bytes": len(item["config"].encode()),
        }

    now = datetime.now(timezone.utc)

    report = {
        "schema_version": "1.1",
        "project": (
            intent.get("project", {}).get("name", "NCA-R")
            if isinstance(intent.get("project"), dict)
            else intent.get("project") or "NCA-R"
        ),
        "rules": list(RULES.keys()),
        "generated_at": now.isoformat(),
        "source": {
            "type": "local-git",
            "revision": revision,
        },
        "device_sources": device_sources,
        "summary": {
            "interfaces_checked": len(scope),
            "total": len(results),
            "counts": counts,
            "by_rule": rule_counts,
        },
        "results": results,
    }

    report_dir.mkdir(parents=True, exist_ok=True)

    report_path = report_dir / (
        f"NCA-R_validation_{now.strftime('%Y%m%dT%H%M%S_%fZ')}.json"
    )

    report_path.write_text(json.dumps(report, indent=2) + "\n")
    report_path.chmod(0o600)

    return report, report_path


if __name__ == "__main__":
    report, path = run_validation()

    print("NCA-R Validation Engine")
    print("Rules:", ", ".join(report["rules"]))
    print("Git revision:", report["source"]["revision"])
    print("Interfaces checked:", report["summary"]["interfaces_checked"])
    print("Total results:", report["summary"]["total"])

    for result in report["results"]:
        print(
            f'{result["rule"]} | '
            f'{result["device"]} {result["interface"]}: '
            f'{result["status"]}'
        )

    print("\nSummary:", report["summary"]["counts"])
    print("By rule:", report["summary"]["by_rule"])
    print("Report:", path)
