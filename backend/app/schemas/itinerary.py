from datetime import date, time
from typing import Literal

from pydantic import ConfigDict, Field

from app.schemas.common import APIModel

CandidatePriorityTier = Literal["pinned", "selected", "recommended"]
TimeSlotName = Literal["morning", "afternoon", "evening"]
OpeningHoursStatus = Literal["known", "unknown", "unverified"]
InfeasibilityReasonCode = Literal[
    "closed_during_trip_dates",
    "outside_scheduling_windows",
    "exceeds_max_window_duration",
    "insufficient_time_capacity",
    "duplicate_unrequested_repeat",
]


class ItineraryCandidate(APIModel):
    """Candidate POI considered by the deterministic itinerary generation engine."""

    poi_id: str = Field(min_length=1, description="Unique identifier of the candidate POI.")
    name: str = Field(min_length=1, description="Display name of the candidate POI.")
    category: str = Field(min_length=1, description="Primary Voyage POI category.")
    latitude: float = Field(ge=-90.0, le=90.0, description="WGS84 latitude.")
    longitude: float = Field(ge=-180.0, le=180.0, description="WGS84 longitude.")
    visit_duration_minutes: int = Field(gt=0, description="Estimated visit duration in minutes.")
    recommendation_score: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="Personalized recommendation score in [0, 100].",
    )
    pinned: bool = Field(
        default=False,
        description="True when the traveler explicitly pinned this attraction.",
    )
    selected_by_user: bool = Field(
        default=False,
        description="True when the traveler added this attraction to their shortlist.",
    )
    opening_hours: str | None = Field(
        default=None,
        description="OSM opening_hours string when known; null when unavailable.",
    )
    admission_cost_eur: float | None = Field(
        default=None,
        ge=0.0,
        description="Admission cost in EUR when known; null when unavailable.",
    )
    admission_fee_status: str = Field(
        default="unknown",
        description="Fee availability status (free, known_amount, paid_unknown_amount, unknown).",
    )
    indoor_outdoor: str = Field(
        default="unknown",
        description="Indoor/outdoor classification.",
    )
    interest_tags: list[str] = Field(
        default_factory=list,
        description="Secondary interest and attribute tags.",
    )
    website: str | None = Field(default=None, description="Optional informational URL.")
    allow_repeat: bool = Field(
        default=False,
        description="True only when the traveler explicitly requests repeating this POI.",
    )

    @property
    def priority_tier(self) -> CandidatePriorityTier:
        """Return the candidate's deterministic scheduling priority tier."""
        if self.pinned:
            return "pinned"
        if self.selected_by_user:
            return "selected"
        return "recommended"


class GeographicCluster(APIModel):
    """Geographically proximate group of POI candidates."""

    cluster_id: int = Field(ge=0)
    centroid_latitude: float
    centroid_longitude: float
    candidates: list[ItineraryCandidate]
    pinned_count: int = Field(ge=0)
    selected_count: int = Field(ge=0)
    total_duration_minutes: int = Field(ge=0)


class DayCandidatePlan(APIModel):
    """Candidate pool assigned to a single trip day prior to time-slot allocation."""

    day_index: int = Field(ge=1, description="1-based day number within the trip.")
    cluster_ids: list[int] = Field(default_factory=list)
    candidates: list[ItineraryCandidate] = Field(default_factory=list)
    pinned_count: int = Field(ge=0)
    selected_count: int = Field(ge=0)
    estimated_total_minutes: int = Field(ge=0)


class CandidateGroupingResult(APIModel):
    """Deterministic grouping of nearby POI candidates across trip days."""

    day_count: int = Field(ge=1, le=7)
    prioritized_candidates: list[ItineraryCandidate] = Field(default_factory=list)
    clusters: list[GeographicCluster] = Field(default_factory=list)
    day_plans: list[DayCandidatePlan] = Field(default_factory=list)


class TimeWindowSpec(APIModel):
    """Scheduling window inside a local trip day."""

    slot: TimeSlotName
    start_time: time
    end_time: time


class ScheduledItineraryItem(APIModel):
    """Single non-overlapping scheduled POI visit inside an itinerary day."""

    poi_id: str
    name: str
    category: str
    latitude: float
    longitude: float
    scheduled_date: date
    time_slot: TimeSlotName
    start_time: time
    end_time: time
    duration_minutes: int = Field(gt=0)
    position: int = Field(ge=1)
    priority_tier: CandidatePriorityTier
    pinned: bool = False
    selected_by_user: bool = False
    opening_hours: str | None = None
    opening_hours_status: OpeningHoursStatus = "unknown"
    opening_hours_warning: str | None = None
    admission_cost_eur: float | None = Field(default=None, ge=0.0)
    admission_fee_status: str = "unknown"
    indoor_outdoor: str = "unknown"
    website: str | None = None


class ItineraryDay(APIModel):
    """Ordered schedule for one calendar date in the destination's local timezone."""

    day_index: int = Field(ge=1)
    scheduled_date: date
    items: list[ScheduledItineraryItem] = Field(default_factory=list)
    total_scheduled_minutes: int = Field(default=0, ge=0)
    free_minutes: int = Field(default=0, ge=0)


class InfeasibleSelection(APIModel):
    """Explanation for a candidate selection that could not be scheduled."""

    poi_id: str
    name: str
    category: str
    priority_tier: CandidatePriorityTier
    pinned: bool = False
    selected_by_user: bool = False
    reason_code: InfeasibilityReasonCode
    explanation: str


class GeneratedItinerary(APIModel):
    """Complete deterministic day-by-day itinerary produced by the scheduler."""

    destination_slug: str
    timezone: str
    start_date: date
    end_date: date
    day_count: int = Field(ge=1, le=7)
    days: list[ItineraryDay]
    unscheduled_candidates: list[ItineraryCandidate] = Field(default_factory=list)
    infeasible_selections: list[InfeasibleSelection] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class GenerateItineraryRequest(APIModel):
    """Optional request parameters for POST /api/v1/trips/{trip_id}/generate."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    max_candidates: int = Field(
        default=40,
        ge=5,
        le=100,
        description="Maximum total candidate POIs fed into the itinerary scheduler.",
    )
    include_ranked_alternatives: bool = Field(
        default=True,
        description="Fill remaining trip slots with top-ranked destination POIs beyond shortlist.",
    )
    transition_minutes: int = Field(
        default=15,
        ge=0,
        le=60,
        description="Minimum gap in minutes inserted between consecutive visits in one window.",
    )
