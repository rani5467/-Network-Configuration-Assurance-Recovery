"""SSH, VTY, console, AUX and AAA security checks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from audit.common import MAX_VTY_IDLE_SECONDS, result


@dataclass(frozen=True)
class AAAContext:
    """Precomputed AAA state shared by all access-related audit rules."""

    enabled: bool
    method_lists: dict[str, list[str]]


def audit_ssh_version(config: dict) -> dict:
    commands = [
        line for line in config["global"]
        if line.lower().startswith("ip ssh version ")
    ]

    if any(line.lower() == "ip ssh version 2" for line in commands):
        return result(
            "SSH_VERSION",
            "PASS",
            "SSH version 2 is explicitly configured.",
        )

    if any(line.lower() == "ip ssh version 1" for line in commands):
        return result(
            "SSH_VERSION",
            "FAIL",
            "SSH version 1 is configured.",
        )

    return result(
        "SSH_VERSION",
        "MANUAL_REVIEW",
        "No explicit SSH version command found. Verify operational status with 'show ip ssh'.",
    )


def audit_vty(
    config: dict,
    policy: dict | None = None,
    aaa_context: AAAContext | None = None,
) -> list[dict]:
    sections = config["sections"]
    max_idle_seconds = int((policy or {}).get("vty_max_idle_seconds", MAX_VTY_IDLE_SECONDS))

    vty_blocks = [
        (name, commands)
        for name, commands in sections.items()
        if re.match(r"^line\s+vty\s+\d+", name, re.IGNORECASE)
    ]

    if not vty_blocks:
        return [
            result(
                "VTY_ACCESS",
                "MANUAL_REVIEW",
                "No VTY configuration blocks were found.",
            )
        ]

    context = aaa_context or build_aaa_context(config)
    transport_issues = []
    authentication_findings: list[tuple[str, str, str]] = []
    timeout_issues = []

    for name, commands in vty_blocks:
        lower = [command.lower() for command in commands]

        transport = next(
            (cmd for cmd in lower if cmd.startswith("transport input ")),
            None,
        )

        if transport is None:
            transport_issues.append(f"{name}: transport input is not explicit")
        else:
            methods = transport.split()[2:]

            if "all" in methods or "telnet" in methods:
                transport_issues.append(
                    f"{name}: Telnet or unrestricted transport is permitted"
                )
            elif "ssh" not in methods:
                transport_issues.append(
                    f"{name}: SSH is not permitted"
                )

        auth_status, auth_detail = evaluate_line_authentication(
            config, name, commands, aaa_context=context
        )
        authentication_findings.append((name, auth_status, auth_detail))

        timeout = next(
            (cmd for cmd in lower if cmd.startswith("exec-timeout ")),
            None,
        )

        if timeout is None:
            timeout_issues.append(
                f"{name}: no explicit EXEC timeout"
            )
        else:
            parts = timeout.split()

            try:
                minutes = int(parts[1])
                seconds = int(parts[2]) if len(parts) > 2 else 0
                total = minutes * 60 + seconds

                if total > max_idle_seconds:
                    timeout_issues.append(
                        f"{name}: idle timeout exceeds {max_idle_seconds // 60} minutes"
                    )
            except (ValueError, IndexError):
                timeout_issues.append(
                    f"{name}: timeout value could not be parsed"
                )

    if transport_issues:
        transport_result = result(
            "VTY_TRANSPORT",
            "FAIL",
            "; ".join(transport_issues),
        )
    else:
        transport_result = result(
            "VTY_TRANSPORT",
            "PASS",
            "All detected VTY blocks explicitly permit SSH without Telnet.",
        )

    auth_failures = [item for item in authentication_findings if item[1] == "FAIL"]
    auth_reviews = [item for item in authentication_findings if item[1] == "MANUAL_REVIEW"]
    if auth_failures:
        auth_status = "FAIL"
        auth_detail = "; ".join(f"{name}: {detail}" for name, _, detail in auth_failures)
    elif auth_reviews:
        auth_status = "MANUAL_REVIEW"
        auth_detail = "; ".join(f"{name}: {detail}" for name, _, detail in auth_reviews)
    else:
        auth_status = "PASS"
        auth_detail = "All detected VTY blocks use a validated local or AAA authentication method."

    auth_result = result("VTY_AUTHENTICATION", auth_status, auth_detail)

    if timeout_issues:
        timeout_result = result(
            "VTY_TIMEOUT",
            "MANUAL_REVIEW",
            "; ".join(timeout_issues),
        )
    else:
        timeout_result = result(
            "VTY_TIMEOUT",
            "PASS",
            f"All detected VTY blocks have an idle timeout of {max_idle_seconds} seconds or less.",
        )

    return [transport_result, auth_result, timeout_result]


def _aaa_login_method_lists(config: dict) -> dict[str, list[str]]:
    """Return configured AAA login method lists keyed by list name."""
    method_lists: dict[str, list[str]] = {}
    for line in config["global"]:
        match = re.match(
            r"^aaa\s+authentication\s+login\s+(\S+)\s+(.+)$",
            line,
            re.IGNORECASE,
        )
        if match:
            method_lists[match.group(1).casefold()] = match.group(2).casefold().split()
    return method_lists


def _aaa_is_enabled(config: dict) -> bool:
    return any(line.casefold() == "aaa new-model" for line in config["global"])


def build_aaa_context(config: dict) -> AAAContext:
    """Parse global AAA settings once for the complete device audit."""
    return AAAContext(
        enabled=_aaa_is_enabled(config),
        method_lists=_aaa_login_method_lists(config),
    )


def _evaluate_aaa_method_list(
    config: dict,
    list_name: str,
    aaa_context: AAAContext | None = None,
) -> tuple[str, str]:
    context = aaa_context or build_aaa_context(config)
    if not context.enabled:
        return "FAIL", "AAA method list is referenced, but 'aaa new-model' is not enabled"

    methods = context.method_lists.get(list_name.casefold())
    if not methods:
        return "FAIL", f"AAA login method list '{list_name}' is not defined"

    if "none" in methods:
        return "FAIL", f"AAA login method list '{list_name}' contains 'none', which permits unauthenticated access after method errors"

    if "local" in methods or "local-case" in methods or "group" in methods:
        return "PASS", f"AAA login method list '{list_name}' is defined with an authenticated local or server-group method"

    return "MANUAL_REVIEW", f"AAA login method list '{list_name}' uses methods that this audit does not automatically validate: {' '.join(methods)}"


def evaluate_line_authentication(
    config: dict,
    section_name: str,
    commands: list[str],
    aaa_context: AAAContext | None = None,
) -> tuple[str, str]:
    """Validate the authentication command applied to one IOS line section."""
    lower = [command.casefold().strip() for command in commands]

    aaa_commands = [
        command for command in lower
        if command.startswith("login authentication")
    ]
    if aaa_commands:
        command = aaa_commands[-1]
        parts = command.split()
        if len(parts) != 3:
            return "MANUAL_REVIEW", "'login authentication' does not name a method list"
        return _evaluate_aaa_method_list(config, parts[2], aaa_context)

    if "login local" in lower:
        return "PASS", "local username authentication is enabled"

    if "login" in lower:
        if any(command.startswith("password ") for command in lower):
            return "FAIL", "shared line-password authentication is configured; use local users or a validated AAA method list"
        return "FAIL", "'login' is present without a line password or validated authentication method"

    return "FAIL", "authentication is not configured; use 'login local' or 'login authentication <list>'"


def audit_aaa_configuration(
    config: dict,
    aaa_context: AAAContext | None = None,
) -> dict:
    """Validate the global AAA prerequisites and login method-list definitions."""
    context = aaa_context or build_aaa_context(config)
    enabled = context.enabled
    method_lists = context.method_lists

    if not enabled and not method_lists:
        return result(
            "AAA_CONFIGURATION",
            "NOT_APPLICABLE",
            "AAA login method lists are not configured; line authentication is checked separately.",
        )

    if not enabled and method_lists:
        return result(
            "AAA_CONFIGURATION",
            "FAIL",
            "AAA login method lists are present but 'aaa new-model' is missing.",
        )

    if enabled and not method_lists:
        return result(
            "AAA_CONFIGURATION",
            "MANUAL_REVIEW",
            "'aaa new-model' is enabled, but no 'aaa authentication login' method list was found.",
        )

    insecure_lists = [name for name, methods in method_lists.items() if "none" in methods]
    if insecure_lists:
        return result(
            "AAA_CONFIGURATION",
            "FAIL",
            "The following AAA login method lists contain 'none': " + ", ".join(sorted(insecure_lists)),
        )

    unverified = [
        name for name, methods in method_lists.items()
        if not ({"local", "local-case", "group"} & set(methods))
    ]
    if unverified:
        return result(
            "AAA_CONFIGURATION",
            "MANUAL_REVIEW",
            "Method lists need manual review because their methods are not validated by this audit: " + ", ".join(sorted(unverified)),
        )

    return result(
        "AAA_CONFIGURATION",
        "PASS",
        f"AAA is enabled and {len(method_lists)} login method list(s) use a local or server-group authentication method; server reachability is not tested.",
    )


def audit_line_authentication(
    config: dict,
    line_type: str,
    aaa_context: AAAContext | None = None,
) -> dict:
    """Check console or auxiliary line authentication, including AAA lists."""
    matches = [
        (name, commands)
        for name, commands in config["sections"].items()
        if re.fullmatch(rf"line\s+{line_type}\s+\d+", name, re.IGNORECASE)
    ]
    rule_name = f"{line_type.upper()}_AUTHENTICATION"

    if not matches:
        return result(
            rule_name,
            "MANUAL_REVIEW",
            f"No {line_type} line configuration was found.",
        )

    context = aaa_context or build_aaa_context(config)
    findings = [
        (
            name,
            *evaluate_line_authentication(
                config, name, commands, aaa_context=context
            ),
        )
        for name, commands in matches
    ]
    failures = [item for item in findings if item[1] == "FAIL"]
    reviews = [item for item in findings if item[1] == "MANUAL_REVIEW"]

    if failures:
        status = "FAIL"
        detail = "; ".join(f"{name}: {message}" for name, _, message in failures)
    elif reviews:
        status = "MANUAL_REVIEW"
        detail = "; ".join(f"{name}: {message}" for name, _, message in reviews)
    else:
        status = "PASS"
        detail = f"Explicit validated authentication is configured on all detected {line_type} lines."

    return result(rule_name, status, detail)

