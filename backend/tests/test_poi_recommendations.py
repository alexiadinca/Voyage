"""Unit and API tests for VOY-21 personalized POI scoring and Top 15 diversity ranking."""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import date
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
from app.schemas.destination import MonthlyClimateRecord
from app.schemas.poi import POICategory, POIItem
from app.schemas.profile import InterestScores
from app.services.poi_recommender import (
    SCORING_WEIGHTS,
    WEIGHT_BUDGET,
    WEIGHT_DATA_QUALITY,
    WEIGHT_INTEREST,
    WEIGHT_SEASON,
    rank_destination_pois,
)
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_DEST_ID = "11111111-1111-4111-8111-111111111111"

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
"""


def _make_poi(
    poi_id: str,
    *,
    name: str,
    category: POICategory,
    interest_tags: list[str] | None = None,
    admission_cost_eur: float | None = None,
    admission_fee_status: str = "unknown",
    opening_hours: str | None = "Mo-Su 09:00-18:00",
    website: str | None = "https://example.org",
    description: str | None = "Notable attraction.",
    indoor_outdoor: str = "indoor",
    verification_status: str = "auto_validated",
    visit_duration_minutes: int = 90,
) -> POIItem:
    return POIItem(
        id=poi_id,
        destination_slug="paris",
        osm_type="way",
        osm_id=abs(hash(poi_id)) % 100000 + 1,
        name=name,
        category=category,
        interest_tags=interest_tags or [category],
        latitude=48.8566,
        longitude=2.3522,
        description=description,
        admission_cost_eur=admission_cost_eur,
        admission_fee_status=admission_fee_status,  # type: ignore[arg-type]
        opening_hours=opening_hours,
        website=website,
        visit_duration_minutes=visit_duration_minutes,
        indoor_outdoor=indoor_outdoor,  # type: ignore[arg-type]
        source="openstreetmap_overpass",
        source_attribution="Data © OpenStreetMap contributors (ODbL)",
        verification_status=verification_status,  # type: ignore[arg-type]
        curated_estimates={},
    )


def _culture_interests() -> InterestScores:
    return InterestScores(
        culture=0.95,
        nature=0.2,
        adventure=0.15,
        relaxation=0.5,
        gastronomy=0.9,
        nightlife=0.4,
        beach=0.1,
        winter_sports=0.0,
    )


def _nature_interests() -> InterestScores:
    return InterestScores(
        culture=0.15,
        nature=0.95,
        adventure=0.9,
        relaxation=0.6,
        gastronomy=0.35,
        nightlife=0.1,
        beach=0.3,
        winter_sports=0.7,
    )


def test_weights_sum_to_one_and_scoring_is_normalized_and_reproducible() -> None:
    assert SCORING_WEIGHTS == {
        "interest": 0.50,
        "budget": 0.20,
        "season": 0.15,
        "data_quality": 0.15,
    }
    assert pytest.approx(1.0) == (
        WEIGHT_INTEREST + WEIGHT_BUDGET + WEIGHT_SEASON + WEIGHT_DATA_QUALITY
    )

    pois = [
        _make_poi(
            "p1",
            name="Louvre Museum",
            category="museum",
            interest_tags=["art", "culture", "history"],
            admission_cost_eur=22.0,
            admission_fee_status="known_amount",
            verification_status="manually_verified",
        ),
        _make_poi(
            "p2",
            name="Bistro Paul",
            category="restaurant",
            interest_tags=["food", "gastronomy"],
            admission_cost_eur=None,
            admission_fee_status="unknown",
        ),
        _make_poi(
            "p3",
            name="Parc Monceau",
            category="park",
            interest_tags=["park", "nature"],
            admission_cost_eur=0.0,
            admission_fee_status="free",
            indoor_outdoor="outdoor",
        ),
    ]

    first = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
        comfort_preference="standard",
        start_date=date(2026, 7, 10),
        end_date=date(2026, 7, 12),
    )
    second = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
        comfort_preference="standard",
        start_date=date(2026, 7, 10),
        end_date=date(2026, 7, 12),
    )

    assert [item.poi_id for item in first.items] == [item.poi_id for item in second.items]
    assert [item.recommendation_score for item in first.items] == [
        item.recommendation_score for item in second.items
    ]
    for item in first.items:
        assert 0.0 <= item.recommendation_score <= 100.0
        expected = round(
            WEIGHT_INTEREST * item.score_breakdown.interest_score
            + WEIGHT_BUDGET * item.score_breakdown.budget_score
            + WEIGHT_SEASON * item.score_breakdown.season_score
            + WEIGHT_DATA_QUALITY * item.score_breakdown.data_quality_score,
            2,
        )
        assert item.recommendation_score == pytest.approx(expected, abs=0.02)


def test_distinct_profiles_produce_distinct_rankings() -> None:
    pois = [
        _make_poi(
            "museum-1",
            name="Art Museum",
            category="museum",
            interest_tags=["art", "culture"],
            admission_cost_eur=10.0,
            admission_fee_status="known_amount",
        ),
        _make_poi(
            "adventure-1",
            name="Alpine Trail & Climb",
            category="adventure",
            interest_tags=["hiking", "climbing", "adventure"],
            admission_cost_eur=10.0,
            admission_fee_status="known_amount",
            indoor_outdoor="outdoor",
        ),
    ]

    culture_ranked = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
    )
    nature_ranked = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_nature_interests(),
    )

    assert culture_ranked.items[0].poi_id == "museum-1"
    assert nature_ranked.items[0].poi_id == "adventure-1"


def test_budget_season_and_data_quality_affect_scores_as_expected() -> None:
    rainy_winter = [
        MonthlyClimateRecord(month=11, avg_temp_c=5.5, avg_precipitation_mm=110.0, rainy_days=16.0),
    ]
    pois = [
        _make_poi(
            "free-verified-indoor",
            name="City Heritage Hall",
            category="museum",
            interest_tags=["culture"],
            admission_cost_eur=0.0,
            admission_fee_status="free",
            indoor_outdoor="indoor",
            verification_status="manually_verified",
        ),
        _make_poi(
            "expensive-sparse-outdoor",
            name="Luxury Rooftop",
            category="museum",
            interest_tags=["culture"],
            admission_cost_eur=120.0,
            admission_fee_status="known_amount",
            opening_hours=None,
            website=None,
            description=None,
            indoor_outdoor="outdoor",
            verification_status="unverified",
        ),
    ]

    ranked = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
        comfort_preference="economy",
        budget_per_person_eur=200.0,
        trip_days=4,
        start_date=date(2026, 11, 5),
        end_date=date(2026, 11, 8),
        monthly_climate=rainy_winter,
    )

    top, bottom = ranked.items
    assert top.poi_id == "free-verified-indoor"
    assert top.score_breakdown.budget_score == 100.0
    assert top.score_breakdown.season_score > bottom.score_breakdown.season_score
    assert top.score_breakdown.data_quality_score > bottom.score_breakdown.data_quality_score
    assert "Free entry" in top.recommendation_reasons


def test_top_15_diversity_caps_dominant_category_when_multiple_categories_fit() -> None:
    pois: list[POIItem] = []
    for i in range(18):
        pois.append(
            _make_poi(
                f"museum-{i}",
                name=f"Museum {i}",
                category="museum",
                interest_tags=["culture", "art"],
                admission_cost_eur=0.0,
                admission_fee_status="free",
                verification_status="manually_verified",
            )
        )
    for cat, tags in [
        ("landmark", ["culture", "history"]),
        ("restaurant", ["gastronomy", "food"]),
        ("park", ["nature", "relaxation"]),
        ("cafe", ["gastronomy"]),
    ]:
        for j in range(4):
            pois.append(
                _make_poi(
                    f"{cat}-{j}",
                    name=f"{cat.title()} {j}",
                    category=cat,  # type: ignore[arg-type]
                    interest_tags=tags,
                    admission_cost_eur=0.0,
                    admission_fee_status="free",
                )
            )

    ranked = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
        top_n=15,
    )

    assert ranked.top_count == 15
    assert len(ranked.top_recommendations) == 15
    counts = Counter(item.category for item in ranked.top_recommendations)
    assert counts["museum"] <= 4
    assert len(counts) >= 4
    assert [item.top_rank for item in ranked.top_recommendations] == list(range(1, 16))
    assert sum(1 for item in ranked.items if item.is_top_recommendation) == 15


def test_top_n_still_fills_when_only_one_category_exists() -> None:
    pois = [
        _make_poi(f"m-{i}", name=f"Museum {i}", category="museum", interest_tags=["culture"])
        for i in range(16)
    ]
    ranked = rank_destination_pois(
        pois,
        destination_slug="paris",
        interests=_culture_interests(),
        top_n=15,
    )
    assert ranked.top_count == 15
    assert len(ranked.top_recommendations) == 15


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


def _complete_answers(interest_opt: str = "A05", pref_opt: str = "A02") -> dict[str, str]:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return {q.id: interest_opt if q.kind == "interest" else pref_opt for q in definition.questions}


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch):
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

    with session_factory() as session:
        session.execute(
            text(
                """
                insert into destinations (
                    id, slug, city, country, primary_category, latitude, longitude,
                    timezone, description, supported_categories, active
                ) values (
                    :id, 'paris', 'Paris', 'France', 'city_break_cultural',
                    48.8566, 2.3522, 'Europe/Paris', 'City of Light',
                    '["museum","landmark","park","restaurant"]', 1
                )
                """
            ),
            {"id": PARIS_DEST_ID},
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
                    :id, 0.98, 0.35, 0.3, 0.55, 0.92, 0.8, 0.0, 0.0,
                    237.0, 95.0, 165.0, 320.0, 58.0, 14.0, 0.88
                )
                """
            ),
            {"id": PARIS_DEST_ID},
        )
        for month in range(1, 13):
            session.execute(
                text(
                    """
                    insert into destination_monthly_climate (
                        destination_id, month, avg_temp_c, avg_precipitation_mm, rainy_days
                    ) values (:id, :month, :temp, :precip, :rainy)
                    """
                ),
                {
                    "id": PARIS_DEST_ID,
                    "month": month,
                    "temp": 22.0 if month in (6, 7, 8) else 10.0,
                    "precip": 45.0 if month in (6, 7, 8) else 85.0,
                    "rainy": 6.0 if month in (6, 7, 8) else 13.0,
                },
            )

        sample_pois = [
            (
                "aaaa1111-1111-4111-8111-111111111111",
                101,
                "Louvre",
                "museum",
                22.0,
                "known_amount",
            ),
            (
                "aaaa2222-2222-4222-8222-222222222222",
                102,
                "Eiffel",
                "landmark",
                29.0,
                "known_amount",
            ),
            ("aaaa3333-3333-4333-8333-333333333333", 103, "Tuileries", "park", 0.0, "free"),
            (
                "aaaa4444-4444-4444-8444-444444444444",
                104,
                "Le Comptoir",
                "restaurant",
                None,
                "unknown",
            ),
        ]
        for pid, osm_id, name, cat, cost, fee_status in sample_pois:
            session.execute(
                text(
                    """
                    insert into points_of_interest (
                        id, destination_id, destination_slug, osm_type, osm_id, name,
                        category, interest_tags, latitude, longitude, description,
                        admission_cost_eur, admission_fee_status, opening_hours,
                        website, visit_duration_minutes, indoor_outdoor, verification_status
                    ) values (
                        :id, :dest_id, 'paris', 'way', :osm_id, :name, :cat, :tags,
                        48.8566, 2.3522, 'Desc', :cost, :fee_status, 'Mo-Su 09:00-18:00',
                        'https://example.org', 90, 'indoor', 'auto_validated'
                    )
                    """
                ),
                {
                    "id": pid,
                    "dest_id": PARIS_DEST_ID,
                    "osm_id": osm_id,
                    "name": name,
                    "cat": cat,
                    "tags": json.dumps([cat]),
                    "cost": cost,
                    "fee_status": fee_status,
                },
            )
        session.execute(
            text(
                """
                insert into destination_poi_coverage (
                    destination_slug, destination_id, usable_poi_count,
                    eligible_for_full_planning, category_counts, manual_verification_status
                ) values (
                    'paris', :id, 4, 1,
                    '{"museum": 1, "landmark": 1, "park": 1, "restaurant": 1}', 'verified'
                )
                """
            ),
            {"id": PARIS_DEST_ID},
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


def test_poi_recommendations_endpoint_auth_and_error_states(api_client: TestClient) -> None:
    unauth = api_client.post("/api/v1/recommendations/pois", json={"destination_slug": "paris"})
    assert unauth.status_code == 401

    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    incomplete = api_client.post(
        "/api/v1/recommendations/pois",
        headers=headers,
        json={"destination_slug": "paris"},
    )
    assert incomplete.status_code == 409

    put_profile = api_client.put(
        "/api/v1/profile",
        headers=headers,
        json={"questionnaire_version": 1, "answers": _complete_answers()},
    )
    assert put_profile.status_code == 200

    unknown_dest = api_client.post(
        "/api/v1/recommendations/pois",
        headers=headers,
        json={"destination_slug": "atlantis"},
    )
    assert unknown_dest.status_code == 404

    draft_no_dest = api_client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-03",
            "total_budget_eur": 900.0,
            "traveler_count": 2,
        },
    )
    assert draft_no_dest.status_code == 201
    trip_id = draft_no_dest.json()["id"]

    no_dest = api_client.post(
        "/api/v1/recommendations/pois",
        headers=headers,
        json={"trip_id": trip_id},
    )
    assert no_dest.status_code == 409

    other_user_trip = api_client.post(
        "/api/v1/recommendations/pois",
        headers=_auth_headers(str(uuid4())),
        json={"trip_id": trip_id},
    )
    assert other_user_trip.status_code == 404


def test_poi_recommendations_endpoint_ranks_by_slug_and_by_trip(api_client: TestClient) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    api_client.put(
        "/api/v1/profile",
        headers=headers,
        json={"questionnaire_version": 1, "answers": _complete_answers()},
    )

    by_slug = api_client.post(
        "/api/v1/recommendations/pois",
        headers=headers,
        json={"destination_slug": "paris", "top_n": 3},
    )
    assert by_slug.status_code == 200
    body = by_slug.json()
    assert body["destination_slug"] == "paris"
    assert body["total_evaluated"] == 4
    assert body["top_count"] == 3
    assert len(body["top_recommendations"]) == 3
    assert body["weights"] == SCORING_WEIGHTS

    draft = api_client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-10",
            "end_date": "2026-07-12",
            "total_budget_eur": 1200.0,
            "traveler_count": 2,
            "destination_id": PARIS_DEST_ID,
        },
    )
    assert draft.status_code == 201
    trip_id = draft.json()["id"]

    by_trip = api_client.post(
        "/api/v1/recommendations/pois",
        headers=headers,
        json={"trip_id": trip_id, "top_n": 2},
    )
    assert by_trip.status_code == 200
    trip_body = by_trip.json()
    assert trip_body["trip_id"] == trip_id
    assert trip_body["top_count"] == 2
    assert len(trip_body["items"]) == 4


def test_openapi_documents_poi_recommendations_endpoint() -> None:
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/recommendations/pois" in response.json()["paths"]
