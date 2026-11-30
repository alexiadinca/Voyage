from typing import Literal

from pydantic import Field

from app.schemas.common import APIModel


class HealthResponse(APIModel):
    """Liveness response for GET /api/v1/health."""

    status: Literal["ok"] = Field(default="ok", description="Service liveness status.")


class DatabaseHealthResponse(APIModel):
    """Database readiness response for GET /api/v1/health/db."""

    status: Literal["ok", "degraded"] = Field(description="Overall readiness state.")
    database: Literal["connected", "unconfigured", "unavailable"] = Field(
        description="PostgreSQL connection state.",
    )
