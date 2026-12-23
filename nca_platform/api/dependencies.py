"""Shared dependencies for the NCA-R HTTP API."""

from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates


ROOT = Path(__file__).resolve().parents[2]
PLATFORM_DIR = ROOT / "nca_platform"
templates = Jinja2Templates(directory=PLATFORM_DIR / "templates")


def require_local_same_origin(request: Request) -> None:
    """Restrict configuration-changing operations to the local control node."""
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
