import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from validation.engine.validator import run_validation
from nca_platform.services.assurance import list_assurance_reports
from nca_platform.services.dashboard import load_latest_report


class ValidationProjectPathsTests(unittest.TestCase):

    def test_validation_and_report_readers_use_selected_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "lab-b"
            project.mkdir()

            intent = {
                "project": {"name": "Alternate Validation Lab"},
                "devices": [{"id": "EDGE-01"}],
                "interfaces": [
                    {
                        "device": "EDGE-01",
                        "name": "Gi0/0",
                        "mode": "TRUNK",
                        "allowed_vlans": [50, 60],
                    }
                ],
                "validation": {
                    "scope": ["EDGE-01:Gi0/0"],
                    "result_states": [
                        "PASS",
                        "FAIL",
                        "MANUAL_REVIEW",
                        "NOT_APPLICABLE",
                    ],
                },
            }

            (project / "network_intent.json").write_text(
                json.dumps(intent),
                encoding="utf-8",
            )

            snapshot = {
                "revision": "test-revision-lab-b",
                "devices": {
                    "EDGE-01": {
                        "config": "hostname EDGE-01\n",
                        "blob_id": "test-blob",
                        "latest_change": {
                            "commit": "test-commit",
                            "timestamp": "2026-12-24T12:00:00Z",
                            "subject": "test backup",
                        },
                    }
                },
            }

            def fake_rule(parsed, interface, raw, source_label):
                return {
                    "rule": "TEST-RULE",
                    "status": "PASS",
                    "device": interface["device"],
                    "interface": interface["name"],
                    "detail": "Test validation passed.",
                    "source": source_label,
                }

            with patch.dict(
                os.environ,
                {"NCA_R_PROJECT_CONFIG_DIR": str(project)},
            ):
                with patch(
                    "validation.engine.validator.LocalGitSource"
                ) as git_source, patch(
                    "validation.engine.validator.parse_ios_config",
                    return_value={},
                ), patch(
                    "validation.engine.validator.RULES",
                    {"TEST-RULE": fake_rule},
                ):
                    git_source.return_value.load_snapshot.return_value = snapshot

                    report, report_path = run_validation()

                    git_source.assert_called_once_with(
                        repo=project / "data" / "config-history"
                    )

                expected_report_dir = (
                    project / "data" / "reports" / "validation"
                )

                self.assertEqual(report["project"], "Alternate Validation Lab")
                self.assertEqual(report["summary"]["total"], 1)
                self.assertEqual(report_path.parent, expected_report_dir)
                self.assertTrue(report_path.is_file())

                history = list_assurance_reports()
                self.assertEqual(history["total_reports"], 1)
                self.assertEqual(
                    history["reports"][0]["report_id"],
                    report_path.name,
                )

                dashboard_path, dashboard_report = load_latest_report()
                self.assertEqual(dashboard_path, report_path)
                self.assertEqual(
                    dashboard_report["project"],
                    "Alternate Validation Lab",
                )


if __name__ == "__main__":
    unittest.main()
