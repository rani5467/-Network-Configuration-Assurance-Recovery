"""Focused regression tests for SNMPv3, local users, and AAA checks."""
from pathlib import Path
import unittest

from audit.security_audit import (
    audit_aaa_configuration,
    audit_local_users,
    audit_snmp,
    audit_vty,
    parse_ios_config,
)


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_config(name: str) -> dict:
    return parse_ios_config((FIXTURES / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class SnmpAuditTests(unittest.TestCase):
    def test_snmpv3_sha_aes_authpriv_passes(self):
        actual = audit_snmp(
            load_config("snmp-good.cfg"),
            load_text("snmp-show-user-good.txt"),
        )
        self.assertEqual(actual["status"], "PASS")
        self.assertIn("authPriv", actual["detail"])

    def test_community_or_weak_snmpv3_fails(self):
        actual = audit_snmp(
            load_config("snmp-bad.cfg"),
            load_text("snmp-show-user-bad.txt"),
        )
        self.assertEqual(actual["status"], "FAIL")
        self.assertIn("community", actual["detail"].lower())

    def test_running_config_alone_cannot_prove_snmpv3_users(self):
        actual = audit_snmp(load_config("snmp-good.cfg"))
        self.assertEqual(actual["status"], "MANUAL_REVIEW")
        self.assertIn("show snmp user", actual["detail"])


class LocalUserAuditTests(unittest.TestCase):
    def test_all_users_with_type_8_or_9_secrets_pass(self):
        actual = audit_local_users(load_config("local-users-good.cfg"))
        self.assertEqual(actual["status"], "PASS")
        self.assertIn("2 local user", actual["detail"])

    def test_password_field_on_any_user_fails(self):
        actual = audit_local_users(load_config("local-users-bad.cfg"))
        self.assertEqual(actual["status"], "FAIL")
        self.assertIn("guest", actual["detail"])


class AaaAuditTests(unittest.TestCase):
    def test_valid_aaa_method_list_and_vty_binding_pass(self):
        config = load_config("aaa-good.cfg")
        global_result = audit_aaa_configuration(config)
        vty_results = {item["rule"]: item for item in audit_vty(config)}
        self.assertEqual(global_result["status"], "PASS")
        self.assertEqual(vty_results["VTY_AUTHENTICATION"]["status"], "PASS")

    def test_aaa_none_fallback_fails(self):
        config = load_config("aaa-bad.cfg")
        global_result = audit_aaa_configuration(config)
        vty_results = {item["rule"]: item for item in audit_vty(config)}
        self.assertEqual(global_result["status"], "FAIL")
        self.assertEqual(vty_results["VTY_AUTHENTICATION"]["status"], "FAIL")

    def test_undefined_aaa_list_fails_line_authentication(self):
        config = parse_ios_config(
            "aaa new-model\n"
            "line vty 0 4\n"
            " login authentication MISSING\n"
            " transport input ssh\n"
            " exec-timeout 10 0\n"
        )
        vty_results = {item["rule"]: item for item in audit_vty(config)}
        self.assertEqual(vty_results["VTY_AUTHENTICATION"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
