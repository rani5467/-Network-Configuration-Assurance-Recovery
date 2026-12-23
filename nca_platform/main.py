from pathlib import Path
from uuid import UUID

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, SecretStr

from nca_platform.services.backup_jobs import (
    BackupRunInProgress,
    execute_backup_run,
    get_backup_run,
    list_backup_runs,
    start_backup_run,
)
from nca_platform.services.dashboard import load_dashboard_data
from nca_platform.services.gns3_service import (
    get_projects,
    get_project_topology,
)
from nca_platform.services.gns3_discovery import GNS3APIError
from nca_platform.services.topology_reconciliation import load_link_reconciliation
from nca_platform.services.topology_view import load_topology_view
from nca_platform.services.inventory import load_inventory_data, get_device_details
from nca_platform.services.configuration import load_configuration_inventory, get_configuration_history, ConfigurationError, DeviceNotManagedError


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


class BackupRunRequest(BaseModel):
    devices: list[str] = Field(default_factory=list)
    vault_password: SecretStr


def _require_local_same_origin(request: Request) -> None:
    client_host = request.client.host if request.client else ""
    if client_host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(
            status_code=403,
            detail="Backup operations are only available from the local control node.",
        )

    origin = request.headers.get("origin")
    host = request.headers.get("host")
    expected_origin = f"{request.url.scheme}://{host}" if host else ""
    if not origin or origin.rstrip("/") != expected_origin.rstrip("/"):
        raise HTTPException(
            status_code=403,
            detail="Cross-origin backup requests are not allowed.",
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


@app.get("/api/topology/reconciliation", tags=["Topology"])
def topology_reconciliation():
    try:
        return load_link_reconciliation()
    except (GNS3APIError, RuntimeError, FileNotFoundError, ValueError) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/api/topology/view", tags=["Topology"])
def topology_view():
    try:
        return load_topology_view()
    except (
        GNS3APIError,
        RuntimeError,
        FileNotFoundError,
        ValueError,
    ) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/topology", response_class=HTMLResponse, tags=["Topology"])
async def topology_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="topology.html",
        context={},
    )


@app.get("/api/devices", tags=["Device Management"])
def devices_inventory():
    try:
        inventory = load_inventory_data()

        return {
            "schema_version": inventory["schema_version"],
            "generated_at": inventory["generated_at"],
            "sources": inventory["sources"],
            "summary": inventory["summary"],
            "devices": [
                {
                    "id": device["id"],
                    "name": device["name"],
                    "kind": device["kind"],
                    "role": device["role"],
                    "vendor": device["vendor"],
                    "platform": device["platform"],
                    "management_ip": device["management_ip"],
                    "gns3": device["gns3"],
                    "backup_status": (
                        device["configuration"]["backup"]["status"]
                    ),
                    "backup_freshness": (
                        device["configuration"]["backup"].get(
                            "freshness", {}
                        ).get("status", "UNKNOWN")
                    ),
                    "backup_version_count": (
                        device["configuration"]["backup"].get(
                            "version_count", 0
                        )
                    ),
                    "assurance": {
                        "status": device["assurance"]["status"],
                        "checks": device["assurance"]["checks"],
                        "counts": device["assurance"]["counts"],
                    },
                    "port_count": len(device["ports"]),
                    "link_count": len(device["links"]),
                }
                for device in inventory["devices"]
            ],
        }

    except (
        GNS3APIError, RuntimeError, FileNotFoundError,
        ValueError, OSError
    ) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/api/devices/{device_id}", tags=["Device Management"])
def device_details(device_id: str):
    try:
        result = get_device_details(device_id)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Device not found.",
            )

        return result

    except HTTPException:
        raise
    except (
        GNS3APIError, RuntimeError, FileNotFoundError,
        ValueError, OSError
    ) as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error


@app.get("/devices", response_class=HTMLResponse, tags=["Device Management"])
async def devices_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="devices.html",
        context={},
    )


@app.get("/api/configuration", tags=["Configuration Management"])
def configuration_inventory():
    try:
        return load_configuration_inventory()
    except (ConfigurationError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Configuration repository is unavailable.",
        ) from error


@app.get(
    "/api/devices/{device_id}/configuration/history",
    tags=["Configuration Management"],
)
def device_configuration_history(
    device_id: str,
    limit: int = Query(20, ge=1, le=50),
):
    try:
        return get_configuration_history(device_id, limit=limit)
    except DeviceNotManagedError as error:
        raise HTTPException(
            status_code=404,
            detail="Device is not managed by NCA-R backup inventory.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Configuration repository is unavailable.",
        ) from error


@app.get(
    "/api/devices/{device_id}/configuration/diff",
    tags=["Configuration Management"],
)
def device_configuration_diff(
    device_id: str,
    from_commit: str = Query(..., min_length=40, max_length=40),
    to_commit: str = Query(..., min_length=40, max_length=40),
):
    from nca_platform.services.configuration_diff import (
        compare_configuration_versions,
    )

    try:
        return compare_configuration_versions(
            device_id,
            from_commit,
            to_commit,
        )

    except DeviceNotManagedError as error:
        raise HTTPException(
            status_code=404,
            detail="Device is not managed by NCA-R backup inventory.",
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except (ConfigurationError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Configuration comparison is unavailable.",
        ) from error



@app.get("/api/backups/runs", tags=["Configuration Management"])
def backup_run_history(limit: int = Query(20, ge=1, le=100)):
    try:
        return list_backup_runs(limit=limit)
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read backup operation history.",
        ) from error


@app.get("/api/backups/runs/{run_id}", tags=["Configuration Management"])
def backup_run_details(run_id: str):
    try:
        run = get_backup_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Backup run not found.")
        return run
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/backups/run", tags=["Configuration Management"])
def backup_run_start(
    payload: BackupRunRequest,
    background_tasks: BackgroundTasks,
    request: Request,
):
    _require_local_same_origin(request)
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


@app.get("/backups", response_class=HTMLResponse, tags=["Configuration Management"])
async def backups_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="backups.html",
        context={},
    )



@app.get("/api/security-audit", tags=["Security Audit"])
def security_audit_latest():
    from nca_platform.services.security_audit import get_latest_security_audit

    try:
        report = get_latest_security_audit()
        return {"available": report is not None, "report": report}
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read security audit reports.",
        ) from error


@app.get("/api/security-audit/history", tags=["Security Audit"])
def security_audit_history(limit: int = Query(20, ge=1, le=100)):
    from nca_platform.services.security_audit import list_security_audit_runs

    try:
        return list_security_audit_runs(limit=limit)
    except (RuntimeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read security audit history.",
        ) from error


@app.get("/security-audit", response_class=HTMLResponse, tags=["Security Audit"])
async def security_audit_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="security_audit.html",
        context={},
    )


@app.get("/api/assurance", tags=["Configuration Assurance"])
def assurance_latest():
    from nca_platform.services.assurance import get_latest_assurance_report

    try:
        report = get_latest_assurance_report()
        return {"available": report is not None, "report": report}
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance reports.",
        ) from error


@app.get("/api/assurance/history", tags=["Configuration Assurance"])
def assurance_history(limit: int = Query(30, ge=1, le=100)):
    from nca_platform.services.assurance import list_assurance_reports

    try:
        return list_assurance_reports(limit=limit)
    except (RuntimeError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance history.",
        ) from error


@app.get(
    "/api/assurance/reports/{report_id}",
    tags=["Configuration Assurance"],
)
def assurance_report_details(report_id: str):
    from nca_platform.services.assurance import get_assurance_report

    try:
        report = get_assurance_report(report_id)
        if report is None:
            raise HTTPException(
                status_code=404,
                detail="Assurance report not found.",
            )
        return report
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read assurance report.",
        ) from error


@app.post("/api/assurance/run", tags=["Configuration Assurance"])
def assurance_run():
    from nca_platform.services.assurance import execute_assurance

    try:
        return execute_assurance()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Validation could not be completed. Check Intent, Ansible inventory, credentials and server logs.",
        ) from error


@app.get(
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
