"""Automated tests for VOY-34 / VOY-112 owner-scoped trip list endpoint."""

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

PARIS_ID = "11111111-1111-4111-8111-111111111111"
ROME_ID = "33333333-3333-4333-8333-333333333333"

PARIS_MUSEUM_ID = "aaaa1111-1111-4111-8111-111111111111"
PARIS_PARK_ID = "aaaa3333-3333-4333-8333-333333333333"
ROME_POI_ID = "bbbb1111-1111-4111-8111-111111111111"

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
    indoor_outdoor text not null default 'unknown'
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
    updated_at text not null default current_timestamp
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


def _seed_profile(client: TestClient, user_id: str) -> None:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    answers = {q.id: "A04" if q.kind == "interest" else "A02" for q in definition.questions}
    resp = client.put(
        "/api/v1/profile",
        headers=_auth_headers(user_id),
        json={"questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION, "answers": answers},
    )
    assert resp.status_code == 200


@pytest.fixture
def db_session_factory(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "trip_max_duration_days", 7)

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
                ('paris', :paris_id, 21194, 1),
                ('rome', :rome_id, 8500, 1)
                """,
            ),
            {"paris_id": PARIS_ID, "rome_id": ROME_ID},
        )
        conn.execute(
            text(
                """
                insert into points_of_interest (
                    id, destination_id, destination_slug, osm_type, osm_id,
                    name, category, latitude, longitude, admission_cost_eur,
                    admission_fee_status, visit_duration_minutes
                ) values
                (:paris_museum, :paris_id, 'paris', 'node', 1001,
                 'Louvre Museum', 'museum', 48.8606, 2.3376, 22.0, 'known_amount', 120),
                (:paris_park, :paris_id, 'paris', 'way', 1003,
                 'Canal Saint-Martin Walk', 'park', 48.8712, 2.3661, 0.0, 'free', 60),
                (:rome_poi, :rome_id, 'rome', 'node', 2001,
                 'Colosseum', 'landmark', 41.8902, 12.4922, 18.0, 'known_amount', 90)
                """,
            ),
            {
                "paris_museum": PARIS_MUSEUM_ID,
                "paris_park": PARIS_PARK_ID,
                "rome_poi": ROME_POI_ID,
                "paris_id": PARIS_ID,
                "rome_id": ROME_ID,
            },
        )

    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.fixture
def client(db_session_factory):
    return TestClient(app)


def test_list_trips_requires_authentication(client):
    assert client.get("/api/v1/trips").status_code == 401


def test_list_trips_returns_empty_history_for_new_user(client):
    user_id = str(uuid4())
    resp = client.get("/api/v1/trips", headers=_auth_headers(user_id))
    assert resp.status_code == 200
    assert resp.json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }


def test_list_trips_filters_orders_paginates_and_reopens(client, db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    _seed_profile(client, user_id)

    # Create two saved trips, one draft, and one archived trip.
    paris_draft = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-03",
            "total_budget_eur": 1500,
            "traveler_count": 2,
            "destination_id": PARIS_ID,
        },
    ).json()
    paris_saved = client.post(
        f"/api/v1/trips/{paris_draft['id']}/save",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "09:00:00",
                    "end_time": "11:00:00",
                },
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": "2026-07-02",
                    "start_time": "14:00:00",
                    "end_time": "15:00:00",
                },
            ],
        },
    ).json()

    rome_draft = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-09-10",
            "end_date": "2026-09-11",
            "total_budget_eur": 900,
            "traveler_count": 1,
            "destination_id": ROME_ID,
        },
    ).json()
    rome_saved = client.post(
        f"/api/v1/trips/{rome_draft['id']}/save",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": ROME_POI_ID,
                    "scheduled_date": "2026-09-10",
                    "start_time": "10:00:00",
                    "end_time": "11:30:00",
                },
            ],
        },
    ).json()

    open_draft = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-10-01",
            "end_date": "2026-10-02",
            "total_budget_eur": 600,
            "traveler_count": 2,
        },
    ).json()

    archived_trip = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-11-01",
            "end_date": "2026-11-02",
            "total_budget_eur": 500,
            "traveler_count": 1,
            "destination_id": ROME_ID,
        },
    ).json()

    # Make saved_at timestamps deterministic (Rome saved more recently than Paris).
    with db_session_factory() as session:
        session.execute(
            text("update trips set saved_at = '2026-12-01T10:00:00+00:00' where id = :tid"),
            {"tid": paris_saved["id"]},
        )
        session.execute(
            text("update trips set saved_at = '2026-12-02T10:00:00+00:00' where id = :tid"),
            {"tid": rome_saved["id"]},
        )
        session.execute(
            text("update trips set status = 'archived' where id = :tid"),
            {"tid": archived_trip["id"]},
        )
        session.commit()

    # Default GET /api/v1/trips returns only saved trips, newest saved first.
    saved_list_resp = client.get("/api/v1/trips", headers=headers)
    assert saved_list_resp.status_code == 200
    saved_list = saved_list_resp.json()
    assert saved_list["total"] == 2
    assert saved_list["limit"] == 20
    assert saved_list["offset"] == 0
    assert [item["id"] for item in saved_list["items"]] == [rome_saved["id"], paris_saved["id"]]

    rome_entry, paris_entry = saved_list["items"]
    assert rome_entry["destination"] == "Rome"
    assert rome_entry["destination_slug"] == "rome"
    assert rome_entry["country"] == "Italy"
    assert rome_entry["day_count"] == 2
    assert rome_entry["stop_count"] == 1
    assert rome_entry["estimated_total_eur"] == rome_saved["cost_estimate"]["estimated_total_eur"]

    assert paris_entry["destination"] == "Paris"
    assert paris_entry["day_count"] == 3
    assert paris_entry["stop_count"] == 2

    # Selecting an entry opens its latest saved details.
    reopened = client.get(f"/api/v1/trips/{paris_entry['id']}/itinerary", headers=headers)
    assert reopened.status_code == 200
    assert reopened.json()["id"] == paris_saved["id"]
    assert len(reopened.json()["itinerary_items"]) == 2

    # Status filters.
    drafts = client.get("/api/v1/trips", params={"status": "draft"}, headers=headers).json()
    assert [i["id"] for i in drafts["items"]] == [open_draft["id"]]
    assert drafts["items"][0]["destination"] is None

    archived = client.get("/api/v1/trips", params={"status": "archived"}, headers=headers).json()
    assert [i["id"] for i in archived["items"]] == [archived_trip["id"]]

    all_trips = client.get("/api/v1/trips", params={"status": "all"}, headers=headers).json()
    assert all_trips["total"] == 4

    # Pagination.
    page1 = client.get(
        "/api/v1/trips",
        params={"status": "saved", "limit": 1, "offset": 0},
        headers=headers,
    ).json()
    page2 = client.get(
        "/api/v1/trips",
        params={"status": "saved", "limit": 1, "offset": 1},
        headers=headers,
    ).json()
    assert page1["total"] == 2
    assert [i["id"] for i in page1["items"]] == [rome_saved["id"]]
    assert page2["total"] == 2
    assert [i["id"] for i in page2["items"]] == [paris_saved["id"]]

    # Invalid query params return 422.
    assert client.get("/api/v1/trips", params={"status": "bad"}, headers=headers).status_code == 422
    assert client.get("/api/v1/trips", params={"limit": 0}, headers=headers).status_code == 422
    assert client.get("/api/v1/trips", params={"offset": -1}, headers=headers).status_code == 422


def test_list_trips_cross_account_isolation(client):
    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    _seed_profile(client, user_a)
    _seed_profile(client, user_b)

    draft_a = client.post(
        "/api/v1/trips",
        headers=headers_a,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-02",
            "total_budget_eur": 1000,
            "traveler_count": 2,
            "destination_id": PARIS_ID,
        },
    ).json()
    client.post(
        f"/api/v1/trips/{draft_a['id']}/save",
        headers=headers_a,
        json={
            "items": [
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "09:00:00",
                    "end_time": "11:00:00",
                },
            ],
        },
    )

    b_saved = client.get("/api/v1/trips", headers=headers_b).json()
    b_all = client.get("/api/v1/trips", params={"status": "all"}, headers=headers_b).json()
    assert b_saved["total"] == 0
    assert b_saved["items"] == []
    assert b_all["total"] == 0
    assert b_all["items"] == []


def test_list_trips_includes_travel_group_and_children(client):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    _seed_profile(client, user_id)

    created = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-02",
            "total_budget_eur": 1000,
            "traveler_count": 3,
            "travel_group": "family",
            "children_count": 1,
            "destination_id": PARIS_ID,
        },
    )
    assert created.status_code == 201

    listed = client.get("/api/v1/trips", params={"status": "all"}, headers=headers).json()
    assert listed["items"][0]["travel_group"] == "family"
    assert listed["items"][0]["children_count"] == 1

    detail = client.get(f"/api/v1/trips/{created.json()['id']}/itinerary", headers=headers).json()
    assert detail["travel_group"] == "family"
    assert detail["children_count"] == 1


def test_openapi_documents_list_trips_endpoint():
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    assert "/api/v1/trips" in paths
    assert "get" in paths["/api/v1/trips"]

    components = schema["components"]["schemas"]
    assert "TripListItem" in components
    assert "TripListResponse" in components
