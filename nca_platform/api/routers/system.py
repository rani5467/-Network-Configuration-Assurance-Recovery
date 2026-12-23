"""System, dashboard and GNS3 discovery endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from nca_platform.api.dependencies import templates
from nca_platform.services.dashboard import load_dashboard_data
from nca_platform.services.gns3_discovery import GNS3APIError
from nca_platform.services.gns3_service import get_project_topology, get_projects


router = APIRouter()


@router.get("/api/health", tags=["System"])
async def health(request: Request):
    return {
        "status": "ok",
        "application": "NCA-R",
        "version": request.app.version,
    }


@router.get("/api/dashboard", tags=["Dashboard"])
async def dashboard_data():
    return load_dashboard_data()


@router.get("/api/gns3/projects", tags=["GNS3 Discovery"])
async def gns3_projects():
    try:
        return {"projects": get_projects()}
    except (GNS3APIError, RuntimeError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/api/topology", tags=["GNS3 Discovery"])
async def topology(project_id: str = Query(..., min_length=36, max_length=36)):
    try:
        normalized_id = str(UUID(project_id))
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid GNS3 project ID.") from error

    try:
        return get_project_topology(normalized_id)
    except (GNS3APIError, RuntimeError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard_page(request: Request):
    data = load_dashboard_data()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"data": data},
    )
