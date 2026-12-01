"""Automated tests for VOY-16 / VOY-58 / VOY-59 trip draft endpoints and validation."""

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

ACTIVE_DEST_ID = "11111111-1111-4111-8111-111111111111"
INACTIVE_DEST_ID = "22222222-2222-4222-8222-222222222222"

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


def _complete_answers(interest_opt: str = "A04", pref_opt: str = "A02") -> dict[str, str]:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return {q.id: interest_opt if q.kind == "interest" else pref_opt for q in definition.questions}


def _seed_completed_profile(client: TestClient, user_id: str) -> dict:
    resp = client.put(
        "/api/v1/profile",
        headers=_auth_headers(user_id),
        json={"questionnaire_version": 1, "answers": _complete_answers()},
    )
    assert resp.status_code == 200
    return resp.json()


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
                (:active_id, 'paris', 'Paris', 'France', 'city_break_cultural',
                 48.8566, 2.3522, 'Europe/Paris', 'City of Light', 1),
                (:inactive_id, 'inactive-city', 'Inactive', 'Nowhere', 'city_break_cultural',
                 0.0, 0.0, 'UTC', 'Disabled city', 0)
                """,
            ),
            {"active_id": ACTIVE_DEST_ID, "inactive_id": INACTIVE_DEST_ID},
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


def test_trip_endpoints_require_authentication(client):
    trip_id = str(uuid4())
    payload = {
        "start_date": "2026-07-01",
        "end_date": "2026-07-03",
        "total_budget_eur": 1200,
        "traveler_count": 2,
    }
    assert client.post("/api/v1/trips", json=payload).status_code == 401
    assert client.get(f"/api/v1/trips/{trip_id}").status_code == 401
    assert client.patch(f"/api/v1/trips/{trip_id}", json={"traveler_count": 3}).status_code == 401


def test_create_trip_requires_completed_onboarding_profile(client, db_session_factory):
    user_id = str(uuid4())
    response = client.post(
        "/api/v1/trips",
        headers=_auth_headers(user_id),
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-03",
            "total_budget_eur": 900,
            "traveler_count": 2,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"] == "conflict"

    with db_session_factory() as session:
        count = session.execute(text("select count(*) from trips")).scalar_one()
        assert count == 0


@pytest.mark.parametrize(
    ("start_date", "end_date", "expected_days", "budget", "travelers", "expected_per_person"),
    [
        ("2026-07-01", "2026-07-01", 1, 1000.00, 3, 333.33),
        ("2026-07-01", "2026-07-07", 7, 1000.00, 6, 166.67),
        ("2026-08-10", "2026-08-13", 4, 1500.50, 2, 750.25),
    ],
)
def test_create_and_read_trip_draft_computes_days_and_per_person_budget(
    client,
    start_date,
    end_date,
    expected_days,
    budget,
    travelers,
    expected_per_person,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    profile = _seed_completed_profile(client, user_id)

    create_resp = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": start_date,
            "end_date": end_date,
            "total_budget_eur": budget,
            "traveler_count": travelers,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()

    assert created["user_id"] == user_id
    assert created["destination_id"] is None
    assert created["status"] == "draft"
    assert created["start_date"] == start_date
    assert created["end_date"] == end_date
    assert created["trip_days"] == expected_days
    assert created["total_budget_eur"] == budget
    assert created["traveler_count"] == travelers
    assert created["budget_per_person_eur"] == expected_per_person
    assert created["profile_revision"] == profile["profile_revision"]
    assert created["effective_preferences"] == {
        **profile["travel_preferences"],
        "interest_scores": profile["interest_scores"],
        "overridden_fields": [],
    }

    reopen = client.get(f"/api/v1/trips/{created['id']}", headers=headers)
    assert reopen.status_code == 200
    assert reopen.json() == created


def test_create_trip_draft_with_known_active_destination(client):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    _seed_completed_profile(client, user_id)

    response = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-04",
            "total_budget_eur": 1600,
            "traveler_count": 2,
            "destination_id": ACTIVE_DEST_ID,
        },
    )
    assert response.status_code == 201
    assert response.json()["destination_id"] == ACTIVE_DEST_ID
    assert response.json()["trip_days"] == 4
    assert response.json()["budget_per_person_eur"] == 800.0


def test_configured_duration_limit_validation_and_override(client, monkeypatch):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    _seed_completed_profile(client, user_id)

    # Default limit is 7 days: 8 inclusive days must be rejected with field=end_date.
    too_long = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-08",
            "total_budget_eur": 2000,
            "traveler_count": 2,
        },
    )
    assert too_long.status_code == 422
    body = too_long.json()
    assert body["error"] == "validation_error"
    assert body["details"][0]["field"] == "end_date"
    assert body["details"][0]["type"] == "duration_limit_exceeded"

    # Raising configured limit to 10 allows 10 days and rejects 11 days.
    monkeypatch.setattr(settings, "trip_max_duration_days", 10)
    ten_days = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-10",
            "total_budget_eur": 2000,
            "traveler_count": 2,
        },
    )
    assert ten_days.status_code == 201
    assert ten_days.json()["trip_days"] == 10

    eleven_days = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-11",
            "total_budget_eur": 2000,
            "traveler_count": 2,
        },
    )
    assert eleven_days.status_code == 422
    assert eleven_days.json()["details"][0]["field"] == "end_date"


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        (
            {
                "start_date": "2026-07-10",
                "end_date": "2026-07-08",
                "total_budget_eur": 1000,
                "traveler_count": 2,
            },
            "end_date",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 0,
                "traveler_count": 2,
            },
            "total_budget_eur",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": -150,
                "traveler_count": 2,
            },
            "total_budget_eur",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 100.123,
                "traveler_count": 2,
            },
            "total_budget_eur",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 0.01,
                "traveler_count": 10,
            },
            "total_budget_eur",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 0,
            },
            "traveler_count",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2.5,
            },
            "traveler_count",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": True,
            },
            "traveler_count",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2,
                "destination_id": str(uuid4()),
            },
            "destination_id",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2,
                "destination_id": INACTIVE_DEST_ID,
            },
            "destination_id",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2,
                "preference_overrides": {"travel_pace": "extreme"},
            },
            "travel_pace",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2,
                "preference_overrides": {"interest_scores": {"beach": 1.5}},
            },
            "beach",
        ),
        (
            {
                "start_date": "2026-07-01",
                "end_date": "2026-07-03",
                "total_budget_eur": 1000,
                "traveler_count": 2,
                "unexpected": "nope",
            },
            "unexpected",
        ),
    ],
    ids=[
        "reversed-dates",
        "zero-budget",
        "negative-budget",
        "too-many-decimals",
        "budget-per-person-below-cent",
        "zero-travelers",
        "fractional-travelers",
        "boolean-travelers",
        "unknown-destination",
        "inactive-destination",
        "invalid-override-enum",
        "out-of-range-interest-override",
        "extra-field",
    ],
)
def test_invalid_trip_inputs_return_422_identifying_field(
    client,
    db_session_factory,
    payload,
    expected_field,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    _seed_completed_profile(client, user_id)

    response = client.post("/api/v1/trips", headers=headers, json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "validation_error"
    assert any(expected_field in (detail["field"] or "") for detail in body["details"])

    with db_session_factory() as session:
        count = session.execute(text("select count(*) from trips")).scalar_one()
        assert count == 0


def test_trip_overrides_apply_only_to_that_trip_and_never_mutate_profile(client):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    base_profile = _seed_completed_profile(client, user_id)

    overridden = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-03",
            "total_budget_eur": 1500,
            "traveler_count": 2,
            "preference_overrides": {
                "travel_pace": "relaxed",
                "comfort_preference": "premium",
                "interest_scores": {"beach": 1.0},
            },
        },
    )
    assert overridden.status_code == 201
    trip_one = overridden.json()

    assert trip_one["effective_preferences"]["travel_pace"] == "relaxed"
    assert trip_one["effective_preferences"]["comfort_preference"] == "premium"
    assert trip_one["effective_preferences"]["interest_scores"]["beach"] == 1.0
    assert (
        trip_one["effective_preferences"]["interest_scores"]["culture"]
        == base_profile["interest_scores"]["culture"]
    )
    assert trip_one["effective_preferences"]["overridden_fields"] == [
        "comfort_preference",
        "interest_scores.beach",
        "travel_pace",
    ]

    # Persistent user profile remains untouched.
    profile_after = client.get("/api/v1/profile", headers=headers)
    assert profile_after.status_code == 200
    assert profile_after.json() == base_profile

    # A second trip without overrides inherits the original profile defaults.
    plain_trip = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-08-01",
            "end_date": "2026-08-02",
            "total_budget_eur": 800,
            "traveler_count": 2,
        },
    )
    assert plain_trip.status_code == 201
    trip_two = plain_trip.json()
    assert trip_two["effective_preferences"]["travel_pace"] == "balanced"
    assert trip_two["effective_preferences"]["comfort_preference"] == "standard"
    assert (
        trip_two["effective_preferences"]["interest_scores"]["beach"]
        == base_profile["interest_scores"]["beach"]
    )
    assert trip_two["effective_preferences"]["overridden_fields"] == []


def test_patch_trip_draft_recomputes_constraints_and_clears_overrides(client, db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    base_profile = _seed_completed_profile(client, user_id)

    created = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-03",
            "total_budget_eur": 1200,
            "traveler_count": 2,
            "preference_overrides": {"travel_pace": "active"},
        },
    ).json()

    updated_resp = client.patch(
        f"/api/v1/trips/{created['id']}",
        headers=headers,
        json={
            "end_date": "2026-07-05",
            "total_budget_eur": 1500,
            "traveler_count": 3,
            "destination_id": ACTIVE_DEST_ID,
            "preference_overrides": None,
        },
    )
    assert updated_resp.status_code == 200
    updated = updated_resp.json()
    assert updated["trip_days"] == 5
    assert updated["total_budget_eur"] == 1500.0
    assert updated["traveler_count"] == 3
    assert updated["budget_per_person_eur"] == 500.0
    assert updated["destination_id"] == ACTIVE_DEST_ID
    assert (
        updated["effective_preferences"]["travel_pace"]
        == base_profile["travel_preferences"]["travel_pace"]
    )
    assert updated["effective_preferences"]["overridden_fields"] == []

    # Saved trips cannot be edited through the draft PATCH endpoint.
    with db_session_factory() as session:
        session.execute(
            text("update trips set status = 'saved' where id = :tid"),
            {"tid": created["id"]},
        )
        session.commit()

    conflict = client.patch(
        f"/api/v1/trips/{created['id']}",
        headers=headers,
        json={"traveler_count": 4},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"] == "conflict"


def test_cross_account_trip_isolation(client):
    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    _seed_completed_profile(client, user_a)
    _seed_completed_profile(client, user_b)

    created_a = client.post(
        "/api/v1/trips",
        headers=headers_a,
        json={
            "start_date": "2026-07-01",
            "end_date": "2026-07-04",
            "total_budget_eur": 1000,
            "traveler_count": 2,
        },
    ).json()

    read_b = client.get(f"/api/v1/trips/{created_a['id']}", headers=headers_b)
    assert read_b.status_code == 404

    patch_b = client.patch(
        f"/api/v1/trips/{created_a['id']}",
        headers=headers_b,
        json={"traveler_count": 5},
    )
    assert patch_b.status_code == 404

    read_a = client.get(f"/api/v1/trips/{created_a['id']}", headers=headers_a)
    assert read_a.status_code == 200
    assert read_a.json()["traveler_count"] == 2


def test_openapi_documents_trip_draft_endpoints_and_schemas():
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    assert "/api/v1/trips" in paths
    assert "post" in paths["/api/v1/trips"]
    assert "/api/v1/trips/{trip_id}" in paths
    assert "get" in paths["/api/v1/trips/{trip_id}"]
    assert "patch" in paths["/api/v1/trips/{trip_id}"]

    components = schema["components"]["schemas"]
    assert "TripDraftCreateRequest" in components
    assert "TripDraftUpdateRequest" in components
    assert "TripDraftResponse" in components
