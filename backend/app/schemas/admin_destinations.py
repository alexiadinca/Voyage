import math
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.schemas.common import APIModel
from app.schemas.destination import DestinationDetail

EDITABLE_SCORE_FIELDS: tuple[str, ...] = (
    "culture_score",
    "nature_score",
    "adventure_score",
    "relaxation_score",
    "gastronomy_score",
    "nightlife_score",
    "beach_score",
    "winter_sports_score",
    "crowding_index",
)

EDITABLE_COST_FIELDS: tuple[str, ...] = (
    "accommodation_economy_eur",
    "accommodation_standard_eur",
    "accommodation_premium_eur",
    "daily_food_eur",
    "daily_local_transport_eur",
)

EDITABLE_FEATURE_FIELDS: tuple[str, ...] = EDITABLE_SCORE_FIELDS + EDITABLE_COST_FIELDS


def _reject_bool_or_non_finite(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Value must be a finite number, not a boolean.")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("Numeric value cannot be empty.")
        try:
            numeric = float(stripped)
        except ValueError as exc:
            raise ValueError("Value must be a valid finite number.") from exc
    elif isinstance(value, (int, float)):
        numeric = float(value)
    else:
        return value

    if not math.isfinite(numeric):
        raise ValueError("Value must be a finite number.")
    return numeric


class DestinationFeaturesPatchRequest(APIModel):
    """Partial update of editable destination scores, crowding, and EUR cost inputs."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    culture_score: float | None = Field(default=None, ge=0.0, le=1.0)
    nature_score: float | None = Field(default=None, ge=0.0, le=1.0)
    adventure_score: float | None = Field(default=None, ge=0.0, le=1.0)
    relaxation_score: float | None = Field(default=None, ge=0.0, le=1.0)
    gastronomy_score: float | None = Field(default=None, ge=0.0, le=1.0)
    nightlife_score: float | None = Field(default=None, ge=0.0, le=1.0)
    beach_score: float | None = Field(default=None, ge=0.0, le=1.0)
    winter_sports_score: float | None = Field(default=None, ge=0.0, le=1.0)
    crowding_index: float | None = Field(default=None, ge=0.0, le=1.0)

    accommodation_economy_eur: float | None = Field(default=None, gt=0.0)
    accommodation_standard_eur: float | None = Field(default=None, gt=0.0)
    accommodation_premium_eur: float | None = Field(default=None, gt=0.0)
    daily_food_eur: float | None = Field(default=None, gt=0.0)
    daily_local_transport_eur: float | None = Field(default=None, ge=0.0)

    @field_validator("*", mode="before")
    @classmethod
    def validate_numeric(cls, value: Any) -> Any:
        return _reject_bool_or_non_finite(value)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "DestinationFeaturesPatchRequest":
        provided = {
            field: getattr(self, field)
            for field in EDITABLE_FEATURE_FIELDS
            if getattr(self, field) is not None
        }
        if not provided:
            raise ValueError("Provide at least one editable feature field to update.")
        return self


class DestinationFeatureChangeItem(APIModel):
    """Single logged adjustment to a destination feature column."""

    id: UUID
    destination_id: UUID
    destination_slug: str
    destination_city: str
    field: str
    old_value: float
    new_value: float
    changed_by: UUID | None = None
    changed_by_email: str | None = None
    changed_at: datetime


class DestinationFeatureChangeListResponse(APIModel):
    """Audit log returned by GET /api/v1/admin/destinations/changes."""

    items: list[DestinationFeatureChangeItem]
    total: int = Field(ge=0)


class DestinationFeaturesUpdateResponse(APIModel):
    """Result of PATCH /api/v1/admin/destinations/{slug}/features."""

    destination: DestinationDetail
    changes: list[DestinationFeatureChangeItem]
