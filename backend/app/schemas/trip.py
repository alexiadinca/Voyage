import math
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, PlainSerializer, field_validator, model_validator

from app.schemas.common import APIModel
from app.schemas.destination import DestinationPrimaryCategory
from app.schemas.profile import (
    ClimatePreference,
    ComfortPreference,
    CrowdTolerance,
    InterestScores,
    TravelPace,
)

TripStatus = Literal["draft", "saved", "archived"]
TripListFilter = Literal["saved", "draft", "archived", "all"]
TravelGroup = Literal["solo", "couple", "family", "friends"]

EurAmount = Annotated[
    Decimal,
    PlainSerializer(lambda value: float(value), return_type=float, when_used="json"),
]


def _validate_optional_score(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Score must be a number between 0 and 1, not a boolean.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Score must be a finite number.")
    return value


def _validate_budget_input(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Budget must be a positive number, not a boolean.")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Budget must be a finite number.")
        return Decimal(str(value))
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError("Budget must be a finite number.")
    return value


def _validate_traveler_count_input(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Traveler count must be a whole integer, not a boolean.")
    if isinstance(value, float):
        raise ValueError("Traveler count must be a whole integer.")
    return value


class InterestScoreOverrides(APIModel):
    """Optional per-trip overrides for individual normalized interest scores in [0, 1]."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    culture: float | None = Field(default=None, ge=0.0, le=1.0)
    nature: float | None = Field(default=None, ge=0.0, le=1.0)
    adventure: float | None = Field(default=None, ge=0.0, le=1.0)
    relaxation: float | None = Field(default=None, ge=0.0, le=1.0)
    gastronomy: float | None = Field(default=None, ge=0.0, le=1.0)
    nightlife: float | None = Field(default=None, ge=0.0, le=1.0)
    beach: float | None = Field(default=None, ge=0.0, le=1.0)
    winter_sports: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("*", mode="before")
    @classmethod
    def reject_non_finite_or_bool(cls, value: Any) -> Any:
        return _validate_optional_score(value)


class TripPreferenceOverrides(APIModel):
    """Optional trip-scoped overrides applied over the user's persistent profile defaults."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    travel_pace: TravelPace | None = None
    climate_preference: ClimatePreference | None = None
    crowd_tolerance: CrowdTolerance | None = None
    comfort_preference: ComfortPreference | None = None
    interest_scores: InterestScoreOverrides | None = None

    def to_clean_dict(self) -> dict[str, Any]:
        """Return only explicitly set override values, omitting empty nested sections."""
        cleaned: dict[str, Any] = {}
        for key in (
            "travel_pace",
            "climate_preference",
            "crowd_tolerance",
            "comfort_preference",
        ):
            value = getattr(self, key)
            if value is not None:
                cleaned[key] = value

        if self.interest_scores is not None:
            score_overrides = self.interest_scores.model_dump(exclude_none=True)
            if score_overrides:
                cleaned["interest_scores"] = score_overrides

        return cleaned


class EffectiveTripPreferences(APIModel):
    """Resolved trip preferences combining profile defaults with trip-scoped overrides."""

    travel_pace: TravelPace
    climate_preference: ClimatePreference
    crowd_tolerance: CrowdTolerance
    comfort_preference: ComfortPreference
    interest_scores: InterestScores
    overridden_fields: list[str] = Field(default_factory=list)


class TripDraftCreateRequest(APIModel):
    """Payload accepted by POST /api/v1/trips to create a private trip draft."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    start_date: date = Field(description="Inclusive trip start date (ISO YYYY-MM-DD).")
    end_date: date = Field(description="Inclusive trip end date (ISO YYYY-MM-DD).")
    total_budget_eur: Decimal = Field(
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        description="Total group trip budget in EUR.",
    )
    traveler_count: int = Field(ge=1, description="Whole number of travelers in the group.")
    travel_group: TravelGroup | None = Field(
        default=None,
        description="Who travels together: solo, couple, family or friends.",
    )
    children_count: int = Field(
        default=0,
        ge=0,
        description="How many of the travelers are children; at least one adult must travel.",
    )
    destination_id: UUID | None = Field(
        default=None,
        description="Optional supported destination UUID when the destination is already known.",
    )
    preference_overrides: TripPreferenceOverrides | None = Field(
        default=None,
        description="Optional preference overrides scoped strictly to this trip.",
    )

    @field_validator("total_budget_eur", mode="before")
    @classmethod
    def normalize_budget(cls, value: Any) -> Any:
        return _validate_budget_input(value)

    @field_validator("traveler_count", "children_count", mode="before")
    @classmethod
    def validate_traveler_count(cls, value: Any) -> Any:
        return _validate_traveler_count_input(value)


class TripDraftUpdateRequest(APIModel):
    """Payload accepted by PATCH /api/v1/trips/{trip_id} to update a private trip draft."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    start_date: date | None = None
    end_date: date | None = None
    total_budget_eur: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    traveler_count: int | None = Field(default=None, ge=1)
    travel_group: TravelGroup | None = None
    children_count: int | None = Field(default=None, ge=0)
    destination_id: UUID | None = None
    preference_overrides: TripPreferenceOverrides | None = None

    @field_validator("total_budget_eur", mode="before")
    @classmethod
    def normalize_budget(cls, value: Any) -> Any:
        return _validate_budget_input(value)

    @field_validator("traveler_count", "children_count", mode="before")
    @classmethod
    def validate_traveler_count(cls, value: Any) -> Any:
        return _validate_traveler_count_input(value)


class TripDestinationSummary(APIModel):
    """Summary of the destination associated with a trip draft."""

    id: UUID
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    timezone: str
    eligible_for_full_planning: bool
    usable_poi_count: int = Field(ge=0)


class TripDestinationAssignRequest(APIModel):
    """Payload accepted by PUT /api/v1/trips/{trip_id}/destination."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    destination_id: UUID | None = Field(
        default=None,
        description="UUID of the chosen supported destination.",
    )
    destination_slug: str | None = Field(
        default=None,
        min_length=1,
        description="Slug of the chosen supported destination (e.g. 'paris').",
    )

    @model_validator(mode="after")
    def validate_single_identifier(self) -> "TripDestinationAssignRequest":
        has_id = self.destination_id is not None
        has_slug = self.destination_slug is not None
        if has_id == has_slug:
            raise ValueError(
                "Provide exactly one of 'destination_id' or 'destination_slug'.",
            )
        if self.destination_slug is not None:
            self.destination_slug = self.destination_slug.lower()
        return self


class TripDraftResponse(APIModel):
    """Owner-scoped trip draft representation returned by /api/v1/trips endpoints."""

    id: UUID
    user_id: UUID
    destination_id: UUID | None = None
    destination: TripDestinationSummary | None = None
    status: TripStatus
    start_date: date
    end_date: date
    trip_days: int = Field(ge=1)
    total_budget_eur: EurAmount
    traveler_count: int = Field(ge=1)
    travel_group: TravelGroup | None = None
    children_count: int = Field(default=0, ge=0)
    budget_per_person_eur: EurAmount
    preference_overrides: TripPreferenceOverrides
    effective_preferences: EffectiveTripPreferences
    profile_revision: int | None = Field(default=None, ge=0)
    created_at: datetime
    updated_at: datetime


class TripListItem(APIModel):
    """Owner-scoped summary item returned by GET /api/v1/trips."""

    id: UUID
    status: TripStatus
    destination_id: UUID | None = None
    destination_slug: str | None = None
    destination: str | None = None
    country: str | None = None
    start_date: date
    end_date: date
    trip_days: int = Field(ge=1)
    day_count: int = Field(ge=1)
    stop_count: int = Field(default=0, ge=0)
    total_budget_eur: EurAmount
    traveler_count: int = Field(ge=1)
    travel_group: TravelGroup | None = None
    children_count: int = Field(default=0, ge=0)
    budget_per_person_eur: EurAmount
    estimated_total_eur: EurAmount | None = None
    saved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TripListResponse(APIModel):
    """Paginated trip list response returned by GET /api/v1/trips."""

    items: list[TripListItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
