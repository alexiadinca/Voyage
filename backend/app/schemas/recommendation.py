"""Request and response schemas for ML destination recommendations (VOY-99, Spec §14.3–14.4)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.core.config import settings
from app.schemas.common import APIModel
from app.schemas.destination import DestinationPrimaryCategory
from app.schemas.poi import AdmissionFeeStatus, IndoorOutdoor, POICategory
from app.schemas.profile import (
    ClimatePreference,
    ComfortPreference,
    CrowdTolerance,
    TravelPace,
)

BudgetFit = Literal["within", "above"]
SeasonalSource = Literal["historical_monthly_climate", "annual_climate_average"]


class DestinationRecommendationRequest(APIModel):
    """Input payload for ``POST /api/v1/recommendations/destinations``."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    start_date: date = Field(description="Inclusive trip start date (ISO YYYY-MM-DD).")
    end_date: date = Field(description="Inclusive trip end date (ISO YYYY-MM-DD).")
    budget_eur: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Total trip budget in EUR across all travelers.",
    )
    traveler_count: int = Field(
        ge=1,
        le=20,
        description="Total number of travelers in the group.",
    )
    category: DestinationPrimaryCategory | None = Field(
        default=None,
        description="Optional primary tourism category filter.",
    )
    climate_preference: ClimatePreference | None = Field(
        default=None,
        description="Optional trip-only override for the user's saved climate preference.",
    )
    comfort_preference: ComfortPreference | None = Field(
        default=None,
        description="Optional trip-only override for the user's saved comfort tier.",
    )
    crowd_tolerance: CrowdTolerance | None = Field(
        default=None,
        description="Optional trip-only override for the user's saved crowd tolerance.",
    )
    travel_pace: TravelPace | None = Field(
        default=None,
        description="Optional trip-only override for the user's saved travel pace.",
    )

    @model_validator(mode="after")
    def _validate_dates(self) -> "DestinationRecommendationRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        trip_days = (self.end_date - self.start_date).days + 1
        if trip_days > settings.trip_max_duration_days:
            raise ValueError(
                f"Trip duration cannot exceed {settings.trip_max_duration_days} days "
                f"(got {trip_days})."
            )
        return self


class RecommendationClimateSummary(APIModel):
    """Historical seasonal climate averaged across the requested trip dates."""

    months: list[int] = Field(description="Calendar months (1–12) spanned by the trip.")
    avg_temp_c: float = Field(description="Day-weighted historical average temperature (°C).")
    rainy_days: float = Field(description="Day-weighted historical rainy days per month.")


class DestinationRecommendationItem(APIModel):
    """One ranked eligible destination returned by ``POST /api/v1/recommendations/destinations``."""

    destination_id: UUID
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    compatibility_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Predicted compatibility score in [0, 100].",
    )
    estimated_cost_eur: float = Field(
        ge=0.0,
        description=(
            "Indicative EUR trip cost (accommodation, food, local transport; excludes flights)."
        ),
    )
    indicative_daily_cost_eur: float = Field(
        gt=0.0,
        description="Indicative daily per-person EUR reference cost.",
    )
    budget_fit: BudgetFit = Field(
        description="Whether estimated_cost_eur fits within budget_eur ('within' or 'above').",
    )
    climate: RecommendationClimateSummary | None = Field(
        default=None,
        description="Historical climate summary for the requested travel dates.",
    )
    recommendation_reasons: list[str] = Field(
        default_factory=list,
        description="Human-readable reasons explaining the ranking.",
    )
    model_version: str = Field(
        description="Version identifier of the model or fallback that scored this destination.",
    )


class DestinationRecommendationsResponse(APIModel):
    """Complete destination ranking returned by ``POST /api/v1/recommendations/destinations``."""

    model_version: str = Field(
        description="Version identifier of the ML artifact (or logged baseline fallback).",
    )
    is_fallback: bool = Field(
        default=False,
        description="True when the weighted-baseline fallback was used instead of the ML artifact.",
    )
    ranked_at: datetime = Field(description="UTC timestamp when the ranking was generated.")
    seasonal_source: SeasonalSource = Field(
        description="Source of seasonal climate inputs used during scoring.",
    )
    trip_days: int = Field(ge=1)
    budget_eur: float = Field(gt=0.0)
    traveler_count: int = Field(ge=1)
    total: int = Field(ge=0)
    items: list[DestinationRecommendationItem]


class POIRecommendationRequest(APIModel):
    """Input payload for ``POST /api/v1/recommendations/pois`` (VOY-21, Model 2)."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    destination_slug: str = Field(
        min_length=1,
        max_length=80,
        description="Confirmed destination slug (e.g. 'bucharest', 'paris').",
    )
    trip_id: UUID | None = Field(
        default=None,
        description=(
            "Optional owner-scoped trip ID whose effective preferences override profile defaults."
        ),
    )
    top_k: int = Field(
        default=15,
        ge=1,
        le=50,
        description="Number of diverse top picks to highlight.",
    )
    include_all: bool = Field(
        default=False,
        description=(
            "When true, return all eligible destination POIs ordered with the diverse Top-K "
            "first followed by remaining POIs by score."
        ),
    )
    categories: list[POICategory] | None = Field(
        default=None,
        description="Optional subset of POI categories to restrict scoring to.",
    )
    crowd_tolerance: CrowdTolerance | None = Field(
        default=None,
        description="Optional request-only override for crowd tolerance.",
    )
    comfort_preference: ComfortPreference | None = Field(
        default=None,
        description="Optional request-only override for comfort tier.",
    )
    travel_pace: TravelPace | None = Field(
        default=None,
        description="Optional request-only override for travel pace.",
    )

    @field_validator("destination_slug", mode="before")
    @classmethod
    def _normalize_slug(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class POIRecommendationItem(APIModel):
    """One ranked curated POI returned by ``POST /api/v1/recommendations/pois``."""

    poi_id: str
    name: str
    category: POICategory
    interest_tags: list[str] = Field(default_factory=list)
    latitude: float
    longitude: float
    compatibility_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Predicted compatibility score in [0, 100].",
    )
    is_top_pick: bool = Field(
        default=False,
        description="True when selected into the diversity-aware Top-K highlights.",
    )
    top_pick_rank: int | None = Field(
        default=None,
        ge=1,
        description="1-based highlight rank (1..top_k) when is_top_pick is true.",
    )
    is_hidden_gem: bool = False
    rating: float | None = None
    review_count: int | None = None
    visit_duration_minutes: int = Field(gt=0)
    admission_cost_eur: float | None = None
    admission_fee_status: AdmissionFeeStatus = "unknown"
    opening_hours: str | None = None
    indoor_outdoor: IndoorOutdoor = "unknown"
    image_url: str | None = None
    recommendation_reasons: list[str] = Field(
        default_factory=list,
        description="Grounded human-readable reasons explaining the match.",
    )
    model_version: str = Field(
        description="Version identifier of the model or fallback that scored this POI.",
    )


class POIRecommendationsResponse(APIModel):
    """Complete POI ranking returned by ``POST /api/v1/recommendations/pois``."""

    destination_slug: str
    model_version: str = Field(
        description="Version identifier of the Model 2 artifact (or logged heuristic fallback).",
    )
    is_fallback: bool = Field(
        default=False,
        description="True when the curated_heuristic_v1 fallback was used instead of Model 2.",
    )
    ranked_at: datetime = Field(description="UTC timestamp when the ranking was generated.")
    top_k: int = Field(ge=1)
    total_candidates: int = Field(ge=0)
    total_returned: int = Field(ge=0)
    has_place_tags: bool = Field(
        description="True when the traveler profile had canonical place_tags available.",
    )
    items: list[POIRecommendationItem]
