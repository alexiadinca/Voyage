from datetime import date
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.schemas.common import APIModel
from app.schemas.poi import (
    DEFAULT_OSM_ATTRIBUTION,
    AdmissionFeeStatus,
    IndoorOutdoor,
    POICategory,
)


class POIRecommendationRequest(APIModel):
    """Request payload for POST /api/v1/recommendations/pois."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    destination_slug: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Confirmed destination slug when ranking outside a trip draft.",
    )
    trip_id: UUID | None = Field(
        default=None,
        description="Optional owner-scoped trip ID providing destination, dates, and budget.",
    )
    start_date: date | None = Field(
        default=None,
        description="Optional trip start date for seasonal suitability.",
    )
    end_date: date | None = Field(
        default=None,
        description="Optional trip end date for seasonal suitability.",
    )
    budget_per_person_eur: float | None = Field(
        default=None,
        gt=0.0,
        description="Optional per-traveler budget in EUR used to derive activity budget fit.",
    )
    top_n: int = Field(
        default=15,
        ge=1,
        le=50,
        description="Maximum number of diverse top recommendations to highlight.",
    )
    categories: list[POICategory] | None = Field(
        default=None,
        description="Optional primary category filter applied before scoring.",
    )
    limit: int = Field(
        default=200,
        ge=1,
        le=500,
        description="Maximum number of scored POI items returned in `items`.",
    )

    @model_validator(mode="after")
    def validate_anchor_and_dates(self) -> "POIRecommendationRequest":
        if self.trip_id is None and not self.destination_slug:
            raise ValueError("Provide either 'trip_id' or 'destination_slug'.")
        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("'end_date' must be on or after 'start_date'.")
        return self


class POIScoreBreakdown(APIModel):
    """Component subscores in [0, 100] combined with 50/20/15/15 weights."""

    interest_score: float = Field(ge=0.0, le=100.0)
    budget_score: float = Field(ge=0.0, le=100.0)
    season_score: float = Field(ge=0.0, le=100.0)
    data_quality_score: float = Field(ge=0.0, le=100.0)


class RecommendedPOI(APIModel):
    """Scored and annotated point of interest returned by POST /api/v1/recommendations/pois."""

    poi_id: str
    name: str
    category: POICategory
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    recommendation_score: float = Field(ge=0.0, le=100.0)
    estimated_cost_eur: float | None = Field(default=None, ge=0.0)
    admission_fee_status: AdmissionFeeStatus = "unknown"
    estimated_duration_minutes: int | None = Field(default=None, gt=0)
    opening_hours: str | None = None
    indoor_outdoor: IndoorOutdoor = "unknown"
    website: str | None = None
    is_top_recommendation: bool = False
    top_rank: int | None = Field(default=None, ge=1)
    score_breakdown: POIScoreBreakdown
    recommendation_reasons: list[str] = Field(default_factory=list)


class POIRecommendationsResponse(APIModel):
    """Ranked POI recommendations and diversity-selected top highlights."""

    destination_slug: str
    trip_id: UUID | None = None
    total_evaluated: int = Field(ge=0)
    top_count: int = Field(ge=0)
    weights: dict[str, float]
    top_recommendations: list[RecommendedPOI] = Field(default_factory=list)
    items: list[RecommendedPOI] = Field(default_factory=list)
    source_attribution: str = DEFAULT_OSM_ATTRIBUTION
