"""Backup operation endpoints."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, SecretStr

from nca_platform.api.dependencies import require_local_same_origin, templates
from nca_platform.services.backup_jobs import (
    BackupRunInProgress,
    execute_backup_run,
    get_backup_run,
    list_backup_runs,
    start_backup_run,
)


router = APIRouter()


class BackupRunRequest(BaseModel):
    devices: list[str] = Field(default_factory=list)
    vault_password: SecretStr


@router.get("/api/backups/runs", tags=["Configuration Management"])
def backup_run_history(limit: int = Query(20, ge=1, le=100)):
    try:
        return list_backup_runs(limit=limit)
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read backup operation history.",
        ) from error


@router.get("/api/backups/runs/{run_id}", tags=["Configuration Management"])
def backup_run_details(run_id: str):
    try:
        run = get_backup_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Backup run not found.")
        return run
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/api/backups/run", tags=["Configuration Management"])
def backup_run_start(
    payload: BackupRunRequest,
    background_tasks: BackgroundTasks,
    request: Request,
):
    require_local_same_origin(request)
    password = payload.vault_password.get_secret_value()
    try:
        job, resolved_hosts = start_backup_run(payload.devices, password)
    except BackupRunInProgress as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    background_tasks.add_task(
        execute_backup_run,
        job["run_id"],
        job["requested_devices"],
        resolved_hosts,
        password,
    )
    return job


@router.get("/backups", response_class=HTMLResponse, tags=["Configuration Management"])
async def backups_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="backups.html",
        context={},
    )
