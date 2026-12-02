import math
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.schemas.common import APIModel
from app.schemas.shortlist import TripShortlistItem, TripShortlistItemInput
from app.schemas.trip import EurAmount, TripDraftResponse

TimeSlotName = Literal["morning", "afternoon", "evening"]
OpeningHoursStatus = Literal["known", "unknown", "unverified"]


def _validate_non_negative_eur(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("Amount must be a non-negative number, not a boolean.")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Amount must be a finite number.")
        return Decimal(str(value))
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError("Amount must be a finite number.")
    return value


class ItineraryItemInput(APIModel):
    """Single scheduled POI visit accepted by POST /api/v1/trips/{trip_id}/save."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    poi_id: UUID
    scheduled_date: date
    start_time: time
    end_time: time
    time_slot: TimeSlotName | None = None
    position: int | None = Field(default=None, ge=1)
    opening_hours_status: OpeningHoursStatus = "unknown"
    opening_hours_warning: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_time_order(self) -> "ItineraryItemInput":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be strictly after start_time.")
        return self


class ItineraryItemPatchRequest(APIModel):
    """Partial update payload accepted by PATCH /api/v1/trips/{trip_id}/items/{item_id}."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    poi_id: UUID | None = None
    scheduled_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    time_slot: TimeSlotName | None = None
    opening_hours_status: OpeningHoursStatus | None = None
    opening_hours_warning: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_time_order_if_both_present(self) -> "ItineraryItemPatchRequest":
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValueError("end_time must be strictly after start_time.")
        return self


class TripCostBreakdown(APIModel):
    """Categorized EUR cost components for a trip itinerary."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    accommodation_eur: EurAmount = Field(ge=Decimal("0"))
    food_eur: EurAmount = Field(ge=Decimal("0"))
    local_transport_eur: EurAmount = Field(ge=Decimal("0"))
    attractions_eur: EurAmount = Field(ge=Decimal("0"))
    unknown_admission_count: int = Field(default=0, ge=0)

    @field_validator(
        "accommodation_eur",
        "food_eur",
        "local_transport_eur",
        "attractions_eur",
        mode="before",
    )
    @classmethod
    def validate_non_negative_amounts(cls, value: Any) -> Any:
        return _validate_non_negative_eur(value)


class TripCostEstimateInput(APIModel):
    """Optional precomputed cost breakdown payload accepted when saving a trip."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    estimated_total_eur: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    cost_breakdown: TripCostBreakdown
    warnings: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    is_indicative: bool = True

    @field_validator("estimated_total_eur", mode="before")
    @classmethod
    def normalize_total(cls, value: Any) -> Any:
        return _validate_non_negative_eur(value)


class TripCostEstimateResponse(APIModel):
    """Saved indicative cost breakdown returned with a saved trip itinerary."""

    estimated_total_eur: EurAmount
    user_budget_eur: EurAmount
    remaining_budget_eur: EurAmount
    cost_breakdown: TripCostBreakdown
    warnings: list[str]
    exclusions: list[str]
    is_indicative: bool
    calculated_at: datetime


class SavedItineraryItemResponse(APIModel):
    """Persisted scheduled POI visit joined with attraction metadata."""

    id: UUID
    poi_id: UUID
    name: str
    category: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    scheduled_date: date
    time_slot: TimeSlotName
    start_time: time
    end_time: time
    duration_minutes: int = Field(gt=0)
    position: int = Field(ge=1)
    opening_hours: str | None = None
    opening_hours_status: OpeningHoursStatus
    opening_hours_warning: str | None = None
    admission_cost_eur: float | None = Field(default=None, ge=0.0)
    admission_fee_status: str
    indoor_outdoor: str
    website: str | None = None
    notes: str | None = None


class TripSaveRequest(APIModel):
    """Payload accepted by POST /api/v1/trips/{trip_id}/save."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    items: list[ItineraryItemInput] = Field(min_length=1)
    shortlist: list[TripShortlistItemInput] | None = None
    cost_estimate: TripCostEstimateInput | None = None


class SavedTripDetailResponse(TripDraftResponse):
    """Full saved trip payload restoring dates, shortlist, ordered items, and cost breakdown."""

    saved_at: datetime | None = None
    shortlist: list[TripShortlistItem] = Field(default_factory=list)
    itinerary_items: list[SavedItineraryItemResponse] = Field(default_factory=list)
    cost_estimate: TripCostEstimateResponse | None = None
