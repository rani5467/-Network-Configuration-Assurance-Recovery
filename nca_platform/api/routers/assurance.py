"""Configuration-assurance report and validation endpoints."""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from nca_platform.api.dependencies import templates
from nca_platform.services.assurance import (
    execute_assurance,
    get_assurance_report,
    get_latest_assurance_report,
    list_assurance_reports,
)


router = APIRouter()


@router.get("/api/assurance", tags=["Configuration Assurance"])
def assurance_latest():
    try:
        report = get_latest_assurance_report()
        return {"available": report is not None, "report": report}
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance reports.",
        ) from error


@router.get("/api/assurance/history", tags=["Configuration Assurance"])
def assurance_history(limit: int = Query(30, ge=1, le=100)):
    try:
        return list_assurance_reports(limit=limit)
    except (RuntimeError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance history.",
        ) from error


@router.get(
    "/api/assurance/reports/{report_id}",
    tags=["Configuration Assurance"],
)
def assurance_report_details(report_id: str):
    try:
        report = get_assurance_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Assurance report not found.")
        return report
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance report.",
        ) from error


@router.post("/api/assurance/run", tags=["Configuration Assurance"])
def assurance_run():
    try:
        return execute_assurance()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Validation could not be completed. Check Intent, Ansible inventory, credentials and server logs.",
        ) from error


@router.get(
    "/assurance",
    response_class=HTMLResponse,
    tags=["Configuration Assurance"],
)
async def assurance_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="assurance.html",
        context={},
    )
