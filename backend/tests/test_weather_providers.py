"""Unit tests for OpenMeteoClient, MetNorwayClient, and InMemoryWeatherCache."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import httpx
import pytest

from app.services.weather.cache import (
    CacheEntry,
    InMemoryWeatherCache,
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


def _open_meteo_payload(
    *,
    day: str = "2026-12-12",
    snow_depth_m: float = 0.65,
    tz: str = "Europe/Paris",
) -> dict:
    times = [f"{day}T{h:02d}:00" for h in range(24)]
    return {
        "timezone": tz,
        "hourly": {
            "time": times,
            "temperature_2m": [8.0] * 24,
            "apparent_temperature": [6.5] * 24,
            "precipitation_probability": [20] * 24,
            "precipitation": [0.0] * 24,
            "weather_code": [2] * 24,
            "wind_speed_10m": [12.0] * 24,
            "uv_index": [2.0] * 24,
            "cloud_cover": [30.0] * 24,
            "snowfall": [0.5] * 24,
            "snow_depth": [snow_depth_m] * 24,
        },
        "daily": {
            "time": [day],
            "weather_code": [2],
            "temperature_2m_max": [11.0],
            "temperature_2m_min": [5.0],
            "apparent_temperature_max": [9.5],
            "apparent_temperature_min": [3.5],
            "precipitation_sum": [0.0],
            "precipitation_probability_max": [20],
            "wind_speed_10m_max": [15.0],
            "uv_index_max": [2.4],
            "snowfall_sum": [12.0],
        },
    }


def _marine_payload(day: str = "2026-12-12") -> dict:
    times = [f"{day}T{h:02d}:00" for h in range(24)]
    return {
        "timezone": "Europe/Athens",
        "hourly": {
            "time": times,
            "sea_surface_temperature": [24.2] * 24,
            "wave_height": [0.4] * 24,
            "swell_wave_height": [0.2] * 24,
        },
        "daily": {
            "time": [day],
            "wave_height_max": [0.6],
            "swell_wave_height_max": [0.3],
        },
    }


@pytest.mark.asyncio
async def test_open_meteo_handles_single_dict_and_multi_list_and_snow_depth_units():
    loc1 = LocationQuery(
        destination_id=UUID("11111111-1111-4111-8111-111111111111"),
        latitude=45.2981,
        longitude=6.5800,
        timezone="Europe/Paris",
        primary_category="mountain_ski",
    )
    loc2 = LocationQuery(
        destination_id=UUID("22222222-2222-4222-8222-222222222222"),
        latitude=36.3932,
        longitude=25.4615,
        timezone="Europe/Athens",
        primary_category="beach_seaside",
    )
    recorded_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded_urls.append(str(request.url))
        if "marine-api" in str(request.url):
            return httpx.Response(200, json=_marine_payload())
        lat_param = request.url.params.get("latitude", "")
        if "," in lat_param:
            return httpx.Response(
                200,
                json=[
                    _open_meteo_payload(snow_depth_m=0.65, tz="Europe/Paris"),
                    _open_meteo_payload(snow_depth_m=0.0, tz="Europe/Athens"),
                ],
            )
        return httpx.Response(200, json=_open_meteo_payload(snow_depth_m=0.65))

    client = OpenMeteoClient(
        base_url="https://api.open-meteo.com/v1",
        marine_base_url="https://marine-api.open-meteo.com/v1",
        transport=httpx.MockTransport(handler),
    )

    single = await client.fetch_forecasts([loc1])
    assert loc1.destination_id in single
    assert single[loc1.destination_id].hourly[0].snow_depth_cm == pytest.approx(65.0)

    batched = await client.fetch_forecasts([loc1, loc2])
    assert len(batched) == 2
    assert batched[loc2.destination_id].timezone == "Europe/Athens"

    marine = await client.fetch_marine([loc2])
    assert marine[loc2.destination_id].daily[date(2026, 12, 12)].wave_height_max == 0.6
    assert any("timezone=auto" in url for url in recorded_urls)


@pytest.mark.asyncio
async def test_open_meteo_errors_raise_weather_provider_error():
    loc = LocationQuery(
        destination_id=UUID("11111111-1111-4111-8111-111111111111"),
        latitude=48.8566,
        longitude=2.3522,
        timezone="Europe/Paris",
        primary_category="city_break_cultural",
    )

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    timeout_client = OpenMeteoClient(
        base_url="https://api.open-meteo.com/v1",
        marine_base_url="https://marine-api.open-meteo.com/v1",
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(WeatherProviderError):
        await timeout_client.fetch_forecasts([loc])

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, json={"error": True})

    err_client = OpenMeteoClient(
        base_url="https://api.open-meteo.com/v1",
        marine_base_url="https://marine-api.open-meteo.com/v1",
        transport=httpx.MockTransport(error_handler),
    )
    with pytest.raises(WeatherProviderError):
        await err_client.fetch_forecasts([loc])


@pytest.mark.asyncio
async def test_met_norway_rounds_coordinates_sends_user_agent_and_parses_timeseries():
    loc = LocationQuery(
        destination_id=UUID("11111111-1111-4111-8111-111111111111"),
        latitude=48.8566123,
        longitude=2.3522456,
        timezone="Europe/Paris",
        primary_category="city_break_cultural",
    )
    captured_headers: dict[str, str] = {}
    captured_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        captured_params.update(dict(request.url.params))
        payload = {
            "properties": {
                "timeseries": [
                    {
                        "time": "2026-12-12T12:00:00Z",
                        "data": {
                            "instant": {
                                "details": {
                                    "air_temperature": 9.5,
                                    "wind_speed": 5.0,
                                    "cloud_area_fraction": 40.0,
                                    "ultraviolet_index_clear_sky": 1.5,
                                },
                            },
                            "next_1_hours": {
                                "summary": {"symbol_code": "lightrain_day"},
                                "details": {
                                    "precipitation_amount": 1.2,
                                    "probability_of_precipitation": 75.0,
                                },
                            },
                        },
                    },
                ],
            },
        }
        return httpx.Response(200, content=json.dumps(payload).encode("utf-8"))

    client = MetNorwayClient(
        user_agent="VoyageApp/1.0 (test@voyage.example)",
        transport=httpx.MockTransport(handler),
    )
    dataset = await client.fetch_forecast(loc)
    assert captured_params == {"lat": "48.8566", "lon": "2.3522"}
    assert captured_headers["user-agent"] == "VoyageApp/1.0 (test@voyage.example)"
    assert dataset.provider == "met_norway"
    assert dataset.hourly[0].local_hour == 13  # UTC+1 in Paris winter
    assert dataset.hourly[0].weather_code == 61
    assert dataset.daily[date(2026, 12, 12)].precipitation_sum == 1.2


def test_in_memory_cache_fresh_stale_and_refresh_cooldown():
    cache = InMemoryWeatherCache()
    dest_id = UUID("11111111-1111-4111-8111-111111111111")
    t0 = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    entry = CacheEntry(payload={"ok": True}, fetched_at=t0, provider="open_meteo")
    cache.set(("open_meteo_forecast", dest_id), entry)

    loaded = cache.get(("open_meteo_forecast", dest_id))
    assert loaded is not None

    assert is_fresh(loaded, t0 + timedelta(minutes=30), 7200) is True
    assert can_refresh(loaded, t0 + timedelta(minutes=5), 900) is False
    assert can_refresh(loaded, t0 + timedelta(minutes=20), 900) is True

    t_stale = t0 + timedelta(hours=3)
    assert is_fresh(loaded, t_stale, 7200) is False
    assert is_usable_stale(loaded, t_stale, 86400) is True

    t_expired = t0 + timedelta(hours=25)
    assert is_usable_stale(loaded, t_expired, 86400) is False
