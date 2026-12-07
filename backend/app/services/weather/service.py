"""Weather orchestration service: horizon split, batched fan-out, caching, and swaps."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings
from app.schemas.common import ErrorDetail

if TYPE_CHECKING:
    from app.repositories.weather_repository import (
        DestinationClimateBundle,
        WeatherRepository,
    )
from app.schemas.profile import ClimatePreference, InterestScores
from app.schemas.trip_save import SavedTripDetailResponse
from app.schemas.weather import (
    MarineSummary,
    SnowSummary,
    TripDayWeather,
    TripWeatherResponse,
    WeatherCoverage,
    WeatherProviderName,
    WeatherTripPreviewItem,
    WeatherTripPreviewRequest,
    WeatherTripPreviewResponse,
)
from app.services.weather.cache import (
    CacheEntry,
    InMemoryWeatherCache,
    WeatherCache,
    can_refresh,
    is_fresh,
    is_usable_stale,
)
from app.services.weather.providers import (
    LocationQuery,
    MetNorwayClient,
    OpenMeteoClient,
    WeatherProviderError,
)
from app.services.weather.scoring import (
    ForecastDataset,
    MarineDataset,
    assess_itinerary_item,
    build_day_slots,
    build_preview_summary_and_highlights,
    build_trip_advisories,
    compute_day_score,
    compute_historical_day_score,
    dominant_condition_for_days,
    effective_rain_threshold,
    rank_indoor_alternatives,
    suits_climate_preference,
    summarize_marine_for_day,
    summarize_snow_for_day,
)
from app.services.weather.wmo import map_wmo_code

logger = logging.getLogger(__name__)

_CACHE_KIND_FORECAST = "open_meteo_forecast"
_CACHE_KIND_MARINE = "open_meteo_marine"

_PROVIDER_ATTRIBUTION: dict[WeatherProviderName, str] = {
    "open_meteo": "Weather data by Open-Meteo.com (CC BY 4.0)",
    "met_norway": "Weather data by MET Norway (CC BY 4.0)",
    "historical": "Historical monthly climate averages (Voyage catalog)",
    "unavailable": (
        "Live weather temporarily unavailable; historical climate fallback where available"
    ),
}


class WeatherValidationError(Exception):
    """Raised when weather request parameters fail business validation."""

    def __init__(self, message: str, *, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


@dataclass(frozen=True)
class _ResolvedWeatherData:
    forecast: ForecastDataset | None
    marine: MarineDataset | None
    fetched_at: datetime | None
    is_stale: bool
    provider: WeatherProviderName
    provider_error: bool


def _safe_zoneinfo(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _local_horizon_bounds(timezone_name: str, now_utc: datetime) -> tuple[date, date]:
    tz = _safe_zoneinfo(timezone_name)
    today_local = now_utc.astimezone(tz).date()
    horizon_end = today_local + timedelta(days=settings.weather_forecast_horizon_days - 1)
    return today_local, horizon_end


def _to_location_query(dest: DestinationClimateBundle) -> LocationQuery:
    return LocationQuery(
        destination_id=dest.id,
        latitude=dest.latitude,
        longitude=dest.longitude,
        timezone=dest.timezone,
        primary_category=dest.primary_category,
    )


def _date_range(start: date, end: date) -> list[date]:
    days = (end - start).days + 1
    return [start + timedelta(days=offset) for offset in range(days)]


class WeatherService:
    """Coordinates destination weather lookups, caching, fallbacks, and trip scoring."""

    def __init__(
        self,
        *,
        open_meteo_client: OpenMeteoClient,
        cache: WeatherCache,
        met_norway_client: MetNorwayClient | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._open_meteo = open_meteo_client
        self._cache = cache
        self._met_norway = met_norway_client
        self._now_fn = now_fn or (lambda: datetime.now(UTC))

    async def _resolve_destinations_weather(
        self,
        destinations: list[DestinationClimateBundle],
        *,
        start_date: date,
        force_refresh: bool = False,
        allow_met_norway_fallback: bool = False,
    ) -> dict[UUID, _ResolvedWeatherData]:
        now = self._now_fn()
        fresh_ttl = settings.weather_cache_ttl_seconds
        stale_ttl = settings.weather_stale_cache_ttl_seconds
        min_refresh_age = settings.weather_refresh_min_age_seconds

        forecast_misses: list[DestinationClimateBundle] = []
        marine_misses: list[DestinationClimateBundle] = []
        cached_forecasts: dict[UUID, CacheEntry] = {}
        cached_marines: dict[UUID, CacheEntry] = {}
        needs_live_ids: set[UUID] = set()

        for dest in destinations:
            _, horizon_end = _local_horizon_bounds(dest.timezone, now)
            if start_date > horizon_end:
                continue
            needs_live_ids.add(dest.id)

            f_entry = self._cache.get((_CACHE_KIND_FORECAST, dest.id))
            if f_entry is not None:
                cached_forecasts[dest.id] = f_entry
            if (
                f_entry is None
                or not is_fresh(f_entry, now, fresh_ttl)
                or (force_refresh and can_refresh(f_entry, now, min_refresh_age))
            ):
                forecast_misses.append(dest)

            if dest.primary_category == "beach_seaside":
                m_entry = self._cache.get((_CACHE_KIND_MARINE, dest.id))
                if m_entry is not None:
                    cached_marines[dest.id] = m_entry
                if (
                    m_entry is None
                    or not is_fresh(m_entry, now, fresh_ttl)
                    or (force_refresh and can_refresh(m_entry, now, min_refresh_age))
                ):
                    marine_misses.append(dest)

        fetched_forecasts: dict[UUID, ForecastDataset] = {}
        fetched_marines: dict[UUID, MarineDataset] = {}
        forecast_failed = False

        if forecast_misses or marine_misses:
            forecast_coro = (
                self._open_meteo.fetch_forecasts([_to_location_query(d) for d in forecast_misses])
                if forecast_misses
                else None
            )
            marine_coro = (
                self._open_meteo.fetch_marine([_to_location_query(d) for d in marine_misses])
                if marine_misses
                else None
            )

            if forecast_coro is not None and marine_coro is not None:
                f_res, m_res = await asyncio.gather(
                    forecast_coro,
                    marine_coro,
                    return_exceptions=True,
                )
            elif forecast_coro is not None:
                try:
                    f_res = await forecast_coro
                except Exception as exc:  # noqa: BLE001
                    f_res = exc
                m_res = {}
            else:
                f_res = {}
                try:
                    m_res = await marine_coro  # type: ignore[misc]
                except Exception as exc:  # noqa: BLE001
                    m_res = exc

            if isinstance(f_res, BaseException):
                logger.warning("Open-Meteo forecast batch failed: %s", f_res)
                forecast_failed = True
            else:
                fetched_forecasts = f_res
                for dest_id, dataset in fetched_forecasts.items():
                    entry = CacheEntry(payload=dataset, fetched_at=now, provider="open_meteo")
                    self._cache.set((_CACHE_KIND_FORECAST, dest_id), entry)
                    cached_forecasts[dest_id] = entry

            if isinstance(m_res, BaseException):
                logger.warning("Open-Meteo marine batch failed: %s", m_res)
            else:
                fetched_marines = m_res
                for dest_id, dataset in fetched_marines.items():
                    entry = CacheEntry(payload=dataset, fetched_at=now, provider="open_meteo")
                    self._cache.set((_CACHE_KIND_MARINE, dest_id), entry)
                    cached_marines[dest_id] = entry

        resolved: dict[UUID, _ResolvedWeatherData] = {}
        for dest in destinations:
            if dest.id not in needs_live_ids:
                resolved[dest.id] = _ResolvedWeatherData(
                    forecast=None,
                    marine=None,
                    fetched_at=None,
                    is_stale=False,
                    provider="historical",
                    provider_error=False,
                )
                continue

            marine_data: MarineDataset | None = None
            m_entry = cached_marines.get(dest.id)
            if m_entry is not None and (
                is_fresh(m_entry, now, fresh_ttl) or is_usable_stale(m_entry, now, stale_ttl)
            ):
                marine_data = m_entry.payload

            if dest.id in fetched_forecasts:
                resolved[dest.id] = _ResolvedWeatherData(
                    forecast=fetched_forecasts[dest.id],
                    marine=marine_data,
                    fetched_at=now,
                    is_stale=False,
                    provider="open_meteo",
                    provider_error=False,
                )
                continue

            f_entry = cached_forecasts.get(dest.id)
            if f_entry is not None and is_fresh(f_entry, now, fresh_ttl):
                resolved[dest.id] = _ResolvedWeatherData(
                    forecast=f_entry.payload,
                    marine=marine_data,
                    fetched_at=f_entry.fetched_at,
                    is_stale=False,
                    provider="open_meteo",
                    provider_error=False,
                )
                continue

            if f_entry is not None and is_usable_stale(f_entry, now, stale_ttl):
                resolved[dest.id] = _ResolvedWeatherData(
                    forecast=f_entry.payload,
                    marine=marine_data,
                    fetched_at=f_entry.fetched_at,
                    is_stale=True,
                    provider="open_meteo",
                    provider_error=forecast_failed,
                )
                continue

            if (
                forecast_failed
                and allow_met_norway_fallback
                and self._met_norway is not None
                and settings.met_norway_user_agent.strip()
            ):
                try:
                    met_dataset = await self._met_norway.fetch_forecast(_to_location_query(dest))
                    resolved[dest.id] = _ResolvedWeatherData(
                        forecast=met_dataset,
                        marine=marine_data,
                        fetched_at=now,
                        is_stale=False,
                        provider="met_norway",
                        provider_error=False,
                    )
                    continue
                except WeatherProviderError as exc:
                    logger.warning("MET Norway fallback failed for %s: %s", dest.slug, exc)

            resolved[dest.id] = _ResolvedWeatherData(
                forecast=None,
                marine=marine_data,
                fetched_at=None,
                is_stale=False,
                provider="unavailable",
                provider_error=True,
            )

        return resolved

    def _build_days_for_destination(
        self,
        *,
        dest: DestinationClimateBundle,
        weather_data: _ResolvedWeatherData,
        start_date: date,
        end_date: date,
        climate_preference: ClimatePreference | None,
        children_count: int,
    ) -> tuple[list[TripDayWeather], WeatherCoverage, date | None]:
        now = self._now_fn()
        _, horizon_end = _local_horizon_bounds(dest.timezone, now)
        trip_dates = _date_range(start_date, end_date)
        days: list[TripDayWeather] = []
        forecast_count = 0
        historical_count = 0
        unavailable_count = 0

        forecast = weather_data.forecast
        marine = weather_data.marine

        for day_num, d in enumerate(trip_dates, start=1):
            if forecast is not None and d <= horizon_end and d in forecast.daily:
                forecast_count += 1
                daily_pt = forecast.daily[d]
                day_hourly = [pt for pt in forecast.hourly if pt.local_date == d]
                daytime = [pt for pt in day_hourly if 8 <= pt.local_hour <= 20] or day_hourly
                apparent_avg = (
                    sum(pt.apparent_temperature for pt in daytime) / len(daytime)
                    if daytime
                    else (daily_pt.apparent_temperature_max + daily_pt.apparent_temperature_min)
                    / 2.0
                )
                cloud_avg = (
                    sum(pt.cloud_cover for pt in daytime) / len(daytime) if daytime else 50.0
                )
                day_marine = (
                    summarize_marine_for_day(d, marine)
                    if dest.primary_category == "beach_seaside"
                    else None
                )
                day_snow = summarize_snow_for_day(day_hourly, daily_pt, dest.primary_category)
                wmo = map_wmo_code(daily_pt.weather_code)
                day_score = compute_day_score(
                    primary_category=dest.primary_category,
                    month=d.month,
                    apparent_temp_c=apparent_avg,
                    precip_prob_max_pct=daily_pt.precipitation_probability_max,
                    precip_mm=daily_pt.precipitation_sum,
                    wind_max_kmh=daily_pt.wind_speed_10m_max,
                    cloud_cover_pct=cloud_avg,
                    weather_code=daily_pt.weather_code,
                    climate_preference=climate_preference,
                    children_count=children_count,
                    sea_surface_temp_c=day_marine.sea_surface_temp_c if day_marine else None,
                    wave_height_max_m=day_marine.wave_height_max_m if day_marine else None,
                    snow_depth_cm=day_snow.snow_depth_cm if day_snow else None,
                    snowfall_sum_cm=day_snow.snowfall_sum_cm if day_snow else None,
                )
                days.append(
                    TripDayWeather(
                        date=d,
                        day_number=day_num,
                        source="forecast",
                        condition=wmo.condition,
                        condition_label=wmo.label,
                        wmo_code=daily_pt.weather_code,
                        temp_min_c=round(daily_pt.temperature_2m_min, 1),
                        temp_max_c=round(daily_pt.temperature_2m_max, 1),
                        avg_temp_c=round(
                            (daily_pt.temperature_2m_min + daily_pt.temperature_2m_max) / 2.0,
                            1,
                        ),
                        apparent_temp_max_c=round(daily_pt.apparent_temperature_max, 1),
                        precip_prob_max_pct=daily_pt.precipitation_probability_max,
                        precip_mm=round(daily_pt.precipitation_sum, 1),
                        wind_max_kmh=round(daily_pt.wind_speed_10m_max, 1),
                        uv_index_max=round(daily_pt.uv_index_max, 1),
                        marine=day_marine,
                        snow=day_snow,
                        day_score=day_score,
                        slots=build_day_slots(day_hourly),
                    ),
                )
                continue

            climate = dest.monthly_climate.get(d.month)
            if climate is not None:
                is_fallback = weather_data.provider_error and d <= horizon_end
                if is_fallback:
                    unavailable_count += 1
                    day_source = "unavailable"
                else:
                    historical_count += 1
                    day_source = "historical"
                day_score = compute_historical_day_score(
                    climate=climate,
                    primary_category=dest.primary_category,
                    climate_preference=climate_preference,
                    children_count=children_count,
                )
                days.append(
                    TripDayWeather(
                        date=d,
                        day_number=day_num,
                        source=day_source,
                        condition="historical_average",
                        condition_label=f"Typical {d.strftime('%B')} weather",
                        wmo_code=None,
                        avg_temp_c=round(climate.avg_temp_c, 1),
                        typical_monthly_precip_mm=round(climate.avg_precipitation_mm, 1),
                        typical_rainy_days_per_month=round(climate.rainy_days, 1),
                        day_score=day_score,
                        slots=None,
                    ),
                )
            else:
                unavailable_count += 1
                days.append(
                    TripDayWeather(
                        date=d,
                        day_number=day_num,
                        source="unavailable",
                        condition="unavailable",
                        condition_label="Weather unavailable",
                        day_score=0.5,
                        slots=None,
                    ),
                )

        if weather_data.provider_error and forecast_count == 0:
            coverage: WeatherCoverage = "unavailable"
        elif forecast_count == len(trip_dates):
            coverage = "forecast"
        elif forecast_count > 0:
            coverage = "partial_forecast"
        elif unavailable_count == len(trip_dates):
            coverage = "unavailable"
        else:
            coverage = "historical"

        forecast_available_from: date | None = None
        if coverage == "historical" and start_date > horizon_end:
            forecast_available_from = start_date - timedelta(
                days=settings.weather_forecast_horizon_days - 1,
            )

        return days, coverage, forecast_available_from

    async def preview_trip_weather(
        self,
        repo: WeatherRepository,
        request: WeatherTripPreviewRequest,
    ) -> WeatherTripPreviewResponse:
        """Return batched trip-aware weather previews for candidate or chosen destinations."""
        now_utc = self._now_fn()
        earliest_allowed = now_utc.date() - timedelta(days=1)
        if request.start_date < earliest_allowed:
            raise WeatherValidationError(
                "Weather preview start_date cannot be in the past.",
                details=[
                    ErrorDetail(
                        field="start_date",
                        message=f"start_date must be on or after {earliest_allowed.isoformat()}.",
                        type="date_in_past",
                    ),
                ],
            )

        destinations = repo.list_destinations_with_climate(
            destination_ids=request.destination_ids,
            category=request.category if not request.destination_ids else None,
        )
        resolved = await self._resolve_destinations_weather(
            destinations,
            start_date=request.start_date,
            force_refresh=False,
            allow_met_norway_fallback=False,
        )

        rain_threshold = effective_rain_threshold(
            request.travel_group,
            request.children_count,
            base_threshold=settings.weather_rain_threshold,
            family_threshold=settings.weather_rain_threshold_family,
        )

        items: list[WeatherTripPreviewItem] = []
        for dest in destinations:
            weather_data = resolved[dest.id]
            days, coverage, _ = self._build_days_for_destination(
                dest=dest,
                weather_data=weather_data,
                start_date=request.start_date,
                end_date=request.end_date,
                climate_preference=request.climate_preference,
                children_count=request.children_count,
            )

            forecast_days = [d for d in days if d.source == "forecast"]
            historical_days = [d for d in days if d.typical_rainy_days_per_month is not None]

            temp_min = (
                min(d.temp_min_c for d in forecast_days if d.temp_min_c is not None)
                if any(d.temp_min_c is not None for d in forecast_days)
                else None
            )
            temp_max = (
                max(d.temp_max_c for d in forecast_days if d.temp_max_c is not None)
                if any(d.temp_max_c is not None for d in forecast_days)
                else None
            )
            avg_temps = [d.avg_temp_c for d in days if d.avg_temp_c is not None]
            avg_temp = round(sum(avg_temps) / len(avg_temps), 1) if avg_temps else None

            precip_probs = [
                d.precip_prob_max_pct for d in forecast_days if d.precip_prob_max_pct is not None
            ]
            precip_prob_max = max(precip_probs) if precip_probs else None
            rainy_days_count = (
                sum(
                    1
                    for d in forecast_days
                    if (d.precip_prob_max_pct or 0) >= rain_threshold or (d.precip_mm or 0.0) >= 2.0
                )
                if forecast_days
                else None
            )
            typical_rainy = (
                round(
                    sum(d.typical_rainy_days_per_month or 0.0 for d in historical_days)
                    / len(historical_days),
                    1,
                )
                if historical_days and coverage != "forecast"
                else None
            )

            weather_score = round(sum(d.day_score for d in days) / len(days), 2) if days else 0.5
            suits = suits_climate_preference(request.climate_preference, weather_score)
            dominant_cond, dominant_label = dominant_condition_for_days(days)

            marine_summary = _aggregate_marine_summary(forecast_days)
            snow_summary = _aggregate_snow_summary(forecast_days)
            summary_text, highlights = build_preview_summary_and_highlights(
                coverage=coverage,
                start_date=request.start_date,
                end_date=request.end_date,
                avg_temp_c=avg_temp,
                temp_min_c=temp_min,
                temp_max_c=temp_max,
                rainy_days_count=rainy_days_count,
                typical_rainy_days_per_month=typical_rainy,
                precip_prob_max_pct=precip_prob_max,
                primary_category=dest.primary_category,
                marine=marine_summary,
                snow=snow_summary,
                children_count=request.children_count,
                horizon_days=settings.weather_forecast_horizon_days,
            )

            items.append(
                WeatherTripPreviewItem(
                    destination_id=dest.id,
                    slug=dest.slug,
                    coverage=coverage,
                    fetched_at=weather_data.fetched_at,
                    is_stale=weather_data.is_stale,
                    provider_error=weather_data.provider_error,
                    temp_min_c=temp_min,
                    temp_max_c=temp_max,
                    avg_temp_c=avg_temp,
                    precip_prob_max_pct=precip_prob_max,
                    rainy_days_count=rainy_days_count,
                    typical_rainy_days_per_month=typical_rainy,
                    dominant_condition=dominant_cond,
                    dominant_label=dominant_label,
                    weather_score=weather_score,
                    suits_preference=suits,
                    summary_text=summary_text,
                    highlights=highlights,
                    marine=marine_summary,
                    snow=snow_summary,
                ),
            )

        return WeatherTripPreviewResponse(
            start_date=request.start_date,
            end_date=request.end_date,
            items=items,
        )

    async def get_trip_weather(
        self,
        repo: WeatherRepository,
        trip: SavedTripDetailResponse,
        *,
        include_alternatives: bool = True,
        refresh: bool = False,
    ) -> TripWeatherResponse:
        """Return day-by-day weather, activity risk assessments, and indoor alternatives."""
        assert trip.destination_id is not None
        dest = repo.get_destination_with_climate(trip.destination_id)
        if dest is None:
            raise WeatherValidationError("Trip destination could not be loaded.")

        resolved = await self._resolve_destinations_weather(
            [dest],
            start_date=trip.start_date,
            force_refresh=refresh,
            allow_met_norway_fallback=True,
        )
        weather_data = resolved[dest.id]

        days, coverage, forecast_available_from = self._build_days_for_destination(
            dest=dest,
            weather_data=weather_data,
            start_date=trip.start_date,
            end_date=trip.end_date,
            climate_preference=trip.effective_preferences.climate_preference,
            children_count=trip.children_count,
        )

        day_source_by_date = {d.date: d.source for d in days}
        rain_threshold = effective_rain_threshold(
            trip.travel_group,
            trip.children_count,
            base_threshold=settings.weather_rain_threshold,
            family_threshold=settings.weather_rain_threshold_family,
        )

        forecast_hourly = weather_data.forecast.hourly if weather_data.forecast else ()
        assessments = [
            assess_itinerary_item(
                item=item,
                day_hourly_points=[
                    pt for pt in forecast_hourly if pt.local_date == item.scheduled_date
                ],
                day_source=day_source_by_date.get(item.scheduled_date, "unavailable"),
                rain_threshold_pct=rain_threshold,
                children_count=trip.children_count,
            )
            for item in trip.itinerary_items
        ]

        if include_alternatives and any(a.is_flagged for a in assessments):
            scheduled_ids = [item.poi_id for item in trip.itinerary_items]
            indoor_candidates = repo.list_indoor_pois(
                destination_slug=dest.slug,
                exclude_poi_ids=scheduled_ids,
            )
            remaining_budget: float | None = None
            if trip.cost_estimate is not None:
                remaining_budget = max(0.0, float(trip.cost_estimate.remaining_budget_eur))

            item_by_id = {item.id: item for item in trip.itinerary_items}
            interest_scores: InterestScores = trip.effective_preferences.interest_scores
            updated_assessments = []
            for assessment in assessments:
                if assessment.is_flagged:
                    flagged_item = item_by_id[assessment.itinerary_item_id]
                    alternatives = rank_indoor_alternatives(
                        flagged_item=flagged_item,
                        candidates=indoor_candidates,
                        interest_scores=interest_scores,
                        remaining_budget_eur=remaining_budget,
                    )
                    updated_assessments.append(
                        assessment.model_copy(update={"indoor_alternatives": alternatives}),
                    )
                else:
                    updated_assessments.append(assessment)
            assessments = updated_assessments

        advisories = build_trip_advisories(
            days=days,
            item_assessments=assessments,
            primary_category=dest.primary_category,
            children_count=trip.children_count,
            travel_group=trip.travel_group,
            coverage=coverage,
        )
        trip_weather_score = round(sum(d.day_score for d in days) / len(days), 2) if days else 0.5
        provider = weather_data.provider
        attribution = _PROVIDER_ATTRIBUTION[provider]

        return TripWeatherResponse(
            trip_id=trip.id,
            destination_slug=dest.slug,
            destination_timezone=dest.timezone,
            primary_category=dest.primary_category,
            coverage=coverage,
            provider=provider,
            attribution=attribution,
            fetched_at=weather_data.fetched_at,
            is_stale=weather_data.is_stale,
            provider_error=weather_data.provider_error,
            forecast_available_from=forecast_available_from,
            trip_weather_score=trip_weather_score,
            effective_rain_threshold_pct=rain_threshold,
            advisories=advisories,
            days=days,
            item_assessments=assessments,
        )


def _aggregate_marine_summary(forecast_days: list[TripDayWeather]) -> MarineSummary | None:
    marines = [d.marine for d in forecast_days if d.marine is not None]
    if not marines:
        return None
    ssts = [m.sea_surface_temp_c for m in marines if m.sea_surface_temp_c is not None]
    waves = [m.wave_height_max_m for m in marines if m.wave_height_max_m is not None]
    swells = [m.swell_wave_height_max_m for m in marines if m.swell_wave_height_max_m is not None]
    return MarineSummary(
        sea_surface_temp_c=round(sum(ssts) / len(ssts), 1) if ssts else None,
        wave_height_max_m=round(max(waves), 2) if waves else None,
        swell_wave_height_max_m=round(max(swells), 2) if swells else None,
    )


def _aggregate_snow_summary(forecast_days: list[TripDayWeather]) -> SnowSummary | None:
    snows = [d.snow for d in forecast_days if d.snow is not None]
    if not snows:
        return None
    falls = [s.snowfall_sum_cm for s in snows if s.snowfall_sum_cm is not None]
    depths = [s.snow_depth_cm for s in snows if s.snow_depth_cm is not None]
    return SnowSummary(
        snowfall_sum_cm=round(sum(falls), 1) if falls else None,
        snow_depth_cm=round(max(depths), 1) if depths else None,
    )


_default_cache = InMemoryWeatherCache()


def reset_weather_service_cache() -> None:
    """Clear the default process-wide weather cache (primarily for tests)."""
    _default_cache.clear()


def get_weather_service() -> WeatherService:
    """FastAPI dependency returning a WeatherService backed by the shared TTL cache."""
    open_meteo = OpenMeteoClient(
        base_url=settings.open_meteo_base_url,
        marine_base_url=settings.open_meteo_marine_base_url,
        timeout_seconds=settings.weather_http_timeout_seconds,
        forecast_days=settings.weather_forecast_horizon_days,
    )
    met_norway = (
        MetNorwayClient(
            user_agent=settings.met_norway_user_agent,
            timeout_seconds=settings.weather_http_timeout_seconds,
        )
        if settings.met_norway_user_agent.strip()
        else None
    )
    return WeatherService(
        open_meteo_client=open_meteo,
        cache=_default_cache,
        met_norway_client=met_norway,
    )
