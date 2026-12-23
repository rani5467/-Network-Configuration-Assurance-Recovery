"""Security-audit report endpoints and page."""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from nca_platform.api.dependencies import templates
from nca_platform.services.security_audit import (
    get_latest_security_audit,
    list_security_audit_runs,
)


router = APIRouter()


@router.get("/api/security-audit", tags=["Security Audit"])
def security_audit_latest():
    try:
        report = get_latest_security_audit()
        return {"available": report is not None, "report": report}
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read security audit reports.",
        ) from error


@router.get("/api/security-audit/history", tags=["Security Audit"])
def security_audit_history(limit: int = Query(20, ge=1, le=100)):
    try:
        return list_security_audit_runs(limit=limit)
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read security audit history.",
        ) from error


@router.get("/security-audit", response_class=HTMLResponse, tags=["Security Audit"])
async def security_audit_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="security_audit.html",
        context={},
    )
