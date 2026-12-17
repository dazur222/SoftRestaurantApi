from fastapi import APIRouter

from ..repositories.service import ServiceRepository

router = APIRouter()
repository = ServiceRepository()


@router.get("/health", tags=["service"], summary="Check API liveness")
def health() -> dict[str, str]:
    """Return liveness without exposing database or configuration details."""
    return {"status": "ok"}


@router.get(
    "/api/v1/status",
    tags=["service"],
    summary="Check database connectivity",
)
def database_status() -> dict[str, str]:
    """Run a lightweight query to check the configured database connection."""
    repository.check_database()
    return {"status": "ok", "database": "connected"}
