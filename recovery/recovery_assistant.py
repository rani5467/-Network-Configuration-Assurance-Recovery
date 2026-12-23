
#!/usr/bin/env python3
"""
Recovery Assistant - Network Configuration Management Project

Compares a current network configuration with a historical baseline.
Generates a reverse diff and a review report.

IMPORTANT:
This tool never connects to devices and never applies configurations.
All recovery actions require administrator review and approval.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys

from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()


def resolve_project_file(value: str) -> Path:
    """Allow input files only from inside the project directory."""

    path = (PROJECT_ROOT / value).resolve()

    try:
        path.relative_to(PROJECT_ROOT)
    except ValueError:
        raise ValueError("Input file must be inside the project directory.")

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {value}")

    return path


def write_private_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.write(content)

    path.chmod(0o600)


def build_recovery_plan(
    device: str,
    baseline_path: Path,
    current_path: Path,
    baseline_hash: str,
    current_hash: str,
    added_lines: int,
    removed_lines: int,
    diff_filename: str,
) -> str:

    timestamp = datetime.now(timezone.utc).isoformat()

    return f"""# Recovery Plan — {device}

## 1. General Information

- Device: {device}
- Generated: {timestamp}
- Project: Network Configuration Backup and Security Audit
- Recovery mode: Assisted / Manual Approval

## 2. Configuration Sources

- Historical baseline: `{baseline_path.relative_to(PROJECT_ROOT)}`
- Current configuration: `{current_path.relative_to(PROJECT_ROOT)}`
- Baseline SHA-256: `{baseline_hash}`
- Current SHA-256: `{current_hash}`

## 3. Difference Summary

- Lines to add to return to baseline: {added_lines}
- Lines to remove to return to baseline: {removed_lines}
- Reverse diff: `{diff_filename}`

## 4. Recovery Procedure

1. Confirm that {device} is the intended device.
2. Verify the historical baseline and its SHA-256 hash.
3. Review every proposed change in the reverse diff.
4. Obtain administrator approval.
5. Prepare a recovery configuration for the administrator.
6. Apply changes only through an authorised procedure.
7. Verify network connectivity and device management.
8. Trigger a new Ansible configuration backup after successful recovery.

## 5. Safety and Approval

- Automatic deployment: DISABLED
- Administrator approval: REQUIRED
- Recovery execution: NOT EXECUTED
- Current device configuration: NOT MODIFIED

Approval status: NOT APPROVED

This document is a recovery proposal, not an executable deployment.
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a reviewed network configuration recovery plan."
    )

    parser.add_argument("--device", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--current", required=True)

    args = parser.parse_args()

    if not DEVICE_PATTERN.fullmatch(args.device):
        print("ERROR: Invalid device name.", file=sys.stderr)
        return 2

    try:
        baseline_path = resolve_project_file(args.baseline)
        current_path = resolve_project_file(args.current)

        baseline_text = baseline_path.read_text(encoding="utf-8")
        current_text = current_path.read_text(encoding="utf-8")

        baseline_hash = sha256_file(baseline_path)
        current_hash = sha256_file(current_path)

        # Reverse direction: current configuration -> historical baseline.
        diff_lines = list(
            difflib.unified_diff(
                current_text.splitlines(keepends=True),
                baseline_text.splitlines(keepends=True),
                fromfile=f"{args.device}-current.cfg",
                tofile=f"{args.device}-baseline.cfg",
                n=3,
            )
        )

        # Count actual changed lines, excluding unified diff headers.
        lines_to_remove = sum(
            1 for line in diff_lines
            if line.startswith("-") and not line.startswith("---")
        )

        lines_to_add = sum(
            1 for line in diff_lines
            if line.startswith("+") and not line.startswith("+++")
        )

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        diff_path = PROJECT_ROOT / "recovery" / (
            f"{args.device}-rollback-{timestamp}.diff"
        )

        report_path = PROJECT_ROOT / "reports" / (
            f"{args.device}-recovery-plan-{timestamp}.md"
        )

        json_path = PROJECT_ROOT / "reports" / (
            f"{args.device}-recovery-plan-{timestamp}.json"
        )

        diff_content = "".join(diff_lines)

        write_private_file(diff_path, diff_content)

        report = build_recovery_plan(
            device=args.device,
            baseline_path=baseline_path,
            current_path=current_path,
            baseline_hash=baseline_hash,
            current_hash=current_hash,
            added_lines=lines_to_add,
            removed_lines=lines_to_remove,
            diff_filename=str(diff_path.relative_to(PROJECT_ROOT)),
        )

        write_private_file(report_path, report)

        metadata = {
            "device": args.device,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "baseline": str(baseline_path.relative_to(PROJECT_ROOT)),
            "current": str(current_path.relative_to(PROJECT_ROOT)),
            "baseline_sha256": baseline_hash,
            "current_sha256": current_hash,
            "lines_to_add": lines_to_add,
            "lines_to_remove": lines_to_remove,
            "diff_file": str(diff_path.relative_to(PROJECT_ROOT)),
            "report_file": str(report_path.relative_to(PROJECT_ROOT)),
            "approval_status": "NOT_APPROVED",
            "execution_status": "NOT_EXECUTED",
            "automatic_deployment": False,
        }

        write_private_file(
            json_path,
            json.dumps(metadata, indent=2) + "\n",
        )

        print("\nRECOVERY ANALYSIS COMPLETED")
        print("--------------------------")
        print(f"Device: {args.device}")
        print(f"Changes to add: {lines_to_add}")
        print(f"Changes to remove: {lines_to_remove}")
        print(f"Diff: {diff_path.relative_to(PROJECT_ROOT)}")
        print(f"Report: {report_path.relative_to(PROJECT_ROOT)}")
        print(f"JSON: {json_path.relative_to(PROJECT_ROOT)}")
        print("Approval: NOT APPROVED")
        print("Deployment: NOT EXECUTED")

        if not diff_lines:
            print("\nNo differences found. Recovery is unnecessary.")

        return 0

    except (ValueError, FileNotFoundError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
