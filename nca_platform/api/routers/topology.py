"""Network topology and GNS3 reconciliation endpoints."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from nca_platform.api.dependencies import templates
from nca_platform.services.gns3_discovery import GNS3APIError
from nca_platform.services.topology_reconciliation import load_link_reconciliation
from nca_platform.services.topology_view import load_topology_view


router = APIRouter()


@router.get("/api/topology/reconciliation", tags=["Topology"])
def topology_reconciliation():
    try:
        return load_link_reconciliation()
    except (GNS3APIError, RuntimeError, FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/api/topology/view", tags=["Topology"])
def topology_view():
    try:
        return load_topology_view()
    except (GNS3APIError, RuntimeError, FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/topology", response_class=HTMLResponse, tags=["Topology"])
async def topology_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="topology.html",
        context={},
    )
