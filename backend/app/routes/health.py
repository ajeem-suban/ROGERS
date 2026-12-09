"""Health check endpoint for FastAPI.
Provides a lightweight liveness probe.
"""

from fastapi import APIRouter, status
from pydantic import BaseModel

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
