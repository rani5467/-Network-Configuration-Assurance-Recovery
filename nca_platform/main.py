from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from nca_platform.services.dashboard import load_dashboard_data
from nca_platform.services.gns3_service import (
    get_projects,
    get_project_topology,
)
from nca_platform.services.gns3_discovery import GNS3APIError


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

templates = Jinja2Templates(
    directory=PLATFORM_DIR / "templates"
)


@app.get("/api/health", tags=["System"])
async def health():
    return {
        "status": "ok",
        "application": "NCA-R",
        "version": app.version,
    }


@app.get("/api/dashboard", tags=["Dashboard"])
async def dashboard_data():
    return load_dashboard_data()


@app.get("/api/gns3/projects", tags=["GNS3 Discovery"])
async def gns3_projects():
    try:
        return {
            "projects": get_projects()
        }
    except (GNS3APIError, RuntimeError) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/api/topology", tags=["GNS3 Discovery"])
async def topology(
    project_id: str = Query(..., min_length=36, max_length=36),
):
    try:
        project_id = str(UUID(project_id))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid GNS3 project ID.",
        )

    try:
        return get_project_topology(project_id)
    except (GNS3APIError, RuntimeError) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard(request: Request):
    data = load_dashboard_data()

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"data": data},
    )
