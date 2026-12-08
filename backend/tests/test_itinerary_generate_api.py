"""Automated tests for VOY-23 itinerary generation endpoint and scoring service."""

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
from app.core.rate_limit import limiter
from app.main import app
from app.schemas.poi import POIItem
from app.schemas.profile import InterestScores
from app.schemas.trip import EffectiveTripPreferences
from app.services.itinerary_generation import (
    SCORER_VERSION,
    score_candidate_pois,
    select_diverse_fillers,
)
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_ID = "11111111-1111-4111-8111-111111111111"
ROME_ID = "33333333-3333-4333-8333-333333333333"

PARIS_MUSEUM_ID = "aaaa1111-1111-4111-8111-111111111111"
PARIS_CAFE_ID = "aaaa2222-2222-4222-8222-222222222222"
PARIS_PARK_ID = "aaaa3333-3333-4333-8333-333333333333"
PARIS_LANDMARK_ID = "aaaa4444-4444-4444-8444-444444444444"
PARIS_CLOSED_MUSEUM_ID = "aaaa5555-5555-4555-8555-555555555555"
PARIS_RESTAURANT_ID = "aaaa6666-6666-4666-8666-666666666666"

_SQLITE_SCHEMA = """
create table user_profiles (
    user_id text primary key,
    interest_scores text not null default '{}',
    profile_preferences text not null default '{}',
    onboarding_completed boolean not null default 0,
    is_admin boolean not null default 0,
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
    crowd_tolerance text,
    profile_revision integer not null default 0,
    completed_at text,
    place_tags text not null default '[]',
    place_tags_version integer,
    place_tags_updated_at text,
    destination_picks_completed_at text,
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

create table destination_ratings (
    user_id text not null references user_profiles (user_id) on delete cascade,
    destination_id text not null,
    answer text not null,
    stars integer,
    season text,
    top_rank integer,
    updated_at text not null default current_timestamp,
    primary key (user_id, destination_id)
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

create table points_of_interest (
    id text primary key,
    destination_id text,
    destination_slug text not null,
    source_id text not null,
    osm_type text,
    osm_id integer,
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
    rating real,
    review_count integer,
    popularity_score real,
    is_hidden_gem boolean not null default 0,
    wikidata_id text,
    wikipedia_url text,
    google_maps_url text,
    image_url text,
    image_attribution text,
    source text not null default 'openstreetmap_overpass',
    source_attribution text not null default 'Data © OpenStreetMap contributors (ODbL)',
    curated_estimates text not null default '{}',
    verification_status text not null default 'auto_validated'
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
    travel_group text,
    children_count integer not null default 0,
    budget_per_person_eur numeric not null check (budget_per_person_eur > 0),
    status text not null default 'draft' check (status in ('draft', 'saved', 'archived')),
    preference_overrides text not null default '{}',
    effective_preferences text not null default '{}',
    profile_revision integer,
    saved_at text,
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

create table itinerary_items (
    id text primary key,
    trip_id text not null references trips (id) on delete cascade,
    poi_id text not null references points_of_interest (id) on delete restrict,
    scheduled_date text not null,
    time_slot text not null check (time_slot in ('morning', 'afternoon', 'evening')),
    start_time text not null,
    end_time text not null,
    position integer not null check (position >= 1),
    opening_hours_status text not null default 'unknown',
    opening_hours_warning text,
    notes text,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp,
    check (end_time > start_time),
    unique (trip_id, scheduled_date, position)
);

create table trip_cost_estimates (
    trip_id text primary key references trips (id) on delete cascade,
    estimated_total_eur numeric not null check (estimated_total_eur >= 0),
    cost_breakdown text not null default '{}',
    warnings text not null default '[]',
    exclusions text not null default '[]',
    is_indicative integer not null default 1,
    calculated_at text not null default current_timestamp,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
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


def _create_trip_draft(
    client: TestClient,
    user_id: str,
    *,
    destination_id: str | None = PARIS_ID,
    start_date: str = "2026-07-06",
    end_date: str = "2026-07-07",
    total_budget_eur: float = 1500,
    traveler_count: int = 2,
    travel_pace: str | None = None,
) -> dict:
    headers = _auth_headers(user_id)
    profile_resp = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers(),
        },
    )
    assert profile_resp.status_code == 200

    payload: dict = {
        "start_date": start_date,
        "end_date": end_date,
        "total_budget_eur": total_budget_eur,
        "traveler_count": traveler_count,
    }
    if destination_id is not None:
        payload["destination_id"] = destination_id
    if travel_pace is not None:
        payload["preference_overrides"] = {"travel_pace": travel_pace}

    trip_resp = client.post("/api/v1/trips", headers=headers, json=payload)
    assert trip_resp.status_code == 201
    return trip_resp.json()


@pytest.fixture
def db_session_factory(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "trip_max_duration_days", 7)
    limiter.reset()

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

        conn.execute(
            text(
                """
                insert into destinations (
                    id, slug, city, country, primary_category,
                    latitude, longitude, timezone, description, active
                ) values
                (:paris_id, 'paris', 'Paris', 'France', 'city_break_cultural',
                 48.8566, 2.3522, 'Europe/Paris', 'City of Light', 1),
                (:rome_id, 'rome', 'Rome', 'Italy', 'city_break_cultural',
                 41.9028, 12.4964, 'Europe/Rome', 'Eternal City', 1)
                """,
            ),
            {"paris_id": PARIS_ID, "rome_id": ROME_ID},
        )
        conn.execute(
            text(
                """
                insert into destination_features (
                    destination_id, accommodation_economy_eur, accommodation_standard_eur,
                    accommodation_premium_eur, daily_food_eur, daily_local_transport_eur
                ) values
                (:paris_id, 80.0, 140.0, 250.0, 50.0, 12.0),
                (:rome_id, 70.0, 125.0, 220.0, 45.0, 10.0)
                """,
            ),
            {"paris_id": PARIS_ID, "rome_id": ROME_ID},
        )
        conn.execute(
            text(
                """
                insert into destination_poi_coverage (
                    destination_slug, destination_id, usable_poi_count, eligible_for_full_planning
                ) values
                ('paris', :paris_id, 6, 1),
                ('rome', :rome_id, 0, 1)
                """,
            ),
            {"paris_id": PARIS_ID, "rome_id": ROME_ID},
        )
        conn.execute(
            text(
                """
                insert into points_of_interest (
                    id, destination_id, destination_slug, source_id, osm_type, osm_id,
                    name, category, interest_tags, latitude, longitude,
                    admission_cost_eur, admission_fee_status, opening_hours,
                    visit_duration_minutes, indoor_outdoor, rating, review_count,
                    popularity_score, is_hidden_gem
                ) values
                (:museum, :paris_id, 'paris', 'node/1001', 'node', 1001,
                 'Louvre Museum', 'museum', :museum_tags, 48.8606, 2.3376,
                 22.0, 'known_amount', 'Mo-Su 09:00-18:00', 120, 'indoor', 4.8, 15000, 0.95, 0),
                (:cafe, :paris_id, 'paris', 'node/1002', 'node', 1002,
                 'Cafe de Flore', 'cafe', :cafe_tags, 48.8540, 2.3326,
                 null, 'unknown', 'Mo-Su 07:30-23:00', 45, 'mixed', 4.4, 3200, 0.78, 0),
                (:park, :paris_id, 'paris', 'way/1003', 'way', 1003,
                 'Jardin du Luxembourg', 'park', :park_tags, 48.8462, 2.3372,
                 0.0, 'free', null, 60, 'outdoor', 4.7, 9000, 0.85, 0),
                (:landmark, :paris_id, 'paris', 'way/1004', 'way', 1004,
                 'Hidden Courtyard Passage', 'landmark', :landmark_tags, 48.8660, 2.3410,
                 null, 'unknown', 'Mo-Su 08:00-21:00', 45, 'indoor', 4.6, 420, 0.40, 1),
                (:closed_museum, :paris_id, 'paris', 'way/1005', 'way', 1005,
                 'Closed Gallery', 'museum', :closed_tags, 48.8590, 2.3490,
                 12.0, 'known_amount', 'Mo-Tu off; We-Su 10:00-18:00', 90, 'indoor',
                 4.5, 500, 0.50, 0),
                (:restaurant, :paris_id, 'paris', 'gmaps/1006', null, null,
                 'Le Bistrot du Coin', 'restaurant', :restaurant_tags, 48.8555, 2.3450,
                 null, 'unknown', 'Mo-Su 12:00-22:30', 75, 'indoor', 4.5, 850, 0.65, 0)
                """,
            ),
            {
                "paris_id": PARIS_ID,
                "museum": PARIS_MUSEUM_ID,
                "museum_tags": json.dumps(["art_galleries", "history"]),
                "cafe": PARIS_CAFE_ID,
                "cafe_tags": json.dumps(["specialty_coffee", "bakery_dessert"]),
                "park": PARIS_PARK_ID,
                "park_tags": json.dumps(["parks_gardens"]),
                "landmark": PARIS_LANDMARK_ID,
                "landmark_tags": json.dumps(["history"]),
                "closed_museum": PARIS_CLOSED_MUSEUM_ID,
                "closed_tags": json.dumps(["modern_art"]),
                "restaurant": PARIS_RESTAURANT_ID,
                "restaurant_tags": json.dumps(["local_cuisine"]),
            },
        )

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def client(db_session_factory):
    def _override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_generate_itinerary_prioritizes_shortlist_excludes_deselected_and_estimates_cost(
    client: TestClient,
) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id, start_date="2026-07-06", end_date="2026-07-07")

    shortlist_resp = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={
            "items": [
                {"poi_id": PARIS_LANDMARK_ID, "selected_by_user": True, "pinned": True},
                {"poi_id": PARIS_PARK_ID, "selected_by_user": True, "pinned": False},
                {"poi_id": PARIS_CAFE_ID, "selected_by_user": False, "pinned": False},
            ]
        },
    )
    assert shortlist_resp.status_code == 200

    gen_resp = client.post(f"/api/v1/trips/{draft['id']}/generate", headers=headers)
    assert gen_resp.status_code == 200
    body = gen_resp.json()

    assert body["trip_id"] == draft["id"]
    assert body["destination_slug"] == "paris"
    assert body["timezone"] == "Europe/Paris"
    assert body["day_count"] == 2
    assert body["scorer_version"] == SCORER_VERSION
    assert len(body["days"]) == 2

    scheduled_items = [item for day in body["days"] for item in day["items"]]
    scheduled_ids = {item["poi_id"] for item in scheduled_items}
    assert PARIS_LANDMARK_ID in scheduled_ids
    assert PARIS_PARK_ID in scheduled_ids
    assert PARIS_CAFE_ID not in scheduled_ids

    for day in body["days"]:
        assert "2026-07-06" <= day["scheduled_date"] <= "2026-07-07"
        prev_end = ""
        for item in day["items"]:
            assert item["end_time"] > item["start_time"]
            assert item["start_time"] >= prev_end
            prev_end = item["end_time"]

    cost = body["cost_estimate"]
    assert cost["is_indicative"] is True
    assert float(cost["user_budget_eur"]) == 1500.0
    assert float(cost["estimated_total_eur"]) > 0.0
    assert "cost_breakdown" in cost
    assert "accommodation_eur" in cost["cost_breakdown"]


def test_generate_itinerary_without_fillers_schedules_only_shortlisted_places(
    client: TestClient,
) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id)

    client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_PARK_ID, "selected_by_user": True, "pinned": True}]},
    )

    gen_resp = client.post(
        f"/api/v1/trips/{draft['id']}/generate",
        headers=headers,
        json={"include_recommended_fillers": False},
    )
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    scheduled_ids = [item["poi_id"] for day in body["days"] for item in day["items"]]
    assert scheduled_ids == [PARIS_PARK_ID]


def test_generate_itinerary_supports_shortlist_override_on_saved_trip(
    client: TestClient,
) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id)

    save_resp = client.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": "2026-07-06",
                    "start_time": "09:30:00",
                    "end_time": "11:30:00",
                }
            ],
            "shortlist": [
                {"poi_id": PARIS_MUSEUM_ID, "selected_by_user": True, "pinned": True},
            ],
        },
    )
    assert save_resp.status_code == 200

    gen_resp = client.post(
        f"/api/v1/trips/{draft['id']}/generate",
        headers=headers,
        json={
            "include_recommended_fillers": False,
            "shortlist_override": [
                {"poi_id": PARIS_CAFE_ID, "selected_by_user": True, "pinned": True},
            ],
        },
    )
    assert gen_resp.status_code == 200
    scheduled_ids = [item["poi_id"] for day in gen_resp.json()["days"] for item in day["items"]]
    assert scheduled_ids == [PARIS_CAFE_ID]

    # DB shortlist on the saved trip remains untouched until the user saves.
    shortlist_resp = client.get(f"/api/v1/trips/{draft['id']}/shortlist", headers=headers)
    assert shortlist_resp.status_code == 200
    assert [item["poi_id"] for item in shortlist_resp.json()["items"]] == [PARIS_MUSEUM_ID]


def test_generate_itinerary_respects_travel_pace_windows(client: TestClient) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    relaxed = _create_trip_draft(client, user_id, travel_pace="relaxed")
    client.put(
        f"/api/v1/trips/{relaxed['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_PARK_ID, "selected_by_user": True, "pinned": True}]},
    )
    relaxed_resp = client.post(
        f"/api/v1/trips/{relaxed['id']}/generate",
        headers=headers,
        json={"include_recommended_fillers": False},
    )
    assert relaxed_resp.status_code == 200
    assert relaxed_resp.json()["days"][0]["items"][0]["start_time"] == "10:00:00"

    active = _create_trip_draft(client, user_id, travel_pace="active")
    client.put(
        f"/api/v1/trips/{active['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_PARK_ID, "selected_by_user": True, "pinned": True}]},
    )
    active_resp = client.post(
        f"/api/v1/trips/{active['id']}/generate",
        headers=headers,
        json={"include_recommended_fillers": False},
    )
    assert active_resp.status_code == 200
    assert active_resp.json()["days"][0]["items"][0]["start_time"] == "08:30:00"


def test_generate_itinerary_surfaces_infeasible_pinned_poi(client: TestClient) -> None:
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    # 2026-07-06 is Monday, 2026-07-07 is Tuesday; Closed Gallery is Mo-Tu off.
    draft = _create_trip_draft(client, user_id, start_date="2026-07-06", end_date="2026-07-07")

    client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={
            "items": [
                {"poi_id": PARIS_CLOSED_MUSEUM_ID, "selected_by_user": True, "pinned": True},
                {"poi_id": PARIS_MUSEUM_ID, "selected_by_user": True, "pinned": False},
            ]
        },
    )

    gen_resp = client.post(f"/api/v1/trips/{draft['id']}/generate", headers=headers)
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    assert len(body["infeasible_selections"]) == 1
    infeasible = body["infeasible_selections"][0]
    assert infeasible["poi_id"] == PARIS_CLOSED_MUSEUM_ID
    assert infeasible["reason_code"] == "closed_during_trip_dates"
    assert "closed on all trip dates" in infeasible["explanation"]
    assert any("could not be scheduled" in w for w in body["warnings"])


def test_generate_itinerary_auth_ownership_and_conflict_guards(
    client: TestClient,
    db_session_factory,
) -> None:
    owner_id = str(uuid4())
    other_id = str(uuid4())
    owner_headers = _auth_headers(owner_id)
    other_headers = _auth_headers(other_id)

    unauth_resp = client.post(f"/api/v1/trips/{uuid4()}/generate")
    assert unauth_resp.status_code == 401

    draft = _create_trip_draft(client, owner_id)
    other_resp = client.post(f"/api/v1/trips/{draft['id']}/generate", headers=other_headers)
    assert other_resp.status_code == 404

    no_dest = _create_trip_draft(client, owner_id, destination_id=None)
    no_dest_resp = client.post(f"/api/v1/trips/{no_dest['id']}/generate", headers=owner_headers)
    assert no_dest_resp.status_code == 409

    empty_dest = _create_trip_draft(client, owner_id, destination_id=ROME_ID)
    empty_dest_resp = client.post(
        f"/api/v1/trips/{empty_dest['id']}/generate",
        headers=owner_headers,
    )
    assert empty_dest_resp.status_code == 409

    with db_session_factory() as session:
        session.execute(
            text("update trips set status = 'archived' where id = :id"),
            {"id": draft["id"]},
        )
        session.commit()
    archived_resp = client.post(f"/api/v1/trips/{draft['id']}/generate", headers=owner_headers)
    assert archived_resp.status_code == 409


def test_score_candidate_pois_and_diverse_fillers() -> None:
    prefs = EffectiveTripPreferences(
        travel_pace="balanced",
        climate_preference="mild",
        crowd_tolerance="low",
        comfort_preference="standard",
        interest_scores=InterestScores(
            culture=0.9,
            nature=0.4,
            adventure=0.2,
            relaxation=0.5,
            gastronomy=0.3,
            nightlife=0.1,
            beach=0.1,
            winter_sports=0.0,
        ),
    )

    def _poi(
        poi_id: str,
        category: str,
        tags: list[str],
        *,
        popularity: float,
        hidden_gem: bool,
    ) -> POIItem:
        return POIItem(
            id=poi_id,
            destination_slug="paris",
            name=f"Place {poi_id}",
            category=category,
            interest_tags=tags,
            latitude=48.85,
            longitude=2.35,
            visit_duration_minutes=60,
            popularity_score=popularity,
            is_hidden_gem=hidden_gem,
            source="openstreetmap_overpass",
            source_attribution="Data © OpenStreetMap contributors (ODbL)",
        )

    gem_museum = _poi("1", "museum", ["art_galleries", "history"], popularity=0.35, hidden_gem=True)
    mainstream_museum = _poi("2", "museum", ["art_galleries"], popularity=0.95, hidden_gem=False)
    cafes = [
        _poi(f"c{i}", "cafe", ["specialty_coffee"], popularity=0.8, hidden_gem=False)
        for i in range(5)
    ]
    park = _poi("p1", "park", ["parks_gardens"], popularity=0.6, hidden_gem=False)

    scores = score_candidate_pois(
        [gem_museum, mainstream_museum, park, *cafes],
        prefs,
        user_place_tags=["art_galleries", "history"],
    )
    assert scores[gem_museum.id] > scores[mainstream_museum.id]
    assert 0.0 <= scores[park.id] <= 100.0

    fillers = select_diverse_fillers([gem_museum, mainstream_museum, park, *cafes], scores, limit=5)
    assert len(fillers) == 5
    # Category diversity cap (ceil(5 * 0.35) = 2) ensures cafes don't crowd out museums/parks.
    assert sum(1 for item in fillers if item.category == "cafe") <= 2


def test_fillers_always_include_sights_and_restaurants_for_every_day():
    def _poi(poi_id: str, category: str) -> POIItem:
        return POIItem(
            id=poi_id,
            destination_slug="dubai",
            name=f"Place {poi_id}",
            category=category,
            interest_tags=[],
            latitude=25.2,
            longitude=55.27,
            visit_duration_minutes=60,
            source="openstreetmap_overpass",
            source_attribution="Data © OpenStreetMap contributors (ODbL)",
        )

    bars = [_poi(f"bar{i}", "nightlife") for i in range(20)]
    cafes = [_poi(f"cafe{i}", "cafe") for i in range(20)]
    sights = [_poi(f"sight{i}", "landmark") for i in range(6)]
    restaurants = [_poi(f"food{i}", "restaurant") for i in range(6)]
    pool = [*bars, *cafes, *sights, *restaurants]
    # Bars and cafés score highest, so without a reservation they would fill every slot.
    scores = {poi.id: (90.0 if poi.category in {"nightlife", "cafe"} else 10.0) for poi in pool}

    plain = select_diverse_fillers(pool, scores, limit=10)
    assert not any(p.category == "landmark" for p in plain)

    fillers = select_diverse_fillers(pool, scores, limit=10, min_sightseeing=4, min_restaurants=4)
    assert len(fillers) == 10
    assert sum(p.category == "landmark" for p in fillers) == 4
    assert sum(p.category == "restaurant" for p in fillers) == 4
