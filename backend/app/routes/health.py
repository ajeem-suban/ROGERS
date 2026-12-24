"""Health and readiness check endpoints for FastAPI."""

from __future__ import annotations

import os
from pathlib import Path
from fastapi import APIRouter, status
from pydantic import BaseModel

from ..storage import DATA_DIR, PROJECTS_FILE, _load_projects_dict

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str = "OK"


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness probe – always returns OK",
)
async def health() -> HealthResponse:
    """Return a simple JSON indicating the service is up."""
    return HealthResponse()


@router.get(
    "/api/readiness",
    status_code=status.HTTP_200_OK,
    summary="Readiness probe – checks storage integrity and environment posture",
)
async def readiness():
    """Verifies project storage readability, writable data/dist directories, and security mode."""
    storage_ok = True
    projects_count = 0
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        raw = _load_projects_dict()
        projects_count = len(raw)
    except Exception:
        storage_ok = False

    dist_dir = Path(__file__).resolve().parent.parent.parent.parent / "dist_packages"
    dist_ok = True
    try:
        dist_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        dist_ok = False

    return {
        "status": "ready" if (storage_ok and dist_ok) else "degraded",
        "environment": os.getenv("ROGERS_ENV", "development"),
        "storage_ok": storage_ok,
        "dist_packages_ok": dist_ok,
        "projects_count": projects_count,
    }
