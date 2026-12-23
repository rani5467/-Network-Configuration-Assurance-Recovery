"""Configuration inventory, history and redacted-diff endpoints."""

from fastapi import APIRouter, HTTPException, Query

from nca_platform.services.configuration import (
    ConfigurationError,
    DeviceNotManagedError,
    get_configuration_history,
    load_configuration_inventory,
)
from nca_platform.services.configuration_diff import compare_configuration_versions


router = APIRouter()


@router.get("/api/configuration", tags=["Configuration Management"])
def configuration_inventory():
    try:
        return load_configuration_inventory()
    except (ConfigurationError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Configuration repository is unavailable.",
        ) from error


@router.get(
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


@router.get(
    "/api/devices/{device_id}/configuration/diff",
    tags=["Configuration Management"],
)
def device_configuration_diff(
    device_id: str,
    from_commit: str = Query(..., min_length=40, max_length=40),
    to_commit: str = Query(..., min_length=40, max_length=40),
):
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
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail="Configuration comparison is unavailable.",
        ) from error
