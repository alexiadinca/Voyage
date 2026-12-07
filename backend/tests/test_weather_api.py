"""API integration tests for weather trip-preview and trip weather endpoints."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter, weather_refresh_limiter
from app.main import app
from app.services.weather.cache import InMemoryWeatherCache
from app.services.weather.providers import MetNorwayClient, OpenMeteoClient
from app.services.weather.service import WeatherService, get_weather_service

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_ID = "11111111-1111-4111-8111-111111111111"
ROME_ID = "22222222-2222-4222-8222-222222222222"
SANTORINI_ID = "33333333-3333-4333-8333-333333333333"
VAL_THORENS_ID = "44444444-4444-4444-8444-444444444444"

PARIS_PARK_ID = "aaaa1111-1111-4111-8111-111111111111"
PARIS_MUSEUM_MORNING_ID = "aaaa2222-2222-4222-8222-222222222222"
PARIS_INDOOR_ALT_NEAR_ID = "aaaa3333-3333-4333-8333-333333333333"
PARIS_INDOOR_ALT_FAR_ID = "aaaa4444-4444-4444-8444-444444444444"
PARIS_INDOOR_ALT_PRICEY_ID = "aaaa5555-5555-4555-8555-555555555555"

NOW_UTC = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)

_SQLITE_SCHEMA = """
create table user_profiles (
    user_id text primary key,
    is_admin boolean not null default 0
);

create table destinations (
    id text primary key,
    slug text not null unique,
    city text not null,
    country text not null,
    primary_category text not null,
    latitude real not null,
    longitude real not null,
    timezone text not null,
    description text not null,
    supported_categories text not null default '[]',
    active integer not null default 1
);

create table destination_features (
    destination_id text primary key references destinations (id) on delete cascade,
    accommodation_economy_eur numeric not null,
    accommodation_standard_eur numeric not null,
    accommodation_premium_eur numeric not null,
    daily_food_eur numeric not null,
    daily_local_transport_eur numeric not null
);

create table destination_poi_coverage (
    destination_slug text primary key,
    destination_id text,
    usable_poi_count integer not null default 0,
    eligible_for_full_planning integer not null default 0,
    category_counts text not null default '{}',
    manual_verification_status text not null default 'pending'
);

create table destination_monthly_climate (
    destination_id text not null,
    month integer not null,
    avg_temp_c real not null,
    avg_precipitation_mm real not null,
    rainy_days real not null,
    precipitation_indicators text not null default '{}',
    primary key (destination_id, month)
);

create table points_of_interest (
    id text primary key,
    destination_id text,
    destination_slug text not null,
    osm_type text not null,
    osm_id integer not null,
    name text not null,
    category text not null,
    interest_tags text not null default '[]',
    latitude real not null,
    longitude real not null,
    description text,
    admission_cost_eur real,
    admission_fee_status text not null default 'unknown',
    opening_hours text,
    website text,
    visit_duration_minutes integer not null,
    indoor_outdoor text not null default 'unknown',
    popularity_score real
);

create table trips (
    id text primary key,
    user_id text not null,
    destination_id text references destinations (id) on delete restrict,
    start_date text not null,
    end_date text not null,
    trip_days integer not null,
    total_budget_eur numeric not null,
    traveler_count integer not null,
    travel_group text,
    children_count integer not null default 0,
    budget_per_person_eur numeric not null,
    status text not null default 'draft',
    preference_overrides text not null default '{}',
    effective_preferences text not null default '{}',
    profile_revision integer,
    saved_at text,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table trip_poi_selections (
    id text primary key,
    trip_id text not null,
    poi_id text not null,
    selected_by_user integer not null default 1,
    pinned integer not null default 0,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table itinerary_items (
    id text primary key,
    trip_id text not null,
    day_number integer not null,
    scheduled_date text not null,
    time_slot text not null,
    position integer not null,
    poi_id text not null,
    start_time text not null,
    end_time text not null,
    opening_hours_status text not null default 'unknown',
    opening_hours_warning text,
    notes text,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table trip_cost_estimates (
    trip_id text primary key,
    estimated_total_eur numeric not null,
    cost_breakdown text not null,
    warnings text not null default '[]',
    exclusions text not null default '[]',
    is_indicative integer not null default 1,
    calculated_at text not null default current_timestamp
);
"""


def _auth_headers(user_id: str) -> dict[str, str]:
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": f"{user_id}@example.com",
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _build_forecast_item(
    *,
    start_day: date,
    num_days: int = 16,
    timezone: str = "Europe/Paris",
    hour_overrides: dict[tuple[date, int], tuple[int, float, int]] | None = None,
    temp_c: float = 17.0,
    snow_depth_m: float = 0.0,
    snowfall_cm: float = 0.0,
    daily_wmo_default: int = 1,
) -> dict[str, Any]:
    overrides = hour_overrides or {}
    h_time: list[str] = []
    h_temp: list[float] = []
    h_app: list[float] = []
    h_prob: list[int] = []
    h_mm: list[float] = []
    h_wmo: list[int] = []
    h_wind: list[float] = []
    h_uv: list[float] = []
    h_cloud: list[float] = []
    h_snow: list[float] = []
    h_depth: list[float] = []

    d_time: list[str] = []
    d_wmo: list[int] = []
    d_tmax: list[float] = []
    d_tmin: list[float] = []
    d_amax: list[float] = []
    d_amin: list[float] = []
    d_psum: list[float] = []
    d_pprob: list[int] = []
    d_wind: list[float] = []
    d_uv: list[float] = []
    d_snow: list[float] = []

    for offset in range(num_days):
        d = start_day + timedelta(days=offset)
        day_probs: list[int] = []
        day_mms: list[float] = []
        day_wmos: list[int] = []
        for hour in range(24):
            prob, mm, wmo = overrides.get((d, hour), (10, 0.0, daily_wmo_default))
            h_time.append(f"{d.isoformat()}T{hour:02d}:00")
            h_temp.append(temp_c)
            h_app.append(temp_c - 1.0)
            h_prob.append(prob)
            h_mm.append(mm)
            h_wmo.append(wmo)
            h_wind.append(14.0)
            h_uv.append(3.0)
            h_cloud.append(25.0)
            h_snow.append(snowfall_cm / 24.0)
            h_depth.append(snow_depth_m)
            day_probs.append(prob)
            day_mms.append(mm)
            day_wmos.append(wmo)

        d_time.append(d.isoformat())
        d_wmo.append(max(day_wmos))
        d_tmax.append(temp_c + 2.0)
        d_tmin.append(temp_c - 3.0)
        d_amax.append(temp_c + 1.0)
        d_amin.append(temp_c - 4.0)
        d_psum.append(round(sum(day_mms), 2))
        d_pprob.append(max(day_probs))
        d_wind.append(16.0)
        d_uv.append(3.5)
        d_snow.append(snowfall_cm)

    return {
        "timezone": timezone,
        "hourly": {
            "time": h_time,
            "temperature_2m": h_temp,
            "apparent_temperature": h_app,
            "precipitation_probability": h_prob,
            "precipitation": h_mm,
            "weather_code": h_wmo,
            "wind_speed_10m": h_wind,
            "uv_index": h_uv,
            "cloud_cover": h_cloud,
            "snowfall": h_snow,
            "snow_depth": h_depth,
        },
        "daily": {
            "time": d_time,
            "weather_code": d_wmo,
            "temperature_2m_max": d_tmax,
            "temperature_2m_min": d_tmin,
            "apparent_temperature_max": d_amax,
            "apparent_temperature_min": d_amin,
            "precipitation_sum": d_psum,
            "precipitation_probability_max": d_pprob,
            "wind_speed_10m_max": d_wind,
            "uv_index_max": d_uv,
            "snowfall_sum": d_snow,
        },
    }


def _build_marine_item(start_day: date, num_days: int = 16) -> dict[str, Any]:
    h_time: list[str] = []
    h_sst: list[float] = []
    h_wave: list[float] = []
    h_swell: list[float] = []
    d_time: list[str] = []
    d_wave: list[float] = []
    d_swell: list[float] = []
    for offset in range(num_days):
        d = start_day + timedelta(days=offset)
        for hour in range(24):
            h_time.append(f"{d.isoformat()}T{hour:02d}:00")
            h_sst.append(24.5)
            h_wave.append(0.4)
            h_swell.append(0.2)
        d_time.append(d.isoformat())
        d_wave.append(0.6)
        d_swell.append(0.3)
    return {
        "timezone": "Europe/Athens",
        "hourly": {
            "time": h_time,
            "sea_surface_temperature": h_sst,
            "wave_height": h_wave,
            "swell_wave_height": h_swell,
        },
        "daily": {
            "time": d_time,
            "wave_height_max": d_wave,
            "swell_wave_height_max": d_swell,
        },
    }


def _seed_base_catalog(session: Session) -> None:
    destinations = [
        (
            PARIS_ID,
            "paris",
            "Paris",
            "France",
            "city_break_cultural",
            48.8566,
            2.3522,
            "Europe/Paris",
        ),
        (ROME_ID, "rome", "Rome", "Italy", "city_break_cultural", 41.9028, 12.4964, "Europe/Rome"),
        (
            SANTORINI_ID,
            "santorini",
            "Santorini",
            "Greece",
            "beach_seaside",
            36.3932,
            25.4615,
            "Europe/Athens",
        ),
        (
            VAL_THORENS_ID,
            "val-thorens",
            "Val Thorens",
            "France",
            "mountain_ski",
            45.2981,
            6.5800,
            "Europe/Paris",
        ),
    ]
    for did, slug, city, country, cat, lat, lon, tz in destinations:
        session.execute(
            text(
                """
                insert into destinations
                    (id, slug, city, country, primary_category, latitude, longitude,
                     timezone, description, active)
                values
                    (:id, :slug, :city, :country, :cat, :lat, :lon, :tz, :desc, 1)
                """,
            ),
            {
                "id": did,
                "slug": slug,
                "city": city,
                "country": country,
                "cat": cat,
                "lat": lat,
                "lon": lon,
                "tz": tz,
                "desc": city,
            },
        )
        session.execute(
            text(
                """
                insert into destination_features
                    (destination_id, accommodation_economy_eur, accommodation_standard_eur,
                     accommodation_premium_eur, daily_food_eur, daily_local_transport_eur)
                values (:id, 80, 140, 260, 45, 12)
                """,
            ),
            {"id": did},
        )
        session.execute(
            text(
                "insert into destination_poi_coverage "
                "(destination_slug, destination_id, usable_poi_count, eligible_for_full_planning) "
                "values (:slug, :id, 10, 1)",
            ),
            {"slug": slug, "id": did},
        )
        for month in range(1, 13):
            temp = (
                -2.0
                if slug == "val-thorens" and month in {12, 1, 2}
                else (25.0 if slug == "santorini" and month in {7, 8} else 15.0)
            )
            session.execute(
                text(
                    """
                    insert into destination_monthly_climate
                        (destination_id, month, avg_temp_c, avg_precipitation_mm,
                         rainy_days, precipitation_indicators)
                    values (:id, :m, :temp, 48.0, 6.0, '{}')
                    """,
                ),
                {"id": did, "m": month, "temp": temp},
            )

    pois = [
        (
            PARIS_PARK_ID,
            PARIS_ID,
            "paris",
            "node",
            101,
            "Jardin du Luxembourg",
            "park",
            '["nature"]',
            48.8462,
            2.3372,
            0.0,
            "free",
            120,
            "outdoor",
            0.9,
        ),
        (
            PARIS_MUSEUM_MORNING_ID,
            PARIS_ID,
            "paris",
            "node",
            102,
            "Louvre Museum",
            "museum",
            '["culture"]',
            48.8606,
            2.3376,
            17.0,
            "known_amount",
            120,
            "indoor",
            0.95,
        ),
        (
            PARIS_INDOOR_ALT_NEAR_ID,
            PARIS_ID,
            "paris",
            "node",
            103,
            "Musee d'Orsay",
            "museum",
            '["culture"]',
            48.8600,
            2.3266,
            16.0,
            "known_amount",
            120,
            "indoor",
            0.92,
        ),
        (
            PARIS_INDOOR_ALT_FAR_ID,
            PARIS_ID,
            "paris",
            "node",
            104,
            "La Villette Science",
            "museum",
            '["culture"]',
            48.8956,
            2.3880,
            13.0,
            "known_amount",
            120,
            "indoor",
            0.70,
        ),
        (
            PARIS_INDOOR_ALT_PRICEY_ID,
            PARIS_ID,
            "paris",
            "node",
            105,
            "Luxury Private Show",
            "entertainment",
            '["nightlife"]',
            48.8470,
            2.3380,
            250.0,
            "known_amount",
            90,
            "indoor",
            0.85,
        ),
    ]
    for pid, did, slug, otype, oid, name, cat, tags, lat, lon, cost, fee, dur, io, pop in pois:
        session.execute(
            text(
                """
                insert into points_of_interest
                    (id, destination_id, destination_slug, osm_type, osm_id, name, category,
                     interest_tags, latitude, longitude, admission_cost_eur, admission_fee_status,
                     visit_duration_minutes, indoor_outdoor, popularity_score)
                values
                    (:id, :did, :slug, :otype, :oid, :name, :cat, :tags, :lat, :lon,
                     :cost, :fee, :dur, :io, :pop)
                """,
            ),
            {
                "id": pid,
                "did": did,
                "slug": slug,
                "otype": otype,
                "oid": oid,
                "name": name,
                "cat": cat,
                "tags": tags,
                "lat": lat,
                "lon": lon,
                "cost": cost,
                "fee": fee,
                "dur": dur,
                "io": io,
                "pop": pop,
            },
        )
    session.commit()


def _insert_trip(
    session: Session,
    *,
    trip_id: str,
    user_id: str,
    destination_id: str | None,
    start_date: date,
    end_date: date,
    travel_group: str = "solo",
    children_count: int = 0,
    status_val: str = "saved",
    with_items: bool = True,
) -> None:
    eff_prefs = {
        "travel_pace": "balanced",
        "climate_preference": "mild",
        "crowd_tolerance": "medium",
        "comfort_preference": "standard",
        "interest_scores": {
            "culture": 0.9,
            "nature": 0.6,
            "adventure": 0.4,
            "relaxation": 0.5,
            "gastronomy": 0.7,
            "nightlife": 0.3,
            "beach": 0.2,
            "winter_sports": 0.2,
        },
        "overridden_fields": [],
    }
    trip_days = (end_date - start_date).days + 1
    session.execute(
        text(
            """
            insert into trips
                (id, user_id, destination_id, start_date, end_date, trip_days, total_budget_eur,
                 traveler_count, travel_group, children_count, budget_per_person_eur, status,
                 preference_overrides, effective_preferences)
            values
                (:id, :uid, :did, :sd, :ed, :days, 1200, 2, :tg, :cc, 600, :st, '{}', :prefs)
            """,
        ),
        {
            "id": trip_id,
            "uid": user_id,
            "did": destination_id,
            "sd": start_date.isoformat(),
            "ed": end_date.isoformat(),
            "days": trip_days,
            "tg": travel_group,
            "cc": children_count,
            "st": status_val,
            "prefs": json.dumps(eff_prefs),
        },
    )
    if with_items and destination_id == PARIS_ID:
        session.execute(
            text(
                """
                insert into itinerary_items
                    (id, trip_id, day_number, scheduled_date, time_slot, position,
                     poi_id, start_time, end_time)
                values
                    (:id1, :tid, 1, :sd, 'morning', 1, :poi1, '10:00:00', '12:00:00'),
                    (:id2, :tid, 1, :sd, 'afternoon', 2, :poi2, '14:00:00', '16:00:00')
                """,
            ),
            {
                "id1": str(uuid4()),
                "id2": str(uuid4()),
                "tid": trip_id,
                "sd": start_date.isoformat(),
                "poi1": PARIS_MUSEUM_MORNING_ID,
                "poi2": PARIS_PARK_ID,
            },
        )
        session.execute(
            text(
                """
                insert into trip_cost_estimates
                    (trip_id, estimated_total_eur, cost_breakdown)
                values
                    (:tid, 1150.00, :bd)
                """,
            ),
            {
                "tid": trip_id,
                "bd": json.dumps(
                    {
                        "accommodation_eur": 700,
                        "food_eur": 300,
                        "local_transport_eur": 100,
                        "attractions_eur": 50,
                        "unknown_admission_count": 0,
                    },
                ),
            },
        )
    session.commit()


@pytest.fixture
def weather_env(monkeypatch) -> Iterator[dict[str, Any]]:
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "met_norway_user_agent", "")
    weather_refresh_limiter.reset()
    limiter._storage.reset()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        for stmt in _SQLITE_SCHEMA.strip().split(";"):
            cleaned = stmt.strip()
            if cleaned:
                conn.execute(text(cleaned))

    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with SessionLocal() as seed_session:
        _seed_base_catalog(seed_session)

    cache = InMemoryWeatherCache()
    state: dict[str, Any] = {
        "now": NOW_UTC,
        "forecast_calls": 0,
        "marine_calls": 0,
        "met_calls": 0,
        "handler": None,
        "met_handler": None,
        "cache": cache,
        "SessionLocal": SessionLocal,
    }

    def default_handler(request: httpx.Request) -> httpx.Response:
        if "marine-api" in str(request.url):
            state["marine_calls"] += 1
            return httpx.Response(200, json=_build_marine_item(NOW_UTC.date()))
        state["forecast_calls"] += 1
        lats = request.url.params.get("latitude", "").split(",")
        if len(lats) > 1:
            return httpx.Response(
                200,
                json=[_build_forecast_item(start_day=NOW_UTC.date()) for _ in lats],
            )
        return httpx.Response(200, json=_build_forecast_item(start_day=NOW_UTC.date()))

    def router_handler(request: httpx.Request) -> httpx.Response:
        fn = state["handler"] or default_handler
        return fn(request)

    def met_router(request: httpx.Request) -> httpx.Response:
        state["met_calls"] += 1
        if state["met_handler"] is not None:
            return state["met_handler"](request)
        raise httpx.ReadTimeout("met disabled", request=request)

    open_meteo = OpenMeteoClient(
        base_url="https://api.open-meteo.com/v1",
        marine_base_url="https://marine-api.open-meteo.com/v1",
        transport=httpx.MockTransport(router_handler),
    )
    met_norway = MetNorwayClient(
        user_agent="VoyageApp/1.0 (test@voyage.example)",
        transport=httpx.MockTransport(met_router),
    )
    service = WeatherService(
        open_meteo_client=open_meteo,
        cache=cache,
        met_norway_client=met_norway,
        now_fn=lambda: state["now"],
    )

    def override_get_db() -> Iterator[Session]:
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_weather_service] = lambda: service

    try:
        with TestClient(app) as client:
            state["client"] = client
            yield state
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_rainy_afternoon_flags_outdoor_only_and_returns_indoor_alternatives(weather_env):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
        )

    overrides = {
        (trip_date, 10): (10, 0.0, 1),
        (trip_date, 11): (10, 0.0, 1),
        (trip_date, 14): (75, 3.2, 63),
        (trip_date, 15): (75, 2.5, 63),
    }

    def handler(_req: httpx.Request) -> httpx.Response:
        weather_env["forecast_calls"] += 1
        return httpx.Response(
            200,
            json=_build_forecast_item(start_day=NOW_UTC.date(), hour_overrides=overrides),
        )

    weather_env["handler"] = handler
    res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert res.status_code == 200
    body = res.json()
    assert body["coverage"] == "forecast"
    assert body["provider"] == "open_meteo"
    assert len(body["days"]) == 1
    assert body["days"][0]["slots"]["afternoon"]["precip_prob_max_pct"] == 75

    by_name = {a["poi_name"]: a for a in body["item_assessments"]}
    assert by_name["Louvre Museum"]["is_flagged"] is False
    assert by_name["Jardin du Luxembourg"]["is_flagged"] is True
    assert by_name["Jardin du Luxembourg"]["risk_level"] == "high"
    # Remaining budget is 1200 - 1150 = 50 EUR, so Luxury Private Show (250 EUR) is excluded.
    alt_names = [a["name"] for a in by_name["Jardin du Luxembourg"]["indoor_alternatives"]]
    assert alt_names == ["Musee d'Orsay", "La Villette Science"]


def test_dry_day_fixture_leaves_outdoor_unflagged(weather_env):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
        )

    res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert res.status_code == 200
    body = res.json()
    assert all(not a["is_flagged"] for a in body["item_assessments"])
    assert body["days"][0]["day_score"] >= 0.8
    assert body["days"][0]["slots"]["morning"] is not None
    assert body["days"][0]["slots"]["afternoon"] is not None
    assert body["days"][0]["slots"]["evening"] is not None


def test_trip_beyond_16_day_horizon_makes_zero_http_calls_and_returns_historical(weather_env):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    future_start = date(2027, 3, 10)
    future_end = date(2027, 3, 12)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=future_start,
            end_date=future_end,
        )

    res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert res.status_code == 200
    body = res.json()
    assert weather_env["forecast_calls"] == 0
    assert weather_env["marine_calls"] == 0
    assert body["coverage"] == "historical"
    assert body["provider"] == "historical"
    assert body["forecast_available_from"] is not None
    assert all(d["source"] == "historical" and d["slots"] is None for d in body["days"])


def test_partial_forecast_trip_straddling_horizon(weather_env):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    # NOW_UTC is 2026-12-07 -> 16-day horizon ends 2026-12-22 inclusive.
    start_d = date(2026, 12, 21)
    end_d = date(2026, 12, 24)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=start_d,
            end_date=end_d,
        )

    res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert res.status_code == 200
    body = res.json()
    assert body["coverage"] == "partial_forecast"
    sources = [d["source"] for d in body["days"]]
    assert sources == ["forecast", "forecast", "historical", "historical"]


def test_provider_timeout_serves_stale_cache_with_original_timestamp(weather_env):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
        )

    # Populate cache first.
    first = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert first.status_code == 200
    original_fetched_at = first.json()["fetched_at"]

    # Advance clock by 4 hours (past 2h fresh TTL, within 24h stale TTL) & break Open-Meteo.
    weather_env["now"] = NOW_UTC + timedelta(hours=4)

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    weather_env["handler"] = timeout_handler
    second = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert second.status_code == 200
    body = second.json()
    assert body["is_stale"] is True
    assert body["fetched_at"] == original_fetched_at
    assert body["coverage"] == "forecast"


def test_provider_timeout_cold_cache_returns_200_unavailable_and_supports_met_fallback(
    weather_env, monkeypatch
):
    user_id = str(uuid4())
    trip_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
        )

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    weather_env["handler"] = timeout_handler
    res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert res.status_code == 200
    body = res.json()
    assert body["coverage"] == "unavailable"
    assert body["provider"] == "unavailable"
    assert body["provider_error"] is True
    assert body["days"][0]["avg_temp_c"] == 15.0  # historical climate fallback

    # Now enable MET Norway fallback and verify seamless recovery.
    monkeypatch.setattr(settings, "met_norway_user_agent", "VoyageApp/1.0 (test@voyage.example)")

    def met_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "properties": {
                    "timeseries": [
                        {
                            "time": f"{trip_date.isoformat()}T13:00:00Z",
                            "data": {
                                "instant": {
                                    "details": {
                                        "air_temperature": 11.0,
                                        "wind_speed": 3.0,
                                        "cloud_area_fraction": 20.0,
                                        "ultraviolet_index_clear_sky": 1.0,
                                    },
                                },
                                "next_1_hours": {
                                    "summary": {"symbol_code": "fair_day"},
                                    "details": {
                                        "precipitation_amount": 0.0,
                                        "probability_of_precipitation": 5.0,
                                    },
                                },
                            },
                        },
                    ],
                },
            },
        )

    weather_env["met_handler"] = met_handler
    met_res = weather_env["client"].get(
        f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(user_id)
    )
    assert met_res.status_code == 200
    met_body = met_res.json()
    assert met_body["provider"] == "met_norway"
    assert met_body["coverage"] == "forecast"


def test_beach_marine_and_ski_snow_crunching_plus_batched_preview(weather_env):
    user_id = str(uuid4())
    start_d = date(2026, 12, 10)
    end_d = date(2026, 12, 12)

    def batch_handler(request: httpx.Request) -> httpx.Response:
        if "marine-api" in str(request.url):
            weather_env["marine_calls"] += 1
            return httpx.Response(200, json=_build_marine_item(NOW_UTC.date()))
        weather_env["forecast_calls"] += 1
        lats = request.url.params.get("latitude", "").split(",")
        items = []
        for lat in lats:
            if lat.startswith("45.29"):
                items.append(
                    _build_forecast_item(
                        start_day=NOW_UTC.date(),
                        temp_c=-3.0,
                        snow_depth_m=0.80,
                        snowfall_cm=8.0,
                        daily_wmo_default=73,
                    ),
                )
            else:
                items.append(_build_forecast_item(start_day=NOW_UTC.date(), temp_c=25.0))
        return httpx.Response(200, json=items if len(items) > 1 else items[0])

    weather_env["handler"] = batch_handler
    res = weather_env["client"].post(
        "/api/v1/weather/trip-preview",
        headers=_auth_headers(user_id),
        json={
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "destination_ids": [SANTORINI_ID, VAL_THORENS_ID],
            "climate_preference": "no_preference",
            "travel_group": "couple",
            "children_count": 0,
        },
    )
    assert res.status_code == 200
    # 1 forecast batch call + 1 marine call (only Santorini is beach_seaside)
    assert weather_env["forecast_calls"] == 1
    assert weather_env["marine_calls"] == 1
    items_by_slug = {item["slug"]: item for item in res.json()["items"]}
    assert items_by_slug["santorini"]["marine"]["sea_surface_temp_c"] == 24.5
    assert items_by_slug["val-thorens"]["snow"]["snow_depth_cm"] == 80.0
    assert items_by_slug["val-thorens"]["weather_score"] > 0.7


def test_family_children_modifier_triggers_at_lower_rain_threshold(weather_env):
    user_id = str(uuid4())
    solo_trip_id = str(uuid4())
    family_trip_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=solo_trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
            travel_group="solo",
            children_count=0,
        )
        _insert_trip(
            s,
            trip_id=family_trip_id,
            user_id=user_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
            travel_group="family",
            children_count=2,
        )

    overrides = {(trip_date, 14): (50, 0.5, 61), (trip_date, 15): (50, 0.5, 61)}

    def handler(_req: httpx.Request) -> httpx.Response:
        weather_env["forecast_calls"] += 1
        return httpx.Response(
            200, json=_build_forecast_item(start_day=NOW_UTC.date(), hour_overrides=overrides)
        )

    weather_env["handler"] = handler
    solo_res = weather_env["client"].get(
        f"/api/v1/trips/{solo_trip_id}/weather", headers=_auth_headers(user_id)
    )
    family_res = weather_env["client"].get(
        f"/api/v1/trips/{family_trip_id}/weather", headers=_auth_headers(user_id)
    )

    assert solo_res.status_code == 200 and family_res.status_code == 200
    assert solo_res.json()["effective_rain_threshold_pct"] == 60
    assert family_res.json()["effective_rain_threshold_pct"] == 45

    solo_park = next(
        a for a in solo_res.json()["item_assessments"] if a["poi_name"] == "Jardin du Luxembourg"
    )
    family_park = next(
        a for a in family_res.json()["item_assessments"] if a["poi_name"] == "Jardin du Luxembourg"
    )
    assert solo_park["is_flagged"] is False
    assert family_park["is_flagged"] is True


def test_auth_isolation_conflict_and_refresh_rate_limit(weather_env):
    owner_id = str(uuid4())
    other_id = str(uuid4())
    trip_id = str(uuid4())
    draft_no_dest_id = str(uuid4())
    trip_date = date(2026, 12, 10)
    with weather_env["SessionLocal"]() as s:
        _insert_trip(
            s,
            trip_id=trip_id,
            user_id=owner_id,
            destination_id=PARIS_ID,
            start_date=trip_date,
            end_date=trip_date,
        )
        _insert_trip(
            s,
            trip_id=draft_no_dest_id,
            user_id=owner_id,
            destination_id=None,
            start_date=trip_date,
            end_date=trip_date,
            status_val="draft",
            with_items=False,
        )

    client = weather_env["client"]

    # Unauthenticated -> 401
    assert client.get(f"/api/v1/trips/{trip_id}/weather").status_code == 401
    assert (
        client.post(
            "/api/v1/weather/trip-preview",
            json={
                "start_date": "2026-12-10",
                "end_date": "2026-12-12",
                "category": "city_break_cultural",
            },
        ).status_code
        == 401
    )

    # Another user's trip -> 404
    assert (
        client.get(f"/api/v1/trips/{trip_id}/weather", headers=_auth_headers(other_id)).status_code
        == 404
    )

    # Trip without destination -> 409
    assert (
        client.get(
            f"/api/v1/trips/{draft_no_dest_id}/weather", headers=_auth_headers(owner_id)
        ).status_code
        == 409
    )

    # Past start_date on trip-preview -> 422 ErrorResponse
    past_res = client.post(
        "/api/v1/weather/trip-preview",
        headers=_auth_headers(owner_id),
        json={
            "start_date": "2026-12-01",
            "end_date": "2026-12-03",
            "category": "city_break_cultural",
        },
    )
    assert past_res.status_code == 422
    assert past_res.json()["error"] == "validation_error"

    # Refresh rate limit -> 429 on 11th request within 60s
    for _ in range(10):
        ok_res = client.get(
            f"/api/v1/trips/{trip_id}/weather?refresh=true",
            headers=_auth_headers(owner_id),
        )
        assert ok_res.status_code == 200
    limited_res = client.get(
        f"/api/v1/trips/{trip_id}/weather?refresh=true",
        headers=_auth_headers(owner_id),
    )
    assert limited_res.status_code == 429
    assert limited_res.json()["error"] == "rate_limited"
