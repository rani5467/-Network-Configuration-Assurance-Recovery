"""Device inventory and device-inspector endpoints."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from nca_platform.api.dependencies import templates
from nca_platform.services.gns3_discovery import GNS3APIError
from nca_platform.services.inventory import get_device_details, load_inventory_data


router = APIRouter()


@router.get("/api/devices", tags=["Device Management"])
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
                    "backup_status": device["configuration"]["backup"]["status"],
                    "backup_freshness": device["configuration"]["backup"].get(
                        "freshness", {}
                    ).get("status", "UNKNOWN"),
                    "backup_version_count": device["configuration"]["backup"].get(
                        "version_count", 0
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
        GNS3APIError,
        RuntimeError,
        FileNotFoundError,
        ValueError,
        OSError,
    ) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/api/devices/{device_id}", tags=["Device Management"])
def device_details(device_id: str):
    try:
        device = get_device_details(device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="Device not found.")
        return device
    except HTTPException:
        raise
    except (
        GNS3APIError,
        RuntimeError,
        FileNotFoundError,
        ValueError,
        OSError,
    ) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/devices", response_class=HTMLResponse, tags=["Device Management"])
async def devices_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="devices.html",
        context={},
    )
