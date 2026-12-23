"""Route-registration regression tests for the FastAPI application."""

import unittest

from nca_platform.main import app
from nca_platform.api.routers.assurance import router as assurance_router
from nca_platform.api.routers.backups import router as backups_router
from nca_platform.api.routers.configuration import router as configuration_router
from nca_platform.api.routers.devices import router as devices_router
from nca_platform.api.routers.security_audit import router as security_audit_router
from nca_platform.api.routers.system import router as system_router
from nca_platform.api.routers.topology import router as topology_router

print("API ROUTER COUNTS", {
    "system": len(system_router.routes),
    "topology": len(topology_router.routes),
    "devices": len(devices_router.routes),
    "configuration": len(configuration_router.routes),
    "backups": len(backups_router.routes),
    "security_audit": len(security_audit_router.routes),
    "assurance": len(assurance_router.routes),
})
print("APP ROUTES", [
    (type(route).__name__, getattr(route, "path", None), getattr(route, "methods", None))
    for route in app.routes
])


class ApiRouteRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registered = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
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
        self.assertFalse(missing, f"Missing routes: {sorted(missing)}; registered: {sorted(self.registered)}")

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
        self.assertTrue(expected.issubset(self.registered))


if __name__ == "__main__":
    unittest.main()
