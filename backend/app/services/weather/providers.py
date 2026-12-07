"""HTTP clients for Open-Meteo (primary batched) and MET Norway (single fallback)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.schemas.destination import DestinationPrimaryCategory
from app.services.weather.scoring import (
    DailyMarinePoint,
    DailyWeatherPoint,
    ForecastDataset,
    HourlyMarinePoint,
    HourlyWeatherPoint,
    MarineDataset,
)

MAX_BATCH_LOCATIONS = 40

_FORECAST_HOURLY_VARS = (
    "temperature_2m,apparent_temperature,precipitation_probability,precipitation,"
    "weather_code,wind_speed_10m,uv_index,cloud_cover,snowfall,snow_depth"
)
_FORECAST_DAILY_VARS = (
    "weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
    "apparent_temperature_min,precipitation_sum,precipitation_probability_max,"
    "wind_speed_10m_max,uv_index_max,snowfall_sum"
)
_MARINE_HOURLY_VARS = "sea_surface_temperature,wave_height,swell_wave_height"
_MARINE_DAILY_VARS = "wave_height_max,swell_wave_height_max"

_MET_NORWAY_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"


class WeatherProviderError(RuntimeError):
    """Raised when an upstream weather provider fails, times out, or returns invalid data."""


@dataclass(frozen=True)
class LocationQuery:
    """Minimal destination coordinate/timezone descriptor for upstream weather queries."""

    destination_id: UUID
    latitude: float
    longitude: float
    timezone: str
    primary_category: DestinationPrimaryCategory


def _safe_float(values: Sequence[Any], idx: int, default: float = 0.0) -> float:
    if idx >= len(values) or values[idx] is None:
        return default
    return float(values[idx])


def _safe_opt_float(values: Sequence[Any], idx: int) -> float | None:
    if idx >= len(values) or values[idx] is None:
        return None
    return float(values[idx])


def _safe_int(values: Sequence[Any], idx: int, default: int = 0) -> int:
    if idx >= len(values) or values[idx] is None:
        return default
    return int(round(float(values[idx])))


def _parse_local_datetime(raw: str) -> tuple[date, int]:
    dt = datetime.fromisoformat(raw)
    return dt.date(), dt.hour


def _parse_open_meteo_forecast_item(
    item: dict[str, Any],
    fallback_tz: str,
) -> ForecastDataset:
    hourly_block = item.get("hourly")
    daily_block = item.get("daily")
    if not isinstance(hourly_block, dict) or not isinstance(daily_block, dict):
        raise WeatherProviderError("Open-Meteo forecast payload missing hourly or daily section.")

    times = hourly_block.get("time") or []
    temps = hourly_block.get("temperature_2m") or []
    app_temps = hourly_block.get("apparent_temperature") or []
    precip_probs = hourly_block.get("precipitation_probability") or []
    precips = hourly_block.get("precipitation") or []
    wmo_codes = hourly_block.get("weather_code") or []
    winds = hourly_block.get("wind_speed_10m") or []
    uvs = hourly_block.get("uv_index") or []
    clouds = hourly_block.get("cloud_cover") or []
    snowfalls = hourly_block.get("snowfall") or []
    snow_depths_m = hourly_block.get("snow_depth") or []

    hourly_points: list[HourlyWeatherPoint] = []
    for idx, raw_time in enumerate(times):
        local_date, local_hour = _parse_local_datetime(str(raw_time))
        temp = _safe_float(temps, idx)
        app_temp = _safe_float(app_temps, idx, default=temp)
        hourly_points.append(
            HourlyWeatherPoint(
                local_date=local_date,
                local_hour=local_hour,
                temperature_2m=temp,
                apparent_temperature=app_temp,
                precipitation_probability=max(0, min(100, _safe_int(precip_probs, idx))),
                precipitation=max(0.0, _safe_float(precips, idx)),
                weather_code=_safe_int(wmo_codes, idx),
                wind_speed_10m=max(0.0, _safe_float(winds, idx)),
                uv_index=max(0.0, _safe_float(uvs, idx)),
                cloud_cover=max(0.0, min(100.0, _safe_float(clouds, idx, default=50.0))),
                snowfall=max(0.0, _safe_float(snowfalls, idx)),
                # Open-Meteo snow_depth is reported in meters; convert to centimeters.
                snow_depth_cm=max(0.0, _safe_float(snow_depths_m, idx) * 100.0),
            ),
        )

    d_times = daily_block.get("time") or []
    d_wmo = daily_block.get("weather_code") or []
    d_tmax = daily_block.get("temperature_2m_max") or []
    d_tmin = daily_block.get("temperature_2m_min") or []
    d_amax = daily_block.get("apparent_temperature_max") or []
    d_amin = daily_block.get("apparent_temperature_min") or []
    d_psum = daily_block.get("precipitation_sum") or []
    d_pprob = daily_block.get("precipitation_probability_max") or []
    d_wind = daily_block.get("wind_speed_10m_max") or []
    d_uv = daily_block.get("uv_index_max") or []
    d_snow = daily_block.get("snowfall_sum") or []

    daily_map: dict[date, DailyWeatherPoint] = {}
    for idx, raw_day in enumerate(d_times):
        d = date.fromisoformat(str(raw_day)[:10])
        tmax = _safe_float(d_tmax, idx)
        tmin = _safe_float(d_tmin, idx, default=tmax)
        daily_map[d] = DailyWeatherPoint(
            local_date=d,
            weather_code=_safe_int(d_wmo, idx),
            temperature_2m_max=tmax,
            temperature_2m_min=tmin,
            apparent_temperature_max=_safe_float(d_amax, idx, default=tmax),
            apparent_temperature_min=_safe_float(d_amin, idx, default=tmin),
            precipitation_sum=max(0.0, _safe_float(d_psum, idx)),
            precipitation_probability_max=max(0, min(100, _safe_int(d_pprob, idx))),
            wind_speed_10m_max=max(0.0, _safe_float(d_wind, idx)),
            uv_index_max=max(0.0, _safe_float(d_uv, idx)),
            snowfall_sum=max(0.0, _safe_float(d_snow, idx)),
        )

    resolved_tz = str(item.get("timezone") or fallback_tz)
    return ForecastDataset(
        hourly=tuple(hourly_points),
        daily=daily_map,
        timezone=resolved_tz,
        provider="open_meteo",
    )


def _parse_open_meteo_marine_item(item: dict[str, Any]) -> MarineDataset:
    hourly_block = item.get("hourly") or {}
    daily_block = item.get("daily") or {}

    times = hourly_block.get("time") or []
    ssts = hourly_block.get("sea_surface_temperature") or []
    waves = hourly_block.get("wave_height") or []
    swells = hourly_block.get("swell_wave_height") or []

    hourly_points: list[HourlyMarinePoint] = []
    for idx, raw_time in enumerate(times):
        local_date, local_hour = _parse_local_datetime(str(raw_time))
        hourly_points.append(
            HourlyMarinePoint(
                local_date=local_date,
                local_hour=local_hour,
                sea_surface_temperature=_safe_opt_float(ssts, idx),
                wave_height=_safe_opt_float(waves, idx),
                swell_wave_height=_safe_opt_float(swells, idx),
            ),
        )

    d_times = daily_block.get("time") or []
    d_waves = daily_block.get("wave_height_max") or []
    d_swells = daily_block.get("swell_wave_height_max") or []
    daily_map: dict[date, DailyMarinePoint] = {}
    for idx, raw_day in enumerate(d_times):
        d = date.fromisoformat(str(raw_day)[:10])
        daily_map[d] = DailyMarinePoint(
            local_date=d,
            wave_height_max=_safe_opt_float(d_waves, idx),
            swell_wave_height_max=_safe_opt_float(d_swells, idx),
        )

    return MarineDataset(hourly=tuple(hourly_points), daily=daily_map)


class OpenMeteoClient:
    """Async batched HTTP client for Open-Meteo Forecast and Marine APIs."""

    def __init__(
        self,
        *,
        base_url: str,
        marine_base_url: str,
        timeout_seconds: float = 5.0,
        forecast_days: int = 16,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._marine_base_url = marine_base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._forecast_days = forecast_days
        self._transport = transport

    async def _get_json(self, url: str, params: dict[str, str]) -> Any:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherProviderError(f"Open-Meteo request failed: {exc}") from exc

    async def _fetch_chunked(
        self,
        *,
        url: str,
        locations: Sequence[LocationQuery],
        extra_params: dict[str, str],
    ) -> list[tuple[LocationQuery, dict[str, Any]]]:
        results: list[tuple[LocationQuery, dict[str, Any]]] = []
        for idx in range(0, len(locations), MAX_BATCH_LOCATIONS):
            chunk = list(locations[idx : idx + MAX_BATCH_LOCATIONS])
            tz_param = "auto" if len(chunk) > 1 else (chunk[0].timezone or "auto")
            params = {
                "latitude": ",".join(f"{loc.latitude:.4f}" for loc in chunk),
                "longitude": ",".join(f"{loc.longitude:.4f}" for loc in chunk),
                "timezone": tz_param,
                "forecast_days": str(self._forecast_days),
                **extra_params,
            }
            payload = await self._get_json(url, params)
            items = payload if isinstance(payload, list) else [payload]
            if len(items) != len(chunk):
                raise WeatherProviderError(
                    f"Open-Meteo returned {len(items)} items for {len(chunk)} coordinates.",
                )
            for loc, item in zip(chunk, items, strict=True):
                if not isinstance(item, dict):
                    raise WeatherProviderError("Open-Meteo returned non-object location item.")
                results.append((loc, item))
        return results

    async def fetch_forecasts(
        self,
        locations: Sequence[LocationQuery],
    ) -> dict[UUID, ForecastDataset]:
        """Fetch 16-day hourly and daily forecasts for one or more destinations."""
        if not locations:
            return {}
        pairs = await self._fetch_chunked(
            url=f"{self._base_url}/forecast",
            locations=locations,
            extra_params={
                "hourly": _FORECAST_HOURLY_VARS,
                "daily": _FORECAST_DAILY_VARS,
            },
        )
        return {
            loc.destination_id: _parse_open_meteo_forecast_item(item, loc.timezone)
            for loc, item in pairs
        }

    async def fetch_marine(
        self,
        locations: Sequence[LocationQuery],
    ) -> dict[UUID, MarineDataset]:
        """Fetch 16-day marine conditions for one or more coastal destinations."""
        if not locations:
            return {}
        pairs = await self._fetch_chunked(
            url=f"{self._marine_base_url}/marine",
            locations=locations,
            extra_params={
                "hourly": _MARINE_HOURLY_VARS,
                "daily": _MARINE_DAILY_VARS,
            },
        )
        return {loc.destination_id: _parse_open_meteo_marine_item(item) for loc, item in pairs}


def _met_symbol_to_wmo(symbol_code: str | None) -> int:
    if not symbol_code:
        return 2
    base = symbol_code.split("_", 1)[0].lower()
    if "thunder" in base:
        return 95
    if "heavysnow" in base:
        return 75
    if "snow" in base:
        return 71
    if "sleet" in base:
        return 66
    if "heavyrain" in base:
        return 65
    if "rain" in base:
        return 61 if "light" in base else 63
    if "fog" in base:
        return 45
    if base == "clearsky":
        return 0
    if base == "fair":
        return 1
    if base == "partlycloudy":
        return 2
    if base == "cloudy":
        return 3
    return 2


class MetNorwayClient:
    """Single-destination fallback client for MET Norway Locationforecast 2.0."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 5.0,
        endpoint_url: str = _MET_NORWAY_URL,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._user_agent = user_agent.strip()
        self._timeout = timeout_seconds
        self._endpoint_url = endpoint_url
        self._transport = transport

    async def fetch_forecast(self, location: LocationQuery) -> ForecastDataset:
        """Fetch Locationforecast 2.0 timeseries for one destination."""
        if not self._user_agent:
            raise WeatherProviderError("MET Norway User-Agent is not configured.")

        params = {
            "lat": f"{location.latitude:.4f}",
            "lon": f"{location.longitude:.4f}",
        }
        headers = {"User-Agent": self._user_agent}
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.get(self._endpoint_url, params=params, headers=headers)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherProviderError(f"MET Norway request failed: {exc}") from exc

        try:
            tz = ZoneInfo(location.timezone)
        except ZoneInfoNotFoundError:
            tz = UTC

        series = (payload.get("properties") or {}).get("timeseries")
        if not isinstance(series, list) or not series:
            raise WeatherProviderError("MET Norway payload missing properties.timeseries.")

        hourly_points: list[HourlyWeatherPoint] = []
        by_day: dict[date, list[HourlyWeatherPoint]] = defaultdict(list)

        for entry in series:
            if not isinstance(entry, dict):
                continue
            raw_time = entry.get("time")
            data = entry.get("data") or {}
            instant = ((data.get("instant") or {}).get("details")) or {}
            next_1h = data.get("next_1_hours") or {}
            next_6h = data.get("next_6_hours") or {}
            period = next_1h or next_6h
            if not raw_time:
                continue

            utc_dt = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
            local_dt = utc_dt.astimezone(tz)
            temp = float(instant.get("air_temperature", 0.0))
            wind_ms = float(instant.get("wind_speed", 0.0))
            wind_kmh = round(wind_ms * 3.6, 1)
            cloud = float(instant.get("cloud_area_fraction", 50.0))
            uv = float(instant.get("ultraviolet_index_clear_sky", 0.0))
            precip_details = period.get("details") or {}
            precip_mm = float(precip_details.get("precipitation_amount", 0.0))
            precip_prob = precip_details.get("probability_of_precipitation")
            if precip_prob is None:
                precip_prob = 70 if precip_mm >= 0.5 else (30 if precip_mm > 0 else 10)
            symbol = (period.get("summary") or {}).get("symbol_code")
            wmo_code = _met_symbol_to_wmo(symbol)

            point = HourlyWeatherPoint(
                local_date=local_dt.date(),
                local_hour=local_dt.hour,
                temperature_2m=temp,
                apparent_temperature=temp,
                precipitation_probability=max(0, min(100, int(round(float(precip_prob))))),
                precipitation=max(0.0, precip_mm),
                weather_code=wmo_code,
                wind_speed_10m=max(0.0, wind_kmh),
                uv_index=max(0.0, uv),
                cloud_cover=max(0.0, min(100.0, cloud)),
            )
            hourly_points.append(point)
            by_day[point.local_date].append(point)

        if not hourly_points:
            raise WeatherProviderError("MET Norway timeseries contained no usable entries.")

        daily_map: dict[date, DailyWeatherPoint] = {}
        for d, pts in by_day.items():
            worst_wmo = max(pts, key=lambda p: (p.precipitation, p.precipitation_probability))
            temps = [p.temperature_2m for p in pts]
            daily_map[d] = DailyWeatherPoint(
                local_date=d,
                weather_code=worst_wmo.weather_code,
                temperature_2m_max=max(temps),
                temperature_2m_min=min(temps),
                apparent_temperature_max=max(temps),
                apparent_temperature_min=min(temps),
                precipitation_sum=round(sum(p.precipitation for p in pts), 2),
                precipitation_probability_max=max(p.precipitation_probability for p in pts),
                wind_speed_10m_max=max(p.wind_speed_10m for p in pts),
                uv_index_max=max(p.uv_index for p in pts),
            )

        return ForecastDataset(
            hourly=tuple(hourly_points),
            daily=daily_map,
            timezone=location.timezone,
            provider="met_norway",
        )
