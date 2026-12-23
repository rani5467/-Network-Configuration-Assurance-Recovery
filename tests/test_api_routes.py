"""Route-registration regression tests for the FastAPI application."""

import unittest

from nca_platform.main import app


class ApiRouteRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        openapi_paths = app.openapi()["paths"]
        cls.registered = {
            (method.upper(), path)
            for path, operations in openapi_paths.items()
            for method in ("get", "post", "put", "patch", "delete", "head", "options")
            if method in operations
        }

    def test_existing_page_routes_are_preserved(self):
        expected = {
            ("GET", "/"),
            ("GET", "/devices"),
            ("GET", "/topology"),
            ("GET", "/backups"),
            ("GET", "/security-audit"),
            ("GET", "/assurance"),
        }
        missing = expected - self.registered
        self.assertFalse(missing, f"Missing page routes: {sorted(missing)}")

    def test_existing_api_routes_are_preserved(self):
        expected = {
            ("GET", "/api/health"),
            ("GET", "/api/dashboard"),
            ("GET", "/api/gns3/projects"),
            ("GET", "/api/topology"),
            ("GET", "/api/topology/reconciliation"),
            ("GET", "/api/topology/view"),
            ("GET", "/api/devices"),
            ("GET", "/api/devices/{device_id}"),
            ("GET", "/api/configuration"),
            ("GET", "/api/devices/{device_id}/configuration/history"),
            ("GET", "/api/devices/{device_id}/configuration/diff"),
            ("GET", "/api/backups/runs"),
            ("GET", "/api/backups/runs/{run_id}"),
            ("POST", "/api/backups/run"),
            ("GET", "/api/security-audit"),
            ("GET", "/api/security-audit/history"),
            ("GET", "/api/assurance"),
            ("GET", "/api/assurance/history"),
            ("GET", "/api/assurance/reports/{report_id}"),
            ("POST", "/api/assurance/run"),
        }
        missing = expected - self.registered
        self.assertFalse(missing, f"Missing API routes: {sorted(missing)}")


if __name__ == "__main__":
    unittest.main()
