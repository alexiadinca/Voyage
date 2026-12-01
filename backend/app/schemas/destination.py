from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import APIModel
from app.schemas.profile import InterestScores

DestinationPrimaryCategory = Literal[
    "city_break_cultural",
    "beach_seaside",
    "mountain_ski",
    "nature_adventure",
]


class DestinationAffordability(APIModel):
    """Indicative EUR cost references and crowding indicator for a destination."""

    indicative_daily_cost_eur: float = Field(gt=0)
    accommodation_economy_eur: float = Field(gt=0)
    accommodation_standard_eur: float = Field(gt=0)
    accommodation_premium_eur: float = Field(gt=0)
    daily_food_eur: float = Field(gt=0)
    daily_local_transport_eur: float = Field(ge=0)
    crowding_index: float = Field(ge=0.0, le=1.0)


class MonthlyClimateRecord(APIModel):
    """Historical monthly climate characteristics for a destination."""

    month: int = Field(ge=1, le=12)
    avg_temp_c: float
    avg_precipitation_mm: float = Field(ge=0.0)
    rainy_days: float = Field(ge=0.0, le=31.0)


class DestinationPlanningEligibility(APIModel):
    """POI coverage readiness and eligibility for full trip planning."""

    eligible_for_full_planning: bool = False
    usable_poi_count: int = Field(default=0, ge=0)
    category_counts: dict[str, int] = Field(default_factory=dict)
    manual_verification_status: str = "pending"


class DestinationSummary(APIModel):
    """Public destination catalog entry exposed by GET /api/v1/destinations."""

    id: UUID
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    timezone: str
    description: str
    supported_categories: list[str]
    active: bool
    interest_scores: InterestScores
    affordability: DestinationAffordability
    planning_eligibility: DestinationPlanningEligibility


class DestinationDetail(DestinationSummary):
    """Detailed destination record including 12 monthly climate records."""

    monthly_climate: list[MonthlyClimateRecord]


class DestinationListResponse(APIModel):
    """Collection response returned by GET /api/v1/destinations."""

    items: list[DestinationSummary]
    total: int = Field(ge=0)
