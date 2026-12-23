"""Focused regression tests for SNMPv3, local users, and AAA checks."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from audit.rules import access
from audit.rules.network import load_device_roles

from audit.security_audit import (
    audit_aaa_configuration,
    audit_local_users,
    audit_management_vlan,
    audit_snmp,
    audit_vty,
    overall_status,
    parse_ios_config,
    parse_vlan_list,
)


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_config(name: str) -> dict:
    return parse_ios_config((FIXTURES / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class DeviceRoleLoadingTests(unittest.TestCase):
    def test_device_roles_are_loaded_and_normalized_from_one_intent_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            intent_dir = root / "intent"
            intent_dir.mkdir()
            (intent_dir / "network_intent.json").write_text(
                json.dumps({
                    "devices": [
                        {"id": "R1", "role": "router"},
                        {"id": "SW1", "role": " DISTRIBUTION_SWITCH "},
                        {"id": "BAD", "role": ""},
                        None,
                    ]
                }),
                encoding="utf-8",
            )
            with patch("audit.rules.network.ROOT", root):
                roles = load_device_roles()

        self.assertEqual(
            roles,
            {"R1": "ROUTER", "SW1": "DISTRIBUTION_SWITCH"},
        )


class IOSParserTests(unittest.TestCase):
    def test_vlan_list_expands_ranges_and_removes_duplicates(self):
        self.assertEqual(parse_vlan_list("10-12,12,99"), {10, 11, 12, 99})

    def test_vlan_list_rejects_out_of_range_values(self):
        self.assertIsNone(parse_vlan_list("10,4095"))

    def test_vlan_list_rejects_malformed_ranges(self):
        self.assertIsNone(parse_vlan_list("20-10"))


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

    def test_disabled_optional_snmp_agent_is_not_applicable(self):
        actual = audit_snmp(
            parse_ios_config(""),
            "%SNMP agent not enabled",
            {"snmpv3": {"required": False}},
        )
        self.assertEqual(actual["status"], "NOT_APPLICABLE")

    def test_disabled_required_snmp_agent_fails(self):
        actual = audit_snmp(
            parse_ios_config(""),
            "%SNMP agent not enabled",
            {"snmpv3": {"required": True}},
        )
        self.assertEqual(actual["status"], "FAIL")


class ManagementVlanAuditTests(unittest.TestCase):
    def test_router_does_not_require_switch_management_svi(self):
        actual = audit_management_vlan(
            parse_ios_config(""),
            "R1",
            None,
            {},
            device_role="ROUTER",
        )
        self.assertEqual(actual["status"], "NOT_APPLICABLE")

    def test_switch_without_management_svi_fails(self):
        actual = audit_management_vlan(
            parse_ios_config(""),
            "SW1",
            None,
            {},
            device_role="DISTRIBUTION_SWITCH",
        )
        self.assertEqual(actual["status"], "FAIL")

    def test_missing_device_role_requires_review(self):
        actual = audit_management_vlan(parse_ios_config(""), "R1", None, {})
        self.assertEqual(actual["status"], "MANUAL_REVIEW")


class OverallStatusTests(unittest.TestCase):
    def test_not_applicable_does_not_override_a_real_failure(self):
        actual = overall_status([
            {"status": "NOT_APPLICABLE"},
            {"status": "FAIL"},
        ])
        self.assertEqual(actual, "FAIL")

    def test_unknown_status_cannot_be_reported_as_pass(self):
        actual = overall_status([
            {"status": "PASS"},
            {"status": "UNKNOWN"},
        ])
        self.assertEqual(actual, "MANUAL_REVIEW")

    def test_all_not_applicable_returns_not_applicable(self):
        actual = overall_status([{"status": "NOT_APPLICABLE"}])
        self.assertEqual(actual, "NOT_APPLICABLE")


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


    def test_aaa_context_is_parsed_once_when_shared_between_rules(self):
        config = load_config("aaa-good.cfg")
        with patch.object(
            access,
            "_aaa_login_method_lists",
            wraps=access._aaa_login_method_lists,
        ) as parse_method_lists:
            context = access.build_aaa_context(config)
            access.audit_vty(config, aaa_context=context)
            access.audit_aaa_configuration(config, aaa_context=context)

        self.assertEqual(parse_method_lists.call_count, 1)


    def test_aaa_rules_keep_backward_compatible_default_behavior(self):
        config = load_config("aaa-good.cfg")
        self.assertEqual(audit_aaa_configuration(config)["status"], "PASS")
        self.assertEqual(
            {item["rule"]: item for item in audit_vty(config)}[
                "VTY_AUTHENTICATION"
            ]["status"],
            "PASS",
        )


if __name__ == "__main__":
    unittest.main()
