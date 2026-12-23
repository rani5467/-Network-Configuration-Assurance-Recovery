"""FastAPI application assembly for the NCA-R operations platform."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from nca_platform.api.routers.assurance import router as assurance_router
from nca_platform.api.routers.backups import router as backups_router
from nca_platform.api.routers.configuration import router as configuration_router
from nca_platform.api.routers.devices import router as devices_router
from nca_platform.api.routers.security_audit import router as security_audit_router
from nca_platform.api.routers.system import router as system_router
from nca_platform.api.routers.topology import router as topology_router


ROOT = Path(__file__).resolve().parents[1]
PLATFORM_DIR = ROOT / "nca_platform"

app = FastAPI(
    title="NCA-R Platform",
    description="Network Configuration Assurance & Recovery",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
)

app.mount(
    "/static",
    StaticFiles(directory=PLATFORM_DIR / "static"),
    name="static",
)

for router in (
    system_router,
    topology_router,
    devices_router,
    configuration_router,
    backups_router,
    security_audit_router,
    assurance_router,
):
    app.include_router(router)
