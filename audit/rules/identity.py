"""Local-user and privileged-EXEC credential checks."""

from __future__ import annotations

import re

from audit.common import result


def audit_local_users(config: dict, policy: dict | None = None) -> dict:
    """Require every configured local username to use an accepted secret type."""
    policy = policy or {}
    accepted_types = {str(value) for value in policy.get("local_user_secret_types", [8, 9])}
    legacy_type_5_status = policy.get("legacy_secret_type_5", "MANUAL_REVIEW")
    usernames = [
        line for line in config["global"]
        if re.match(r"^username\s+\S+", line, re.IGNORECASE)
    ]

    if not usernames:
        return result(
            "LOCAL_USER_SECRET",
            "FAIL",
            "No local username entries were found.",
        )

    failures: list[str] = []
    reviews: list[str] = []
    accepted: list[str] = []

    for line in usernames:
        match = re.match(r"^username\s+(\S+)\s+(.+)$", line, re.IGNORECASE)
        if not match:
            failures.append("an unparseable username entry was found")
            continue

        username, remainder = match.groups()
        tokens = remainder.split()
        secret_index = next((i for i, token in enumerate(tokens) if token.casefold() == "secret"), None)
        password_index = next((i for i, token in enumerate(tokens) if token.casefold() == "password"), None)

        if password_index is not None:
            failures.append(f"{username}: uses a 'password' field instead of a 'secret' field")
            continue

        if secret_index is None:
            failures.append(f"{username}: has no secret field")
            continue

        if secret_index + 1 >= len(tokens):
            failures.append(f"{username}: secret field has no value")
            continue

        secret_type = tokens[secret_index + 1]
        if secret_type.isdigit():
            if secret_index + 2 >= len(tokens):
                failures.append(f"{username}: secret type {secret_type} has no hash value")
                continue
            if secret_type in accepted_types:
                accepted.append(username)
            elif secret_type == "5":
                message = f"{username}: Type 5 (MD5) secret is legacy; migrate to an accepted type where supported"
                if legacy_type_5_status == "FAIL":
                    failures.append(message)
                else:
                    reviews.append(message)
            elif secret_type == "0":
                failures.append(f"{username}: Type 0 secret is stored in clear text")
            else:
                reviews.append(f"{username}: secret type {secret_type} is not recognized by this policy")
        else:
            reviews.append(f"{username}: secret type is not explicit; verify the device's IOS hashing behavior")

    if failures:
        return result(
            "LOCAL_USER_SECRET",
            "FAIL",
            "; ".join(failures + reviews),
        )

    if reviews:
        return result(
            "LOCAL_USER_SECRET",
            "MANUAL_REVIEW",
            "; ".join(reviews),
        )

    return result(
        "LOCAL_USER_SECRET",
        "PASS",
        f"All {len(accepted)} local user account(s) use accepted secret types {sorted(accepted_types)}. Password strength and account necessity are not assessed.",
    )


def audit_enable_secret(config: dict) -> dict:
    lines = [line.lower() for line in config["global"]]

    if any(re.match(r"^enable secret(?:\s+\d+)?\s+\S+", line) for line in lines):
        return result(
            "ENABLE_SECRET",
            "PASS",
            "An enable secret is configured. Its strength is not assessed.",
        )

    if any(line.startswith("enable password ") for line in lines):
        return result(
            "ENABLE_SECRET",
            "FAIL",
            "An enable password is configured without a detected enable secret.",
        )

    return result(
        "ENABLE_SECRET",
        "MANUAL_REVIEW",
        "No enable secret was detected. Confirm the privileged EXEC access policy.",
    )

