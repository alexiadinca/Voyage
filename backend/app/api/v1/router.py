from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin,
    admin_destinations,
    auth,
    destination_ratings,
    destinations,
    profile,
    recommendations,
    trips,
    weather,
)
from app.core.database import check_db_connection
from app.schemas.health import DatabaseHealthResponse, HealthResponse

api_router = APIRouter()
api_router.include_router(admin.router)
api_router.include_router(auth.router)
api_router.include_router(admin_destinations.router)
api_router.include_router(destination_ratings.router)
api_router.include_router(destination_ratings.picks_router)
api_router.include_router(destinations.router)
api_router.include_router(profile.router)
api_router.include_router(recommendations.router)
api_router.include_router(trips.router)
api_router.include_router(weather.router)


@api_router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service liveness check",
    tags=["system"],
)
def health() -> HealthResponse:
    """Liveness check used by the frontend and deployment platform."""
    return HealthResponse(status="ok")


@api_router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": DatabaseHealthResponse,
            "description": "Database is unconfigured or unreachable.",
        },
    },
    summary="Database readiness check",
    tags=["system"],
)
def health_db() -> DatabaseHealthResponse | JSONResponse:
    """Verify live connectivity to the configured PostgreSQL database."""
    ok, state = check_db_connection()
    if ok:
        return DatabaseHealthResponse(status="ok", database=state)

    payload = DatabaseHealthResponse(status="degraded", database=state)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(),
    )
