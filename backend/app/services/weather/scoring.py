"""Pure deterministic weather aggregation, trip scoring, and indoor swap ranking."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any
from uuid import UUID

from app.schemas.destination import DestinationPrimaryCategory
from app.schemas.profile import ClimatePreference, InterestScores
from app.schemas.trip import TravelGroup
from app.schemas.trip_save import SavedItineraryItemResponse, TimeSlotName
from app.schemas.weather import (
    IndoorAlternativeSuggestion,
    ItineraryItemWeatherAssessment,
    MarineSummary,
    SnowSummary,
    TripDayWeather,
    WeatherAdvisory,
    WeatherCondition,
    WeatherDaySlots,
    WeatherProviderName,
    WeatherRiskLevel,
    WeatherSlotSummary,
)
from app.services.itinerary_candidates import haversine_km
from app.services.weather.wmo import (
    is_liquid_rain_wmo,
    is_severe_rain_or_storm_wmo,
    is_thunderstorm_wmo,
    map_wmo_code,
)

DEFAULT_BASE_RAIN_THRESHOLD = 60
DEFAULT_FAMILY_RAIN_THRESHOLD = 45

_CLIMATE_BANDS: dict[str, tuple[float, float]] = {
    "cold": (-10.0, 6.0),
    "cool": (6.0, 16.0),
    "mild": (14.0, 24.0),
    "warm": (22.0, 33.0),
}

_SLOT_HOURS: dict[TimeSlotName, tuple[int, int]] = {
    "morning": (9, 12),
    "afternoon": (13, 17),
    "evening": (18, 21),
}

_WINTER_SKI_MONTHS: frozenset[int] = frozenset({11, 12, 1, 2, 3, 4})

_CATEGORY_INTEREST_FIELD: dict[str, str] = {
    "museum": "culture",
    "landmark": "culture",
    "park": "nature",
    "nature": "nature",
    "adventure": "adventure",
    "restaurant": "gastronomy",
    "cafe": "gastronomy",
    "entertainment": "nightlife",
    "nightlife": "nightlife",
    "other": "relaxation",
}


@dataclass(frozen=True)
class HourlyWeatherPoint:
    """Single hourly forecast observation in destination local time."""

    local_date: date
    local_hour: int
    temperature_2m: float
    apparent_temperature: float
    precipitation_probability: int
    precipitation: float
    weather_code: int
    wind_speed_10m: float
    uv_index: float
    cloud_cover: float
    snowfall: float = 0.0
    snow_depth_cm: float = 0.0


@dataclass(frozen=True)
class DailyWeatherPoint:
    """Single daily forecast observation in destination local time."""

    local_date: date
    weather_code: int
    temperature_2m_max: float
    temperature_2m_min: float
    apparent_temperature_max: float
    apparent_temperature_min: float
    precipitation_sum: float
    precipitation_probability_max: int
    wind_speed_10m_max: float
    uv_index_max: float
    snowfall_sum: float = 0.0


@dataclass(frozen=True)
class HourlyMarinePoint:
    """Single hourly marine forecast observation in destination local time."""

    local_date: date
    local_hour: int
    sea_surface_temperature: float | None = None
    wave_height: float | None = None
    swell_wave_height: float | None = None


@dataclass(frozen=True)
class DailyMarinePoint:
    """Single daily marine forecast observation in destination local time."""

    local_date: date
    wave_height_max: float | None = None
    swell_wave_height_max: float | None = None


@dataclass(frozen=True)
class ForecastDataset:
    """Cached or freshly fetched 16-day forecast payload for one destination."""

    hourly: tuple[HourlyWeatherPoint, ...]
    daily: dict[date, DailyWeatherPoint]
    timezone: str
    provider: WeatherProviderName = "open_meteo"


@dataclass(frozen=True)
class MarineDataset:
    """Cached or freshly fetched marine forecast payload for one coastal destination."""

    hourly: tuple[HourlyMarinePoint, ...]
    daily: dict[date, DailyMarinePoint]


@dataclass(frozen=True)
class MonthlyClimateData:
    """Historical monthly climate record from ``destination_monthly_climate``."""

    month: int
    avg_temp_c: float
    avg_precipitation_mm: float
    rainy_days: float
    precipitation_indicators: dict[str, Any]


@dataclass(frozen=True)
class IndoorPoiCandidate:
    """Candidate indoor POI loaded for weather-fallback swap suggestions."""

    id: UUID
    name: str
    category: str
    interest_tags: tuple[str, ...]
    latitude: float
    longitude: float
    visit_duration_minutes: int
    admission_cost_eur: float | None
    indoor_outdoor: str
    popularity_score: float | None = None


@dataclass(frozen=True)
class WindowMetrics:
    """Aggregated hourly weather metrics over a local time window."""

    condition: WeatherCondition
    condition_label: str
    severity: int
    wmo_code: int
    temp_c: float
    apparent_temp_c: float
    precip_prob_max_pct: int
    precip_mm: float
    wind_max_kmh: float
    uv_index_max: float


def clamp01(value: float) -> float:
    """Clamp a score strictly into [0.0, 1.0]."""
    return max(0.0, min(1.0, value))


def band_score(val: float, low: float, high: float, falloff: float) -> float:
    """Return 1.0 inside [low, high] and decay linearly outside over ``falloff``."""
    if low <= val <= high:
        return 1.0
    if falloff <= 0:
        return 0.0
    if val < low:
        return clamp01(1.0 - (low - val) / falloff)
    return clamp01(1.0 - (val - high) / falloff)


def effective_rain_threshold(
    travel_group: TravelGroup | None,
    children_count: int,
    *,
    base_threshold: int = DEFAULT_BASE_RAIN_THRESHOLD,
    family_threshold: int = DEFAULT_FAMILY_RAIN_THRESHOLD,
) -> int:
    """Return stricter rain-alert threshold when traveling as a family or with children."""
    if children_count > 0 or travel_group == "family":
        return family_threshold
    return base_threshold


def aggregate_hourly_window(
    hourly_points: Sequence[HourlyWeatherPoint],
    start_hour: int,
    end_hour: int,
) -> WindowMetrics | None:
    """Aggregate local hourly points inside ``[start_hour, end_hour)``."""
    window = [pt for pt in hourly_points if start_hour <= pt.local_hour < end_hour]
    if not window:
        return None

    precip_prob_max = max(pt.precipitation_probability for pt in window)
    precip_mm = round(sum(max(0.0, pt.precipitation) for pt in window), 2)
    temp_c = round(sum(pt.temperature_2m for pt in window) / len(window), 1)
    apparent_temp_c = round(sum(pt.apparent_temperature for pt in window) / len(window), 1)
    wind_max_kmh = round(max(pt.wind_speed_10m for pt in window), 1)
    uv_index_max = round(max(pt.uv_index for pt in window), 1)

    worst_point = max(
        window,
        key=lambda pt: (
            map_wmo_code(pt.weather_code).severity,
            pt.precipitation,
            pt.precipitation_probability,
        ),
    )
    wmo = map_wmo_code(worst_point.weather_code)

    return WindowMetrics(
        condition=wmo.condition,
        condition_label=wmo.label,
        severity=wmo.severity,
        wmo_code=worst_point.weather_code,
        temp_c=temp_c,
        apparent_temp_c=apparent_temp_c,
        precip_prob_max_pct=int(max(0, min(100, precip_prob_max))),
        precip_mm=precip_mm,
        wind_max_kmh=wind_max_kmh,
        uv_index_max=uv_index_max,
    )


def _to_slot_summary(metrics: WindowMetrics | None) -> WeatherSlotSummary | None:
    if metrics is None:
        return None
    return WeatherSlotSummary(
        condition=metrics.condition,
        condition_label=metrics.condition_label,
        temp_c=metrics.temp_c,
        apparent_temp_c=metrics.apparent_temp_c,
        precip_prob_max_pct=metrics.precip_prob_max_pct,
        precip_mm=metrics.precip_mm,
        wind_max_kmh=metrics.wind_max_kmh,
        uv_index_max=metrics.uv_index_max,
    )


def build_day_slots(day_hourly_points: Sequence[HourlyWeatherPoint]) -> WeatherDaySlots | None:
    """Build morning/afternoon/evening summaries matching ``DEFAULT_TIME_WINDOWS``."""
    if not day_hourly_points:
        return None
    morning = _to_slot_summary(aggregate_hourly_window(day_hourly_points, *_SLOT_HOURS["morning"]))
    afternoon = _to_slot_summary(
        aggregate_hourly_window(day_hourly_points, *_SLOT_HOURS["afternoon"]),
    )
    evening = _to_slot_summary(aggregate_hourly_window(day_hourly_points, *_SLOT_HOURS["evening"]))
    if morning is None and afternoon is None and evening is None:
        return None
    return WeatherDaySlots(morning=morning, afternoon=afternoon, evening=evening)


def is_winter_ski_mode(month: int, snow_depth_cm: float | None = None) -> bool:
    """Determine whether a mountain_ski destination is evaluated in winter ski mode."""
    return month in _WINTER_SKI_MONTHS or (snow_depth_cm is not None and snow_depth_cm >= 15.0)


def _default_category_band(
    primary_category: DestinationPrimaryCategory,
    *,
    winter_ski: bool,
) -> tuple[float, float]:
    if primary_category == "beach_seaside":
        return (23.0, 33.0)
    if primary_category == "mountain_ski":
        return (-10.0, 2.0) if winter_ski else (12.0, 23.0)
    if primary_category == "nature_adventure":
        return (12.0, 24.0)
    return (14.0, 25.0)


def temperature_comfort_score(
    temp_c: float,
    *,
    climate_preference: ClimatePreference | None,
    primary_category: DestinationPrimaryCategory,
    children_count: int = 0,
    winter_ski: bool = False,
) -> float:
    """Compute temperature comfort sub-score in [0.0, 1.0] with family modifier."""
    if climate_preference and climate_preference != "no_preference":
        low, high = _CLIMATE_BANDS[climate_preference]
    else:
        low, high = _default_category_band(primary_category, winter_ski=winter_ski)

    falloff = 10.0
    if children_count > 0:
        falloff = 8.0
        if not (primary_category == "mountain_ski" and winter_ski):
            low += 2.0
            high -= 2.0
            if low > high:
                mid = (low + high) / 2.0
                low = mid
                high = mid

    return band_score(temp_c, low, high, falloff)


def dryness_score_forecast(precip_prob_max_pct: int, precip_mm: float) -> float:
    """Compute dryness sub-score for a forecast day combining probability and volume."""
    p_pen = max(0.0, (precip_prob_max_pct - 15) / 85.0)
    mm_pen = min(1.0, max(0.0, precip_mm) / 10.0)
    return clamp01(1.0 - (0.65 * p_pen + 0.35 * mm_pen))


def dryness_score_historical(rainy_days: float) -> float:
    """Compute dryness sub-score from historical monthly rainy days."""
    return clamp01(1.0 - max(0.0, rainy_days) / 20.0)


def wind_comfort_score(wind_max_kmh: float) -> float:
    """Return 1.0 up to 20 km/h and decay linearly to 0.0 at 55 km/h."""
    if wind_max_kmh <= 20.0:
        return 1.0
    return clamp01(1.0 - (wind_max_kmh - 20.0) / 35.0)


def sun_score(mean_daytime_cloud_cover_pct: float) -> float:
    """Return 1.0 under clear sky down to 0.4 under 100% overcast."""
    cloud = max(0.0, min(100.0, mean_daytime_cloud_cover_pct))
    return clamp01(1.0 - (cloud / 100.0) * 0.6)


def sea_temp_score(sea_surface_temp_c: float) -> float:
    """Score sea surface temperature for beach destinations (ideal 22..29°C)."""
    return band_score(sea_surface_temp_c, 22.0, 29.0, 8.0)


def wave_comfort_score(wave_height_max_m: float) -> float:
    """Return 1.0 up to 0.8m waves and decay linearly to 0.0 at 2.5m."""
    if wave_height_max_m <= 0.8:
        return 1.0
    return clamp01(1.0 - (wave_height_max_m - 0.8) / 1.7)


def ski_snow_score(snow_depth_cm: float, snowfall_cm: float) -> float:
    """Score winter snowpack and fresh snowfall for ski destinations."""
    depth_part = min(1.0, max(0.0, snow_depth_cm) / 50.0) * 0.75
    fresh_part = min(1.0, max(0.0, snowfall_cm) / 10.0) * 0.25
    return clamp01(depth_part + fresh_part)


def compute_day_score(
    *,
    primary_category: DestinationPrimaryCategory,
    month: int,
    apparent_temp_c: float,
    precip_prob_max_pct: int,
    precip_mm: float,
    wind_max_kmh: float,
    cloud_cover_pct: float,
    weather_code: int | None,
    climate_preference: ClimatePreference | None = None,
    children_count: int = 0,
    sea_surface_temp_c: float | None = None,
    wave_height_max_m: float | None = None,
    snow_depth_cm: float | None = None,
    snowfall_sum_cm: float | None = None,
) -> float:
    """Compute category-weighted daily suitability score in [0.0, 1.0]."""
    winter_ski = primary_category == "mountain_ski" and is_winter_ski_mode(month, snow_depth_cm)
    s_temp = temperature_comfort_score(
        apparent_temp_c,
        climate_preference=climate_preference,
        primary_category=primary_category,
        children_count=children_count,
        winter_ski=winter_ski,
    )
    s_dry = dryness_score_forecast(precip_prob_max_pct, precip_mm)
    s_wind = wind_comfort_score(wind_max_kmh)
    s_sun = sun_score(cloud_cover_pct)

    if primary_category == "beach_seaside":
        if sea_surface_temp_c is not None and wave_height_max_m is not None:
            s_sea = sea_temp_score(sea_surface_temp_c)
            s_waves = wave_comfort_score(wave_height_max_m)
            raw = 0.30 * s_temp + 0.25 * s_sea + 0.25 * s_dry + 0.10 * s_sun + 0.10 * s_waves
        else:
            raw = 0.40 * s_temp + 0.30 * s_dry + 0.15 * s_sun + 0.15 * s_wind
    elif primary_category == "mountain_ski":
        if winter_ski:
            s_snow = ski_snow_score(snow_depth_cm or 0.0, snowfall_sum_cm or 0.0)
            raw = 0.35 * s_snow + 0.30 * s_temp + 0.25 * s_wind + 0.10 * s_sun
            if is_liquid_rain_wmo(weather_code):
                raw -= 0.35
        else:
            raw = 0.35 * s_temp + 0.35 * s_dry + 0.20 * s_wind + 0.10 * s_sun
    elif primary_category == "nature_adventure":
        raw = 0.30 * s_temp + 0.40 * s_dry + 0.20 * s_wind + 0.10 * s_sun
    else:
        raw = 0.45 * s_temp + 0.35 * s_dry + 0.10 * s_wind + 0.10 * s_sun

    return round(clamp01(raw), 2)


def compute_historical_day_score(
    *,
    climate: MonthlyClimateData,
    primary_category: DestinationPrimaryCategory,
    climate_preference: ClimatePreference | None = None,
    children_count: int = 0,
) -> float:
    """Compute a suitability score in [0.0, 1.0] from historical monthly averages."""
    winter_ski = primary_category == "mountain_ski" and is_winter_ski_mode(climate.month, None)
    s_temp = temperature_comfort_score(
        climate.avg_temp_c,
        climate_preference=climate_preference,
        primary_category=primary_category,
        children_count=children_count,
        winter_ski=winter_ski,
    )
    s_dry = dryness_score_historical(climate.rainy_days)
    return round(clamp01(0.55 * s_temp + 0.45 * s_dry), 2)


def suits_climate_preference(
    climate_preference: ClimatePreference | None,
    weather_score: float,
) -> bool:
    """Return True when the user stated a climate preference and score >= 0.75."""
    return (
        climate_preference is not None
        and climate_preference != "no_preference"
        and weather_score >= 0.75
    )


def summarize_marine_for_day(
    target_date: date,
    marine_dataset: MarineDataset | None,
) -> MarineSummary | None:
    """Aggregate marine metrics for one local date if marine data is available."""
    if marine_dataset is None:
        return None
    day_hourly = [pt for pt in marine_dataset.hourly if pt.local_date == target_date]
    daily_pt = marine_dataset.daily.get(target_date)

    sst_values = [
        pt.sea_surface_temperature for pt in day_hourly if pt.sea_surface_temperature is not None
    ]
    sea_temp = round(sum(sst_values) / len(sst_values), 1) if sst_values else None

    wave_max = daily_pt.wave_height_max if daily_pt is not None else None
    if wave_max is None:
        wave_values = [pt.wave_height for pt in day_hourly if pt.wave_height is not None]
        wave_max = max(wave_values) if wave_values else None

    swell_max = daily_pt.swell_wave_height_max if daily_pt is not None else None
    if swell_max is None:
        swell_values = [
            pt.swell_wave_height for pt in day_hourly if pt.swell_wave_height is not None
        ]
        swell_max = max(swell_values) if swell_values else None

    if sea_temp is None and wave_max is None and swell_max is None:
        return None

    return MarineSummary(
        sea_surface_temp_c=sea_temp,
        wave_height_max_m=round(wave_max, 2) if wave_max is not None else None,
        swell_wave_height_max_m=round(swell_max, 2) if swell_max is not None else None,
    )


def summarize_snow_for_day(
    day_hourly: Sequence[HourlyWeatherPoint],
    daily_pt: DailyWeatherPoint,
    primary_category: DestinationPrimaryCategory,
) -> SnowSummary | None:
    """Extract snowfall/snow-depth summary for ski destinations or snowy days."""
    snowfall = round(max(0.0, daily_pt.snowfall_sum), 1)
    depths = [max(0.0, pt.snow_depth_cm) for pt in day_hourly]
    depth_cm = round(max(depths), 1) if depths else 0.0
    if primary_category != "mountain_ski" and snowfall <= 0.0 and depth_cm <= 0.0:
        return None
    return SnowSummary(snowfall_sum_cm=snowfall, snow_depth_cm=depth_cm)


def _format_time_span(start: time, end: time) -> str:
    return f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}"


def assess_itinerary_item(
    *,
    item: SavedItineraryItemResponse,
    day_hourly_points: Sequence[HourlyWeatherPoint],
    day_source: str,
    rain_threshold_pct: int,
    children_count: int,
) -> ItineraryItemWeatherAssessment:
    """Evaluate weather risk for one scheduled itinerary item over its local hours."""
    if day_source != "forecast" or not day_hourly_points:
        return ItineraryItemWeatherAssessment(
            itinerary_item_id=item.id,
            poi_id=item.poi_id,
            poi_name=item.name,
            scheduled_date=item.scheduled_date,
            time_slot=item.time_slot,
            indoor_outdoor=item.indoor_outdoor,
            source="historical" if day_source == "historical" else "unavailable",
            risk_level="low",
            is_flagged=False,
            reasons=[],
            indoor_alternatives=[],
        )

    start_hour = item.start_time.hour
    end_hour = item.end_time.hour + (1 if item.end_time.minute > 0 else 0)
    end_hour = min(24, max(start_hour + 1, end_hour))

    metrics = aggregate_hourly_window(day_hourly_points, start_hour, end_hour)
    if metrics is None:
        metrics = aggregate_hourly_window(day_hourly_points, *_SLOT_HOURS[item.time_slot])
    if metrics is None:
        metrics = aggregate_hourly_window(day_hourly_points, 0, 24)
    if metrics is None:
        return ItineraryItemWeatherAssessment(
            itinerary_item_id=item.id,
            poi_id=item.poi_id,
            poi_name=item.name,
            scheduled_date=item.scheduled_date,
            time_slot=item.time_slot,
            indoor_outdoor=item.indoor_outdoor,
            source="unavailable",
            risk_level="low",
            is_flagged=False,
            reasons=[],
            indoor_alternatives=[],
        )

    has_kids = children_count > 0 or rain_threshold_pct < DEFAULT_BASE_RAIN_THRESHOLD
    heat_limit = 32.0 if has_kids else 36.0
    uv_limit = 6.0 if has_kids else 8.0
    span = _format_time_span(item.start_time, item.end_time)
    threshold_suffix = (
        f" (threshold {rain_threshold_pct}% for trips with children)" if has_kids else ""
    )

    risk_level: WeatherRiskLevel = "low"
    is_flagged = False
    reasons: list[str] = []
    io = item.indoor_outdoor

    if io == "indoor":
        if is_thunderstorm_wmo(metrics.wmo_code) or metrics.wind_max_kmh >= 65.0:
            risk_level = "moderate"
            reasons.append(
                f"Severe weather forecast during {span}; allow extra travel caution.",
            )
    elif io == "mixed":
        high_prob = min(90, rain_threshold_pct + 15)
        if (
            metrics.precip_prob_max_pct >= high_prob
            or metrics.precip_mm >= 4.0
            or is_thunderstorm_wmo(metrics.wmo_code)
        ):
            risk_level = "high"
            is_flagged = True
            reasons.append(
                f"{metrics.precip_prob_max_pct}% chance of rain during your {span} visit"
                f"{threshold_suffix}.",
            )
        elif metrics.precip_prob_max_pct >= rain_threshold_pct:
            risk_level = "moderate"
            reasons.append(
                f"{metrics.precip_prob_max_pct}% rain risk during {span}; prefer indoor areas.",
            )
    else:
        strict_outdoor = io == "outdoor" or item.category in {"park", "nature", "adventure"}
        if strict_outdoor:
            rain_high = (
                metrics.precip_prob_max_pct >= rain_threshold_pct
                or metrics.precip_mm >= 2.0
                or is_severe_rain_or_storm_wmo(metrics.wmo_code)
            )
            wind_high = metrics.wind_max_kmh >= 45.0
            temp_high = metrics.apparent_temp_c >= heat_limit or metrics.apparent_temp_c <= -12.0
            if rain_high or wind_high or temp_high:
                risk_level = "high"
                is_flagged = True
                if rain_high:
                    reasons.append(
                        f"{metrics.precip_prob_max_pct}% chance of rain during your {span} "
                        f"outdoor visit{threshold_suffix}.",
                    )
                if wind_high:
                    reasons.append(
                        f"Strong gusts up to {round(metrics.wind_max_kmh)} km/h during {span}.",
                    )
                if metrics.apparent_temp_c >= heat_limit:
                    reasons.append(
                        f"High apparent temperature ({metrics.apparent_temp_c}°C) during {span}.",
                    )
                elif metrics.apparent_temp_c <= -12.0:
                    reasons.append(
                        f"Extreme cold ({metrics.apparent_temp_c}°C feels like) during {span}.",
                    )
            else:
                soft_rain = metrics.precip_prob_max_pct >= max(0, rain_threshold_pct - 15)
                high_uv = metrics.uv_index_max >= uv_limit
                if soft_rain or high_uv:
                    risk_level = "moderate"
                    if soft_rain:
                        reasons.append(
                            f"Moderate rain risk ({metrics.precip_prob_max_pct}%) during {span}.",
                        )
                    if high_uv:
                        reasons.append(
                            f"High UV index ({metrics.uv_index_max}) during {span}; "
                            "bring sun protection.",
                        )
        else:
            severe_prob = min(90, rain_threshold_pct + 20)
            if (
                metrics.precip_prob_max_pct >= severe_prob
                or metrics.precip_mm >= 4.0
                or is_severe_rain_or_storm_wmo(metrics.wmo_code)
                or metrics.wind_max_kmh >= 55.0
            ):
                risk_level = "high"
                is_flagged = True
                reasons.append(
                    f"Inclement weather ({metrics.precip_prob_max_pct}% precip probability) "
                    f"expected during {span}.",
                )

    return ItineraryItemWeatherAssessment(
        itinerary_item_id=item.id,
        poi_id=item.poi_id,
        poi_name=item.name,
        scheduled_date=item.scheduled_date,
        time_slot=item.time_slot,
        indoor_outdoor=item.indoor_outdoor,
        source="forecast",
        risk_level=risk_level,
        is_flagged=is_flagged,
        precip_prob_max_pct=metrics.precip_prob_max_pct,
        precip_mm=metrics.precip_mm,
        apparent_temp_c=metrics.apparent_temp_c,
        wind_max_kmh=metrics.wind_max_kmh,
        reasons=reasons,
        indoor_alternatives=[],
    )


def _interest_alignment(
    candidate: IndoorPoiCandidate,
    interest_scores: InterestScores | None,
) -> float:
    if interest_scores is None:
        return 0.5
    score_map = interest_scores.model_dump()
    field = _CATEGORY_INTEREST_FIELD.get(candidate.category, "culture")
    base = float(score_map.get(field, 0.5))
    tag_scores = [float(score_map[t]) for t in candidate.interest_tags if t in score_map]
    if tag_scores:
        return max(base, sum(tag_scores) / len(tag_scores))
    return base


def rank_indoor_alternatives(
    *,
    flagged_item: SavedItineraryItemResponse,
    candidates: Sequence[IndoorPoiCandidate],
    interest_scores: InterestScores | None = None,
    remaining_budget_eur: float | None = None,
    limit: int = 3,
) -> list[IndoorAlternativeSuggestion]:
    """Rank top nearby indoor POI alternatives for a weather-flagged outdoor stop."""
    scored: list[tuple[tuple[Any, ...], IndoorAlternativeSuggestion]] = []

    for cand in candidates:
        if cand.id == flagged_item.poi_id:
            continue
        if (
            remaining_budget_eur is not None
            and cand.admission_cost_eur is not None
            and cand.admission_cost_eur > remaining_budget_eur
        ):
            continue

        dist_km = haversine_km(
            flagged_item.latitude,
            flagged_item.longitude,
            cand.latitude,
            cand.longitude,
        )
        dist_score = max(0.0, 1.0 - dist_km / 5.0)
        dur_diff = cand.visit_duration_minutes - flagged_item.duration_minutes
        dur_score = 1.0 if dur_diff <= 30 else max(0.2, 1.0 - (dur_diff - 30) / 120.0)
        interest_score = _interest_alignment(cand, interest_scores)
        popularity = cand.popularity_score if cand.popularity_score is not None else 0.5
        budget_bonus = (
            1.0 if (cand.admission_cost_eur is None or cand.admission_cost_eur == 0) else 0.85
        )

        total_score = (
            0.40 * dist_score
            + 0.25 * interest_score
            + 0.15 * dur_score
            + 0.10 * clamp01(popularity)
            + 0.10 * budget_bonus
        )

        interest_label = _CATEGORY_INTEREST_FIELD.get(cand.category, "culture")
        rounded_dist = round(dist_km, 1)
        reason = (
            f"Indoor {cand.category} {rounded_dist} km away matching your {interest_label} interest"
        )

        suggestion = IndoorAlternativeSuggestion(
            poi_id=cand.id,
            name=cand.name,
            category=cand.category,
            distance_km=rounded_dist,
            visit_duration_minutes=cand.visit_duration_minutes,
            admission_cost_eur=cand.admission_cost_eur,
            indoor_outdoor=cand.indoor_outdoor,
            reason=reason,
        )
        sort_key = (-round(total_score, 6), dist_km, cand.name.lower(), str(cand.id))
        scored.append((sort_key, suggestion))

    scored.sort(key=lambda pair: pair[0])
    return [item for _, item in scored[:limit]]


def build_trip_advisories(
    *,
    days: Sequence[TripDayWeather],
    item_assessments: Sequence[ItineraryItemWeatherAssessment],
    primary_category: DestinationPrimaryCategory,
    children_count: int,
    travel_group: TravelGroup | None,
    coverage: str,
) -> list[WeatherAdvisory]:
    """Build up to 4 concise, deduplicated advisories for the trip weather header."""
    advisories: list[WeatherAdvisory] = []
    has_kids = children_count > 0 or travel_group == "family"
    forecast_days = [d for d in days if d.source == "forecast"]

    flagged_items = [a for a in item_assessments if a.is_flagged]
    if flagged_items:
        count = len(flagged_items)
        first = flagged_items[0]
        if has_kids:
            advisories.append(
                WeatherAdvisory(
                    code="family_rain_alert",
                    severity="warning",
                    title=f"Weather impact on {count} outdoor {'stop' if count == 1 else 'stops'}",
                    message=(
                        f"{first.poi_name} on {first.scheduled_date.strftime('%b %d')} "
                        f"({first.time_slot}) is affected; indoor alternatives suggested."
                    ),
                ),
            )
        else:
            stop_word = "stop" if count == 1 else "stops"
            advisories.append(
                WeatherAdvisory(
                    code="rain_outdoor_impact",
                    severity="warning",
                    title=f"Inclement weather during {count} outdoor {stop_word}",
                    message=(
                        f"Rain or severe weather affects {count} scheduled outdoor "
                        f"{stop_word} — indoor alternatives suggested."
                    ),
                ),
            )

    if forecast_days:
        uv_limit = 6.0 if has_kids else 7.0
        uv_vals = [d.uv_index_max for d in forecast_days if d.uv_index_max is not None]
        if uv_vals and max(uv_vals) >= uv_limit:
            advisories.append(
                WeatherAdvisory(
                    code="uv_high",
                    severity="info",
                    title=f"High UV index (max {round(max(uv_vals), 1)})",
                    message="Pack sunscreen, sunglasses, and sun hats for daytime walks.",
                ),
            )

        app_max_vals = [
            d.apparent_temp_max_c for d in forecast_days if d.apparent_temp_max_c is not None
        ]
        temp_min_vals = [d.temp_min_c for d in forecast_days if d.temp_min_c is not None]
        heat_thresh = 31.0 if has_kids else 35.0
        cold_thresh = 2.0 if has_kids else -2.0
        if app_max_vals and max(app_max_vals) >= heat_thresh:
            advisories.append(
                WeatherAdvisory(
                    code="heat_advisory",
                    severity="warning",
                    title="High heat expected",
                    message=(
                        f"Feels-like temperatures reach {round(max(app_max_vals))}°C; "
                        "plan hydration breaks and shaded midday stops."
                    ),
                ),
            )
        elif (
            primary_category != "mountain_ski"
            and temp_min_vals
            and min(temp_min_vals) <= cold_thresh
        ):
            advisories.append(
                WeatherAdvisory(
                    code="cold_advisory",
                    severity="info",
                    title="Cold conditions expected",
                    message=(
                        f"Temperatures dip to {round(min(temp_min_vals))}°C; "
                        "pack warm layers for outdoor sightseeing."
                    ),
                ),
            )

        if primary_category == "beach_seaside":
            marines = [d.marine for d in forecast_days if d.marine is not None]
            if marines:
                sea_temps = [
                    m.sea_surface_temp_c for m in marines if m.sea_surface_temp_c is not None
                ]
                wave_maxes = [
                    m.wave_height_max_m for m in marines if m.wave_height_max_m is not None
                ]
                max_wave = max(wave_maxes) if wave_maxes else None
                avg_sea = round(sum(sea_temps) / len(sea_temps)) if sea_temps else None
                if max_wave is not None and max_wave >= 1.8:
                    advisories.append(
                        WeatherAdvisory(
                            code="beach_sea_conditions",
                            severity="warning",
                            title="Rough sea conditions",
                            message=f"Waves may reach {round(max_wave, 1)} m during your stay.",
                        ),
                    )
                elif avg_sea is not None:
                    advisories.append(
                        WeatherAdvisory(
                            code="beach_sea_conditions",
                            severity="info",
                            title="Sea conditions",
                            message=f"Sea temperature around {avg_sea}°C with calm waves.",
                        ),
                    )

        if primary_category == "mountain_ski":
            snows = [d.snow for d in forecast_days if d.snow is not None]
            if snows:
                total_fresh = round(sum(s.snowfall_sum_cm or 0.0 for s in snows), 1)
                depths = [s.snow_depth_cm for s in snows if s.snow_depth_cm is not None]
                avg_depth = round(sum(depths) / len(depths)) if depths else 0
                if total_fresh > 0 or avg_depth > 0:
                    advisories.append(
                        WeatherAdvisory(
                            code="ski_snow_conditions",
                            severity="info",
                            title="Snow conditions",
                            message=(
                                f"Fresh snowfall ~{total_fresh} cm, "
                                f"base snow depth ~{avg_depth} cm."
                            ),
                        ),
                    )

    if coverage in {"historical", "partial_forecast"}:
        advisories.append(
            WeatherAdvisory(
                code="historical_notice",
                severity="info",
                title="Historical climate averages included",
                message=(
                    "Dates more than 16 days away reflect historical monthly averages. "
                    "Check back closer to departure for hourly forecasts."
                ),
            ),
        )

    return advisories[:4]


def build_preview_summary_and_highlights(
    *,
    coverage: str,
    start_date: date,
    end_date: date,
    avg_temp_c: float | None,
    temp_min_c: float | None,
    temp_max_c: float | None,
    rainy_days_count: int | None,
    typical_rainy_days_per_month: float | None,
    precip_prob_max_pct: int | None,
    primary_category: DestinationPrimaryCategory,
    marine: MarineSummary | None,
    snow: SnowSummary | None,
    children_count: int,
    horizon_days: int = 16,
) -> tuple[str, list[str]]:
    """Generate concise summary text and highlights for planner weather previews."""
    total_days = (end_date - start_date).days + 1
    highlights: list[str] = []

    if (
        coverage in {"forecast", "partial_forecast"}
        and temp_min_c is not None
        and temp_max_c is not None
    ):
        t_low = round(temp_min_c)
        t_high = round(temp_max_c)
        rain_n = rainy_days_count or 0
        if coverage == "forecast":
            if rain_n > 0:
                summary = (
                    f"Forecast: {t_low}–{t_high}°C, rain likely on {rain_n} of {total_days} days"
                )
            else:
                summary = f"Forecast: {t_low}–{t_high}°C, mostly dry across all {total_days} days"
        else:
            summary = (
                f"Forecast & usual weather: {t_low}–{t_high}°C for near dates; "
                "later days use monthly averages"
            )

        if rain_n > 0 or (precip_prob_max_pct is not None and precip_prob_max_pct >= 50):
            highlights.append("Pack waterproof layers for passing showers")
        if primary_category == "beach_seaside" and marine and marine.sea_surface_temp_c is not None:
            highlights.append(f"Sea temperature around {round(marine.sea_surface_temp_c)}°C")
        if primary_category == "mountain_ski" and snow and (snow.snow_depth_cm or 0) > 0:
            highlights.append(f"Base snow depth ~{round(snow.snow_depth_cm or 0)} cm")
        if children_count > 0 and temp_max_c >= 30.0:
            highlights.append("Warm afternoons expected — plan shaded breaks for kids")
        return summary, highlights[:3]

    if avg_temp_c is not None:
        month_name = start_date.strftime("%B")
        avg_rounded = round(avg_temp_c)
        rain_month = (
            f"about {round(typical_rainy_days_per_month)} rainy days a month"
            if typical_rainy_days_per_month is not None
            else "seasonal rainfall"
        )
        prefix = "Historical fallback" if coverage == "unavailable" else "Usual weather"
        summary = (
            f"{prefix}: around {avg_rounded}°C, {rain_month} in {month_name} "
            f"(live forecast opens {horizon_days} days before departure)"
        )
        if typical_rainy_days_per_month is not None and typical_rainy_days_per_month >= 10:
            highlights.append(f"Typically rainy in {month_name} — pack an umbrella")
        return summary, highlights

    return "Live forecast is temporarily unavailable; try refreshing shortly.", []


def dominant_condition_for_days(
    days: Sequence[TripDayWeather],
) -> tuple[WeatherCondition, str]:
    """Pick the representative condition across trip days."""
    forecast_days = [d for d in days if d.source == "forecast"]
    if forecast_days:
        worst = max(
            forecast_days,
            key=lambda d: (
                map_wmo_code(d.wmo_code).severity,
                d.precip_mm or 0.0,
                d.precip_prob_max_pct or 0,
            ),
        )
        return worst.condition, worst.condition_label
    if any(d.source == "historical" for d in days):
        return "historical_average", "Typical seasonal weather"
    return "unavailable", "Weather unavailable"


def compute_datetime_local_date_hour(dt: datetime) -> tuple[date, int]:
    """Extract (local_date, local_hour) from an aware or naive local datetime."""
    return dt.date(), dt.hour


def is_valid_finite_number(val: Any) -> bool:
    """Return True if ``val`` is an int/float (non-bool) and finite."""
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))
