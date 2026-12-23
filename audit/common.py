"""Shared constants and result helpers for the NCA-R security audit."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_MGMT_VLAN = 99
EXPECTED_TRUNK_VLANS = {10, 20, 99, 999}
MAX_VTY_IDLE_SECONDS = 600

VALID_STATUSES = {
    "PASS",
    "FAIL",
    "MANUAL_REVIEW",
    "NOT_APPLICABLE",
}


def result(rule: str, status: str, detail: str) -> dict:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid audit status: {status}")
    return {"rule": rule, "status": status, "detail": detail}
