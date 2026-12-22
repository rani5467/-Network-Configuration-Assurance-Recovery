import difflib
import re

from nca_platform.services.configuration import (
    _git,
    _resolve_device,
)
from validation.sources.local_git import device_config_path


REDACTED = "<SECRET-REDACTED>"
MAX_CONFIG_SIZE = 1_000_000
MAX_DIFF_LINES = 1200

SECRET_PATTERNS = [
    re.compile(
        r"^(\s*snmp-server\s+community\s+)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*username\s+\S+.*?\b(?:secret|password)\s+(?:\d+\s+)?)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*(?:enable\s+)?(?:secret|password)\s+(?:\d+\s+)?)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*.*?\b(?:pre-shared-key|key-string|authentication-key)\s+(?:\d+\s+)?)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*.*?\bpassword\s+(?:\d+\s+)?)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*.*?\bsecret\s+(?:\d+\s+)?)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*crypto\s+\S+\s+key\s+)(\S+)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(\s*.*?\bmd5\s+)(\S+)(.*)$",
        re.IGNORECASE,
    ),
]


def _redact_configuration(content):
    output = []
    redacted_count = 0
    inside_private_key = False
    vtp_digest_continuation = False

    for line in content.splitlines():
        upper = line.upper()

        if "-----BEGIN" in upper and "PRIVATE KEY-----" in upper:
            output.append("<PRIVATE KEY BLOCK REDACTED>")
            redacted_count += 1
            inside_private_key = True
            continue

        if inside_private_key:
            if "-----END" in upper and "PRIVATE KEY-----" in upper:
                inside_private_key = False
            continue

        # Redact the complete VTP MD5 digest line.
        md5_header = re.match(
            r"^(\s*!\s*VTP:\s*MD5\b).*$",
            line,
            re.IGNORECASE,
        )
        if md5_header:
            output.append(md5_header.group(1) + " " + REDACTED)
            redacted_count += 1
            vtp_digest_continuation = True
            continue

        # Redact following VTP lines containing digest byte tokens.
        if vtp_digest_continuation:
            vtp_line = re.match(
                r"^(\s*!\s*VTP:)\s*(.*)$",
                line,
                re.IGNORECASE,
            )
            if vtp_line:
                payload = vtp_line.group(2).strip().lstrip(":").strip()
                tokens = payload.split()

                if tokens and all(
                    re.fullmatch(r"0x[0-9a-fA-F]{2}", token)
                    for token in tokens
                ):
                    output.append(vtp_line.group(1) + " " + REDACTED)
                    redacted_count += 1
                    continue

            vtp_digest_continuation = False

        for pattern in SECRET_PATTERNS:
            def replace_secret(match):
                return (
                    match.group(1)
                    + REDACTED
                    + match.group(3)
                )

            line, count = pattern.subn(replace_secret, line, count=1)
            redacted_count += count

        output.append(line)

    if inside_private_key:
        output.append("<PRIVATE KEY BLOCK REDACTED>")

    return "\n".join(output), redacted_count


def compare_configuration_versions(
    device_id,
    from_commit,
    to_commit,
):
    device = _resolve_device(device_id)
    config_path = device_config_path(device)

    for commit in (from_commit, to_commit):
        if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
            raise ValueError("Invalid commit identifier.")

    valid_commits = set(
        _git(
            "log",
            "--format=%H",
            "HEAD",
            "--",
            config_path,
        ).stdout.splitlines()
    )

    if from_commit not in valid_commits:
        raise ValueError("The selected base version is not valid for this device.")

    if to_commit not in valid_commits:
        raise ValueError("The selected target version is not valid for this device.")

    if from_commit == to_commit:
        raise ValueError("Select two different configuration versions.")

    original = _git(
        "show",
        f"{from_commit}:{config_path}",
    ).stdout

    updated = _git(
        "show",
        f"{to_commit}:{config_path}",
    ).stdout

    if len(original.encode("utf-8")) > MAX_CONFIG_SIZE:
        raise ValueError("Base configuration exceeds the comparison size limit.")

    if len(updated.encode("utf-8")) > MAX_CONFIG_SIZE:
        raise ValueError("Target configuration exceeds the comparison size limit.")

    safe_original, original_redactions = _redact_configuration(original)
    safe_updated, updated_redactions = _redact_configuration(updated)

    diff_lines = list(
        difflib.unified_diff(
            safe_original.splitlines(keepends=True),
            safe_updated.splitlines(keepends=True),
            fromfile=f"{from_commit[:12]} (base)",
            tofile=f"{to_commit[:12]} (target)",
            n=3,
        )
    )

    added = sum(
        line.startswith("+") and not line.startswith("+++")
        for line in diff_lines
    )

    removed = sum(
        line.startswith("-") and not line.startswith("---")
        for line in diff_lines
    )

    truncated = len(diff_lines) > MAX_DIFF_LINES

    if truncated:
        diff_lines = diff_lines[:MAX_DIFF_LINES]
        diff_lines.append(
            "\n... DIFF TRUNCATED: use a narrower version range ...\n"
        )

    return {
        "device_id": device_id,
        "inventory_hostname": device,
        "from_version": {
            "commit": from_commit,
            "short_commit": from_commit[:12],
        },
        "to_version": {
            "commit": to_commit,
            "short_commit": to_commit[:12],
        },
        "summary": {
            "added_lines": added,
            "removed_lines": removed,
            "redacted_values": (
                original_redactions + updated_redactions
            ),
            "identical": not diff_lines,
        },
        "diff": "".join(diff_lines),
        "diff_truncated": truncated,
        "secret_redaction": "APPLIED",
        "raw_configuration_exposed": False,
    }
