"""API integration tests for POST /api/v1/trips/{trip_id}/generate (VOY-23)."""

from __future__ import annotations

import json
import time
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_DEST_ID = "11111111-1111-4111-8111-111111111111"
SPARSE_DEST_ID = "22222222-2222-4222-8222-222222222222"

_SQLITE_SCHEMA = """
create table user_profiles (
    user_id text primary key,
    interest_scores text not null default '{}',
    profile_preferences text not null default '{}',
    onboarding_completed boolean not null default 0,
    questionnaire_version integer,
    culture_score numeric,
    nature_score numeric,
    adventure_score numeric,
    relaxation_score numeric,
    gastronomy_score numeric,
    nightlife_score numeric,
    beach_score numeric,
    winter_sports_score numeric,
    travel_pace text,
    climate_preference text,
    comfort_preference text,
    preferred_environment text,
    crowd_tolerance text,
    planning_style text,
    profile_revision integer not null default 0,
    completed_at text,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table profile_answers (
    user_id text not null references user_profiles (user_id) on delete cascade,
    questionnaire_version integer not null,
    question_id text not null,
    option_id text not null,
    updated_at text not null default current_timestamp,
    primary key (user_id, questionnaire_version, question_id)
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
    culture_score real not null,
    nature_score real not null,
    adventure_score real not null,
    relaxation_score real not null,
    gastronomy_score real not null,
    nightlife_score real not null,
    beach_score real not null,
    winter_sports_score real not null,
    interest_category_scores text not null default '{}',
    indicative_daily_cost_eur real not null,
    accommodation_economy_eur real not null,
    accommodation_standard_eur real not null,
    accommodation_premium_eur real not null,
    daily_food_eur real not null,
    daily_local_transport_eur real not null,
    affordability_indicators text not null default '{}',
    crowding_index real not null
);

create table destination_monthly_climate (
    destination_id text not null references destinations (id) on delete cascade,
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
    admission_cost_eur numeric,
    admission_fee_status text not null default 'unknown',
    opening_hours text,
    website text,
    visit_duration_minutes integer not null,
    indoor_outdoor text not null default 'unknown',
    source text not null default 'openstreetmap_overpass',
    source_attribution text not null default 'Data © OpenStreetMap contributors (ODbL)',
    source_imported_at text not null default current_timestamp,
    source_tags text not null default '{}',
    curated_estimates text not null default '{}',
    verification_status text not null default 'auto_validated'
);

create table destination_poi_coverage (
    destination_slug text primary key,
    destination_id text,
    usable_poi_count integer not null default 0,
    eligible_for_full_planning integer not null default 0,
    category_counts text not null default '{}',
    manual_verification_status text not null default 'pending'
);

create table trips (
    id text primary key,
    user_id text not null,
    destination_id text references destinations (id) on delete restrict,
    start_date text not null,
    end_date text not null,
    trip_days integer not null check (trip_days >= 1),
    total_budget_eur numeric not null check (total_budget_eur > 0),
    traveler_count integer not null check (traveler_count >= 1),
    budget_per_person_eur numeric not null check (budget_per_person_eur > 0),
    status text not null default 'draft' check (status in ('draft', 'saved', 'archived')),
    preference_overrides text not null default '{}',
    effective_preferences text not null default '{}',
    profile_revision integer,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table trip_poi_selections (
    trip_id text not null references trips (id) on delete cascade,
    poi_id text not null references points_of_interest (id) on delete cascade,
    selected_by_user integer not null default 1,
    pinned integer not null default 0,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp,
    primary key (trip_id, poi_id),
    check (not pinned or selected_by_user)
);
"""


def _make_token(user_id: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": f"{user_id}@example.com",
            "user_metadata": {"first_name": "Tester"},
        },
        JWT_SECRET,
        algorithm="HS256",
    )


def _auth_headers(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user_id)}"}


def _complete_answers() -> dict[str, str]:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return {q.id: "A04" if q.kind == "interest" else "A02" for q in definition.questions}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        for statement in _SQLITE_SCHEMA.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                conn.execute(text(stmt))

    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    paris_pois = [
        (
            "aaaa1111-1111-4111-8111-111111111111",
            101,
            "Louvre Museum",
            "museum",
            48.8606,
            2.3376,
            120,
            "Mo-Su 09:00-18:00",
            22.0,
            "known_amount",
        ),
        (
            "aaaa2222-2222-4222-8222-222222222222",
            102,
            "Orsay Museum",
            "museum",
            48.8600,
            2.3266,
            90,
            None,
            16.0,
            "known_amount",
        ),
        (
            "aaaa3333-3333-4333-8333-333333333333",
            103,
            "Jardin des Tuileries",
            "park",
            48.8635,
            2.3275,
            60,
            "Mo-Su 07:30-21:00",
            0.0,
            "free",
        ),
        (
            "aaaa4444-4444-4444-8444-444444444444",
            104,
            "Bistro Seine",
            "restaurant",
            48.8570,
            2.3410,
            75,
            "Mo-Su 12:00-22:30",
            None,
            "unknown",
        ),
        (
            "aaaa5555-5555-4555-8555-555555555555",
            105,
            "Sunday-Only Market",
            "landmark",
            48.8550,
            2.3450,
            60,
            "Su 10:00-12:00",
            0.0,
            "free",
        ),
    ]

    sparse_pois = [
        (
            "bbbb1111-1111-4111-8111-111111111111",
            201,
            "Bled Castle",
            "landmark",
            46.3692,
            14.1006,
            90,
            "Mo-Su 09:00-18:00",
            17.0,
            "known_amount",
        ),
        (
            "bbbb2222-2222-4222-8222-222222222222",
            202,
            "Lake Bled Walk",
            "park",
            46.3636,
            14.0938,
            60,
            "24/7",
            0.0,
            "free",
        ),
    ]

    with session_factory() as session:
        for dest_id, slug, city, country, tz, eligible, poi_cnt in [
            (PARIS_DEST_ID, "paris", "Paris", "France", "Europe/Paris", 1, len(paris_pois)),
            (SPARSE_DEST_ID, "bled", "Bled", "Slovenia", "Europe/Ljubljana", 1, len(sparse_pois)),
        ]:
            session.execute(
                text(
                    """
                    insert into destinations (
                        id, slug, city, country, primary_category, latitude, longitude,
                        timezone, description, supported_categories, active
                    ) values (
                        :id, :slug, :city, :country, 'city_break_cultural',
                        48.85, 2.35, :tz, 'Desc', '["museum","park"]', 1
                    )
                    """
                ),
                {"id": dest_id, "slug": slug, "city": city, "country": country, "tz": tz},
            )
            session.execute(
                text(
                    """
                    insert into destination_features (
                        destination_id, culture_score, nature_score, adventure_score,
                        relaxation_score, gastronomy_score, nightlife_score, beach_score,
                        winter_sports_score, indicative_daily_cost_eur,
                        accommodation_economy_eur, accommodation_standard_eur,
                        accommodation_premium_eur, daily_food_eur, daily_local_transport_eur,
                        crowding_index
                    ) values (
                        :id, 0.9, 0.5, 0.4, 0.6, 0.85, 0.6, 0.0, 0.0,
                        180.0, 90.0, 150.0, 280.0, 50.0, 12.0, 0.7
                    )
                    """
                ),
                {"id": dest_id},
            )
            session.execute(
                text(
                    """
                    insert into destination_poi_coverage (
                        destination_slug, destination_id, usable_poi_count,
                        eligible_for_full_planning, category_counts, manual_verification_status
                    ) values (:slug, :id, :cnt, :elig, '{"museum": 2, "park": 1}', 'verified')
                    """
                ),
                {"slug": slug, "id": dest_id, "cnt": poi_cnt, "elig": eligible},
            )

        for dest_id, slug, rows in [
            (PARIS_DEST_ID, "paris", paris_pois),
            (SPARSE_DEST_ID, "bled", sparse_pois),
        ]:
            for pid, osm_id, name, cat, lat, lon, dur, oh, cost, fee_status in rows:
                session.execute(
                    text(
                        """
                        insert into points_of_interest (
                            id, destination_id, destination_slug, osm_type, osm_id, name,
                            category, interest_tags, latitude, longitude, description,
                            admission_cost_eur, admission_fee_status, opening_hours,
                            website, visit_duration_minutes, indoor_outdoor, verification_status
                        ) values (
                            :id, :dest_id, :slug, 'way', :osm_id, :name, :cat, :tags,
                            :lat, :lon, 'Desc', :cost, :fee_status, :oh,
                            'https://example.org', :dur, 'indoor', 'auto_validated'
                        )
                        """
                    ),
                    {
                        "id": pid,
                        "dest_id": dest_id,
                        "slug": slug,
                        "osm_id": osm_id,
                        "name": name,
                        "cat": cat,
                        "tags": json.dumps([cat]),
                        "lat": lat,
                        "lon": lon,
                        "cost": cost,
                        "fee_status": fee_status,
                        "oh": oh,
                        "dur": dur,
                    },
                )
        session.commit()

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _create_onboarded_user_and_trip(
    client: TestClient,
    *,
    start_date: str,
    end_date: str,
    destination_id: str | None = PARIS_DEST_ID,
) -> tuple[dict[str, str], str]:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    assert (
        client.put(
            "/api/v1/profile",
            headers=headers,
            json={"questionnaire_version": 1, "answers": _complete_answers()},
        ).status_code
        == 200
    )
    payload: dict[str, object] = {
        "start_date": start_date,
        "end_date": end_date,
        "total_budget_eur": 1000.0,
        "traveler_count": 2,
    }
    if destination_id is not None:
        payload["destination_id"] = destination_id
    draft = client.post("/api/v1/trips", headers=headers, json=payload)
    assert draft.status_code == 201
    return headers, draft.json()["id"]


def test_generate_endpoint_auth_ownership_and_missing_destination(env: TestClient) -> None:
    unauth = env.post(f"/api/v1/trips/{uuid4()}/generate")
    assert unauth.status_code == 401

    headers, no_dest_trip = _create_onboarded_user_and_trip(
        env,
        start_date="2026-07-06",
        end_date="2026-07-06",
        destination_id=None,
    )
    conflict = env.post(f"/api/v1/trips/{no_dest_trip}/generate", headers=headers)
    assert conflict.status_code == 409

    other_user_res = env.post(
        f"/api/v1/trips/{no_dest_trip}/generate",
        headers=_auth_headers(str(uuid4())),
    )
    assert other_user_res.status_code == 404


def test_generate_short_one_day_trip_prioritizes_pinned_poi(env: TestClient) -> None:
    headers, trip_id = _create_onboarded_user_and_trip(
        env,
        start_date="2026-07-06",
        end_date="2026-07-06",
    )
    put_shortlist = env.put(
        f"/api/v1/trips/{trip_id}/shortlist",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": "aaaa1111-1111-4111-8111-111111111111",
                    "selected_by_user": True,
                    "pinned": True,
                }
            ]
        },
    )
    assert put_shortlist.status_code == 200

    res = env.post(f"/api/v1/trips/{trip_id}/generate", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["destination_slug"] == "paris"
    assert body["day_count"] == 1
    assert len(body["days"]) == 1

    day_items = body["days"][0]["items"]
    assert day_items
    assert any(
        item["poi_id"] == "aaaa1111-1111-4111-8111-111111111111" and item["pinned"]
        for item in day_items
    )


def test_generate_multiday_trip_flags_infeasible_pin_and_unconfirmed_hours(
    env: TestClient,
) -> None:
    # 2026-07-06..2026-07-08 is Monday..Wednesday, so Sunday-Only Market cannot fit.
    headers, trip_id = _create_onboarded_user_and_trip(
        env,
        start_date="2026-07-06",
        end_date="2026-07-08",
    )
    env.put(
        f"/api/v1/trips/{trip_id}/shortlist",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": "aaaa5555-5555-4555-8555-555555555555",
                    "selected_by_user": True,
                    "pinned": True,
                },
                {
                    "poi_id": "aaaa2222-2222-4222-8222-222222222222",
                    "selected_by_user": True,
                    "pinned": False,
                },
            ]
        },
    )

    res = env.post(f"/api/v1/trips/{trip_id}/generate", headers=headers, json={})
    assert res.status_code == 200
    body = res.json()
    assert body["day_count"] == 3
    assert len(body["days"]) == 3

    scheduled_ids = [item["poi_id"] for day in body["days"] for item in day["items"]]
    assert len(scheduled_ids) == len(set(scheduled_ids))
    assert "aaaa2222-2222-4222-8222-222222222222" in scheduled_ids
    assert "aaaa5555-5555-4555-8555-555555555555" not in scheduled_ids

    infeasible = body["infeasible_selections"]
    assert len(infeasible) == 1
    assert infeasible[0]["poi_id"] == "aaaa5555-5555-4555-8555-555555555555"
    assert infeasible[0]["reason_code"] == "closed_during_trip_dates"
    assert any("unconfirmed opening hours" in warning for warning in body["warnings"])


def test_generate_sparse_trip_never_invents_attractions_and_leaves_free_time(
    env: TestClient,
) -> None:
    headers, trip_id = _create_onboarded_user_and_trip(
        env,
        start_date="2026-07-06",
        end_date="2026-07-08",
        destination_id=SPARSE_DEST_ID,
    )

    res = env.post(f"/api/v1/trips/{trip_id}/generate", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["day_count"] == 3

    all_items = [item for day in body["days"] for item in day["items"]]
    assert len(all_items) == 2
    assert {item["poi_id"] for item in all_items} == {
        "bbbb1111-1111-4111-8111-111111111111",
        "bbbb2222-2222-4222-8222-222222222222",
    }
    assert any(len(day["items"]) == 0 and day["free_minutes"] > 0 for day in body["days"])


def test_openapi_documents_trip_generate_endpoint() -> None:
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/trips/{trip_id}/generate" in response.json()["paths"]
