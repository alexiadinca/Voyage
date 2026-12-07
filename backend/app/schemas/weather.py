"""Request and response schemas for weather trip previews and itinerary forecasts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.core.config import settings
from app.schemas.common import APIModel
from app.schemas.destination import DestinationPrimaryCategory
from app.schemas.profile import ClimatePreference
from app.schemas.trip import TravelGroup
from app.schemas.trip_save import TimeSlotName

WeatherCoverage = Literal["forecast", "partial_forecast", "historical", "unavailable"]
WeatherDaySource = Literal["forecast", "historical", "unavailable"]
WeatherCondition = Literal[
    "clear",
    "partly_cloudy",
    "cloudy",
    "fog",
    "drizzle",
    "rain",
    "heavy_rain",
    "snow",
    "thunderstorm",
    "historical_average",
    "unavailable",
]
WeatherRiskLevel = Literal["low", "moderate", "high"]
AdvisorySeverity = Literal["info", "warning", "alert"]
WeatherProviderName = Literal["open_meteo", "met_norway", "historical", "unavailable"]


class MarineSummary(APIModel):
    """Marine and sea-condition summary for coastal beach destinations."""

    sea_surface_temp_c: float | None = None
    wave_height_max_m: float | None = Field(default=None, ge=0.0)
    swell_wave_height_max_m: float | None = Field(default=None, ge=0.0)


class SnowSummary(APIModel):
    """Snowfall and snowpack summary for mountain & ski destinations."""

    snowfall_sum_cm: float | None = Field(default=None, ge=0.0)
    snow_depth_cm: float | None = Field(default=None, ge=0.0)


class WeatherSlotSummary(APIModel):
    """Aggregated forecast metrics for a local morning, afternoon, or evening window."""

    condition: WeatherCondition
    condition_label: str
    temp_c: float
    apparent_temp_c: float
    precip_prob_max_pct: int = Field(ge=0, le=100)
    precip_mm: float = Field(ge=0.0)
    wind_max_kmh: float = Field(ge=0.0)
    uv_index_max: float = Field(ge=0.0)


class WeatherDaySlots(APIModel):
    """Morning, afternoon, and evening weather breakdown in destination local time."""

    morning: WeatherSlotSummary | None = None
    afternoon: WeatherSlotSummary | None = None
    evening: WeatherSlotSummary | None = None


class WeatherAdvisory(APIModel):
    """Concise trip-level advisory surfaced in the trip weather header."""

    code: str
    severity: AdvisorySeverity
    title: str
    message: str


class IndoorAlternativeSuggestion(APIModel):
    """Ranked nearby indoor POI alternative for a weather-flagged outdoor activity."""

    poi_id: UUID
    name: str
    category: str
    distance_km: float = Field(ge=0.0)
    visit_duration_minutes: int = Field(gt=0)
    admission_cost_eur: float | None = Field(default=None, ge=0.0)
    indoor_outdoor: str
    reason: str


class TripDayWeather(APIModel):
    """Per-day weather summary, distinguishing live forecast from historical averages."""

    date: date
    day_number: int = Field(ge=1)
    source: WeatherDaySource
    condition: WeatherCondition
    condition_label: str
    wmo_code: int | None = None
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    avg_temp_c: float | None = None
    apparent_temp_max_c: float | None = None
    precip_prob_max_pct: int | None = Field(default=None, ge=0, le=100)
    precip_mm: float | None = Field(default=None, ge=0.0)
    typical_monthly_precip_mm: float | None = Field(default=None, ge=0.0)
    typical_rainy_days_per_month: float | None = Field(default=None, ge=0.0, le=31.0)
    wind_max_kmh: float | None = Field(default=None, ge=0.0)
    uv_index_max: float | None = Field(default=None, ge=0.0)
    marine: MarineSummary | None = None
    snow: SnowSummary | None = None
    day_score: float = Field(ge=0.0, le=1.0)
    slots: WeatherDaySlots | None = None


class ItineraryItemWeatherAssessment(APIModel):
    """Weather risk assessment and indoor swap suggestions for a scheduled itinerary item."""

    itinerary_item_id: UUID
    poi_id: UUID
    poi_name: str
    scheduled_date: date
    time_slot: TimeSlotName
    indoor_outdoor: str
    source: WeatherDaySource
    risk_level: WeatherRiskLevel
    is_flagged: bool
    precip_prob_max_pct: int | None = Field(default=None, ge=0, le=100)
    precip_mm: float | None = Field(default=None, ge=0.0)
    apparent_temp_c: float | None = None
    wind_max_kmh: float | None = Field(default=None, ge=0.0)
    reasons: list[str] = Field(default_factory=list)
    indoor_alternatives: list[IndoorAlternativeSuggestion] = Field(default_factory=list)


class TripWeatherResponse(APIModel):
    """Full weather, scoring, advisories, and item risk breakdown for a saved trip."""

    trip_id: UUID
    destination_slug: str
    destination_timezone: str
    primary_category: DestinationPrimaryCategory
    coverage: WeatherCoverage
    provider: WeatherProviderName
    attribution: str
    fetched_at: datetime | None = None
    is_stale: bool = False
    provider_error: bool = False
    forecast_available_from: date | None = None
    trip_weather_score: float = Field(ge=0.0, le=1.0)
    effective_rain_threshold_pct: int = Field(ge=0, le=100)
    advisories: list[WeatherAdvisory] = Field(default_factory=list)
    days: list[TripDayWeather] = Field(default_factory=list)
    item_assessments: list[ItineraryItemWeatherAssessment] = Field(default_factory=list)


class WeatherTripPreviewRequest(APIModel):
    """Batched planner preview request replacing per-destination climate fetches."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    start_date: date
    end_date: date
    destination_ids: list[UUID] | None = Field(default=None, max_length=35)
    category: DestinationPrimaryCategory | None = None
    climate_preference: ClimatePreference | None = None
    travel_group: TravelGroup | None = None
    children_count: int = Field(default=0, ge=0)
    winter_sports_interest: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_targets_and_dates(self) -> WeatherTripPreviewRequest:
        if self.destination_ids is not None:
            deduped = list(dict.fromkeys(self.destination_ids))
            self.destination_ids = deduped
        has_ids = bool(self.destination_ids)
        has_category = self.category is not None
        if not has_ids and not has_category:
            raise ValueError("Provide a non-empty 'destination_ids' list or a 'category'.")
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        trip_days = (self.end_date - self.start_date).days + 1
        if trip_days > settings.trip_max_duration_days:
            raise ValueError(
                f"Trip duration cannot exceed {settings.trip_max_duration_days} days.",
            )
        return self


class WeatherTripPreviewItem(APIModel):
    """Weather preview and trip-aware suitability score for one destination."""

    destination_id: UUID
    slug: str
    coverage: WeatherCoverage
    fetched_at: datetime | None = None
    is_stale: bool = False
    provider_error: bool = False
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    avg_temp_c: float | None = None
    precip_prob_max_pct: int | None = Field(default=None, ge=0, le=100)
    rainy_days_count: int | None = Field(default=None, ge=0)
    typical_rainy_days_per_month: float | None = Field(default=None, ge=0.0, le=31.0)
    dominant_condition: WeatherCondition
    dominant_label: str
    weather_score: float = Field(ge=0.0, le=1.0)
    suits_preference: bool = False
    summary_text: str
    highlights: list[str] = Field(default_factory=list)
    marine: MarineSummary | None = None
    snow: SnowSummary | None = None


class WeatherTripPreviewResponse(APIModel):
    """Collection of destination weather previews returned by POST /api/v1/weather/trip-preview."""

    start_date: date
    end_date: date
    items: list[WeatherTripPreviewItem] = Field(default_factory=list)
