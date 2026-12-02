from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.schemas.common import APIModel


class TripShortlistItemInput(APIModel):
    """Single POI selection entry accepted by PUT /api/v1/trips/{trip_id}/shortlist."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    poi_id: UUID = Field(description="UUID of the selected or deselected point of interest.")
    selected_by_user: bool = Field(
        default=True,
        description="Whether this POI is actively included in the traveler's shortlist.",
    )
    pinned: bool = Field(
        default=False,
        description="Whether this POI is pinned as a priority visit for itinerary scheduling.",
    )

    @model_validator(mode="after")
    def validate_pin_requires_selection(self) -> "TripShortlistItemInput":
        if self.pinned and not self.selected_by_user:
            raise ValueError("A POI cannot be pinned unless selected_by_user is true.")
        return self


class TripShortlistUpdateRequest(APIModel):
    """Payload accepted by PUT /api/v1/trips/{trip_id}/shortlist."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    items: list[TripShortlistItemInput] = Field(
        default_factory=list,
        description="Complete shortlist of selected/pinned (or explicitly deselected) POIs.",
    )


class TripShortlistItem(APIModel):
    """Persisted shortlist selection joined with core POI metadata."""

    poi_id: UUID
    selected_by_user: bool
    pinned: bool
    name: str
    category: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    visit_duration_minutes: int = Field(gt=0)
    admission_cost_eur: float | None = Field(default=None, ge=0.0)
    admission_fee_status: str
    opening_hours: str | None = None
    indoor_outdoor: str
    website: str | None = None
    created_at: datetime
    updated_at: datetime


class TripShortlistResponse(APIModel):
    """Owner-scoped shortlist response returned by GET and PUT /trips/{trip_id}/shortlist."""

    trip_id: UUID
    destination_id: UUID | None = None
    items: list[TripShortlistItem]
    total: int = Field(ge=0)
    pinned_count: int = Field(ge=0)
    selected_count: int = Field(ge=0)
