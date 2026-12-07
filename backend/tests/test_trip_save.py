"""Automated tests for VOY-49 / VOY-89 transactional trip save and reopen."""

import re
import time
from pathlib import Path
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

REPO_ROOT = Path(__file__).resolve().parents[2]
SAVE_MIGRATION_PATH = (
    REPO_ROOT
    / "supabase"
    / "migrations"
    / "20261202180000_create_itinerary_items_and_cost_estimates.sql"
)

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_ID = "11111111-1111-4111-8111-111111111111"
ROME_ID = "33333333-3333-4333-8333-333333333333"

PARIS_MUSEUM_ID = "aaaa1111-1111-4111-8111-111111111111"
PARIS_CAFE_ID = "aaaa2222-2222-4222-8222-222222222222"
PARIS_PARK_ID = "aaaa3333-3333-4333-8333-333333333333"
PARIS_LANDMARK_UNKNOWN_FEE_ID = "aaaa4444-4444-4444-8444-444444444444"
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
    start_date: str = "2026-07-01",
    end_date: str = "2026-07-03",
    total_budget_eur: float = 1500,
    traveler_count: int = 2,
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

    trip_resp = client.post("/api/v1/trips", headers=headers, json=payload)
    assert trip_resp.status_code == 201
    return trip_resp.json()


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
                    admission_fee_status, opening_hours, website,
                    visit_duration_minutes, indoor_outdoor
                ) values
                (:paris_museum, :paris_id, 'paris', 'node', 1001,
                 'Louvre Museum', 'museum', 48.8606, 2.3376, 22.0,
                 'known_amount', 'Mo,We-Su 09:00-18:00', 'https://louvre.fr', 120, 'indoor'),
                (:paris_cafe, :paris_id, 'paris', 'node', 1002,
                 'Cafe de Flore', 'cafe', 48.8540, 2.3326, null,
                 'unknown', 'Mo-Su 07:30-01:30', null, 45, 'mixed'),
                (:paris_park, :paris_id, 'paris', 'way', 1003,
                 'Canal Saint-Martin Walk', 'park', 48.8712, 2.3661, 0.0,
                 'free', null, null, 60, 'outdoor'),
                (:paris_landmark, :paris_id, 'paris', 'way', 1004,
                 'Historic Passage', 'landmark', 48.8660, 2.3410, null,
                 'unknown', null, null, 45, 'indoor'),
                (:rome_poi, :rome_id, 'rome', 'node', 2001,
                 'Colosseum', 'landmark', 41.8902, 12.4922, 18.0,
                 'known_amount', 'Mo-Su 09:00-19:00', 'https://colosseo.it', 90, 'outdoor')
                """,
            ),
            {
                "paris_museum": PARIS_MUSEUM_ID,
                "paris_cafe": PARIS_CAFE_ID,
                "paris_park": PARIS_PARK_ID,
                "paris_landmark": PARIS_LANDMARK_UNKNOWN_FEE_ID,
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


def test_itinerary_and_cost_migration_enforces_fks_constraints_and_owner_rls():
    sql = SAVE_MIGRATION_PATH.read_text(encoding="utf-8")
    assert "add column if not exists saved_at timestamptz" in sql
    assert "create table public.itinerary_items" in sql
    assert "create table public.trip_cost_estimates" in sql
    assert "references public.trips (id) on delete cascade" in sql
    assert "references public.points_of_interest (id) on delete restrict" in sql
    assert "check (end_time > start_time)" in sql
    assert "alter table public.itinerary_items enable row level security;" in sql
    assert "alter table public.trip_cost_estimates enable row level security;" in sql

    for table in ("public.itinerary_items", "public.trip_cost_estimates"):
        assert re.search(
            rf'create\s+policy\s+"[^"]+"\s+on\s+{re.escape(table)}\s+for\s+select\s+to\s+authenticated',
            sql,
            re.IGNORECASE,
        )
    assert "auth.uid()" in sql


def test_save_and_reopen_endpoints_require_authentication(client):
    trip_id = str(uuid4())
    payload = {
        "items": [
            {
                "poi_id": PARIS_MUSEUM_ID,
                "scheduled_date": "2026-07-01",
                "start_time": "09:00:00",
                "end_time": "11:00:00",
            },
        ],
    }
    assert client.post(f"/api/v1/trips/{trip_id}/save", json=payload).status_code == 401
    assert client.get(f"/api/v1/trips/{trip_id}/itinerary").status_code == 401


def test_save_blocks_missing_destination_and_archived_trips(client, db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    no_dest = _create_trip_draft(client, user_id, destination_id=None)

    item_payload = {
        "items": [
            {
                "poi_id": PARIS_MUSEUM_ID,
                "scheduled_date": "2026-07-01",
                "start_time": "09:00:00",
                "end_time": "11:00:00",
            },
        ],
    }
    missing_dest_resp = client.post(
        f"/api/v1/trips/{no_dest['id']}/save",
        headers=headers,
        json=item_payload,
    )
    assert missing_dest_resp.status_code == 409
    assert missing_dest_resp.json()["error"] == "conflict"

    archived = _create_trip_draft(client, user_id, destination_id=PARIS_ID)
    with db_session_factory() as session:
        session.execute(
            text("update trips set status = 'archived' where id = :tid"),
            {"tid": archived["id"]},
        )
        session.commit()

    archived_resp = client.post(
        f"/api/v1/trips/{archived['id']}/save",
        headers=headers,
        json=item_payload,
    )
    assert archived_resp.status_code == 409
    assert archived_resp.json()["error"] == "conflict"


def test_save_and_reopen_restores_dates_shortlist_ordered_visits_and_costs(client):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(
        client,
        user_id,
        destination_id=PARIS_ID,
        start_date="2026-07-01",
        end_date="2026-07-03",
        total_budget_eur=1500,
        traveler_count=2,
    )

    # Items intentionally submitted out of chronological order; adjacent 11:00 -> 11:00 is valid.
    save_resp = client.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=headers,
        json={
            "shortlist": [
                {"poi_id": PARIS_MUSEUM_ID, "selected_by_user": True, "pinned": True},
                {"poi_id": PARIS_PARK_ID, "selected_by_user": True, "pinned": False},
            ],
            "items": [
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": "2026-07-02",
                    "start_time": "14:00:00",
                    "end_time": "15:00:00",
                },
                {
                    "poi_id": PARIS_CAFE_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "11:00:00",
                    "end_time": "11:45:00",
                    "opening_hours_status": "known",
                },
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "09:00:00",
                    "end_time": "11:00:00",
                    "opening_hours_status": "known",
                    "notes": "Enter via Pyramid.",
                },
                {
                    "poi_id": PARIS_LANDMARK_UNKNOWN_FEE_ID,
                    "scheduled_date": "2026-07-03",
                    "start_time": "18:30:00",
                    "end_time": "19:15:00",
                    "opening_hours_status": "unknown",
                    "opening_hours_warning": "Opening hours unavailable.",
                },
            ],
        },
    )
    assert save_resp.status_code == 200
    saved = save_resp.json()

    assert saved["status"] == "saved"
    assert saved["saved_at"] is not None
    assert saved["start_date"] == "2026-07-01"
    assert saved["end_date"] == "2026-07-03"
    assert saved["trip_days"] == 3
    assert [s["poi_id"] for s in saved["shortlist"]] == [PARIS_MUSEUM_ID, PARIS_PARK_ID]

    # Ordered by date, then start_time with contiguous per-day positions.
    assert [
        (i["scheduled_date"], i["position"], i["time_slot"], i["poi_id"], i["duration_minutes"])
        for i in saved["itinerary_items"]
    ] == [
        ("2026-07-01", 1, "morning", PARIS_MUSEUM_ID, 120),
        ("2026-07-01", 2, "morning", PARIS_CAFE_ID, 45),
        ("2026-07-02", 1, "afternoon", PARIS_PARK_ID, 60),
        ("2026-07-03", 1, "evening", PARIS_LANDMARK_UNKNOWN_FEE_ID, 45),
    ]
    assert saved["itinerary_items"][0]["notes"] == "Enter via Pyramid."

    # 2 nights * 140 * 2 = 560; 3 days * 50 * 2 = 300; 3 days * 12 * 2 = 72; Louvre 22 * 2 = 44.
    cost = saved["cost_estimate"]
    assert cost["cost_breakdown"] == {
        "accommodation_eur": 560.0,
        "food_eur": 300.0,
        "local_transport_eur": 72.0,
        "attractions_eur": 44.0,
        "unknown_admission_count": 1,
    }
    assert cost["estimated_total_eur"] == 976.0
    assert cost["user_budget_eur"] == 1500.0
    assert cost["remaining_budget_eur"] == 524.0
    assert cost["is_indicative"] is True
    assert len(cost["exclusions"]) == 4
    assert any("unavailable admission prices" in w for w in cost["warnings"])

    # Reopen with a brand-new token (simulating sign out and back in).
    reopened = client.get(
        f"/api/v1/trips/{draft['id']}/itinerary",
        headers=_auth_headers(user_id),
    )
    assert reopened.status_code == 200
    assert reopened.json() == saved

    # Re-saving with explicit cost_estimate replaces items and cost breakdown cleanly.
    resave = client.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "10:00:00",
                    "end_time": "11:00:00",
                },
            ],
            "cost_estimate": {
                "estimated_total_eur": 850.0,
                "cost_breakdown": {
                    "accommodation_eur": 500.0,
                    "food_eur": 280.0,
                    "local_transport_eur": 70.0,
                    "attractions_eur": 0.0,
                    "unknown_admission_count": 0,
                },
                "warnings": [],
                "exclusions": ["Flights excluded"],
                "is_indicative": True,
            },
        },
    )
    assert resave.status_code == 200
    resaved = resave.json()
    assert len(resaved["itinerary_items"]) == 1
    assert resaved["cost_estimate"]["estimated_total_eur"] == 850.0
    assert resaved["cost_estimate"]["remaining_budget_eur"] == 650.0


@pytest.mark.parametrize(
    ("payload", "expected_field", "expected_type"),
    [
        (
            {"items": []},
            "items",
            "too_short",
        ),
        (
            {
                "items": [
                    {
                        "poi_id": PARIS_MUSEUM_ID,
                        "scheduled_date": "2026-07-05",
                        "start_time": "09:00:00",
                        "end_time": "10:00:00",
                    },
                ],
            },
            "items.0.scheduled_date",
            "date_out_of_range",
        ),
        (
            {
                "items": [
                    {
                        "poi_id": PARIS_MUSEUM_ID,
                        "scheduled_date": "2026-07-01",
                        "start_time": "11:00:00",
                        "end_time": "10:00:00",
                    },
                ],
            },
            "items.0",
            "value_error",
        ),
        (
            {
                "items": [
                    {
                        "poi_id": PARIS_MUSEUM_ID,
                        "scheduled_date": "2026-07-01",
                        "start_time": "09:00:00",
                        "end_time": "11:00:00",
                    },
                    {
                        "poi_id": PARIS_PARK_ID,
                        "scheduled_date": "2026-07-01",
                        "start_time": "10:30:00",
                        "end_time": "12:00:00",
                    },
                ],
            },
            "items.1.start_time",
            "overlapping_activity",
        ),
        (
            {
                "items": [
                    {
                        "poi_id": str(uuid4()),
                        "scheduled_date": "2026-07-01",
                        "start_time": "09:00:00",
                        "end_time": "10:00:00",
                    },
                ],
            },
            "items.0.poi_id",
            "poi_not_found",
        ),
        (
            {
                "items": [
                    {
                        "poi_id": ROME_POI_ID,
                        "scheduled_date": "2026-07-01",
                        "start_time": "09:00:00",
                        "end_time": "10:00:00",
                    },
                ],
            },
            "items.0.poi_id",
            "poi_destination_mismatch",
        ),
    ],
    ids=[
        "empty-items",
        "date-out-of-range",
        "invalid-time-order",
        "overlapping-activities",
        "unknown-poi",
        "wrong-destination-poi",
    ],
)
def test_invalid_schedule_returns_422_and_writes_nothing(
    client,
    db_session_factory,
    payload,
    expected_field,
    expected_type,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id, destination_id=PARIS_ID)

    resp = client.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=headers,
        json=payload,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"] == "validation_error"
    assert any(
        expected_field in (d["field"] or "") and d["type"] == expected_type for d in body["details"]
    )

    with db_session_factory() as session:
        item_count = session.execute(text("select count(*) from itinerary_items")).scalar_one()
        cost_count = session.execute(text("select count(*) from trip_cost_estimates")).scalar_one()
        status_val = session.execute(
            text("select status from trips where id = :tid"),
            {"tid": draft["id"]},
        ).scalar_one()
        assert item_count == 0
        assert cost_count == 0
        assert status_val == "draft"


def test_failed_save_rolls_back_all_changes_atomically(db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    base_client = TestClient(app)
    draft = _create_trip_draft(base_client, user_id, destination_id=PARIS_ID)

    # Pre-seed an existing shortlist selection that must remain untouched if save fails.
    seed_shortlist = base_client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_MUSEUM_ID, "selected_by_user": True, "pinned": True}]},
    )
    assert seed_shortlist.status_code == 200

    # Simulate a DB failure right when inserting the cost estimate (after shortlist & item writes).
    with db_session_factory() as session:
        session.execute(
            text(
                """
                create trigger fail_cost_insert
                before insert on trip_cost_estimates
                begin
                    select raise(abort, 'simulated cost write failure');
                end;
                """,
            ),
        )
        session.commit()

    failing_client = TestClient(app, raise_server_exceptions=False)
    failed = failing_client.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=headers,
        json={
            "shortlist": [{"poi_id": PARIS_PARK_ID, "selected_by_user": True}],
            "items": [
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "09:00:00",
                    "end_time": "10:30:00",
                },
            ],
        },
    )
    assert failed.status_code == 500

    # Verify zero partial writes: trip remains draft, no items/costs, original shortlist intact.
    with db_session_factory() as session:
        row = session.execute(
            text("select status, saved_at from trips where id = :tid"),
            {"tid": draft["id"]},
        ).fetchone()
        assert row._mapping["status"] == "draft"
        assert row._mapping["saved_at"] is None
        assert session.execute(text("select count(*) from itinerary_items")).scalar_one() == 0
        assert session.execute(text("select count(*) from trip_cost_estimates")).scalar_one() == 0

    reopen_shortlist = base_client.get(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
    )
    assert reopen_shortlist.status_code == 200
    assert [i["poi_id"] for i in reopen_shortlist.json()["items"]] == [PARIS_MUSEUM_ID]


def test_save_and_reopen_cross_account_isolation(client):
    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    draft_a = _create_trip_draft(client, user_a, destination_id=PARIS_ID)
    _create_trip_draft(client, user_b, destination_id=PARIS_ID)

    save_a = client.post(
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
    assert save_a.status_code == 200

    assert (
        client.get(f"/api/v1/trips/{draft_a['id']}/itinerary", headers=headers_b).status_code == 404
    )
    assert (
        client.post(
            f"/api/v1/trips/{draft_a['id']}/save",
            headers=headers_b,
            json={
                "items": [
                    {
                        "poi_id": PARIS_PARK_ID,
                        "scheduled_date": "2026-07-01",
                        "start_time": "09:00:00",
                        "end_time": "10:00:00",
                    },
                ],
            },
        ).status_code
        == 404
    )


def test_openapi_documents_save_and_itinerary_endpoints():
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    assert "/api/v1/trips/{trip_id}/save" in paths
    assert "post" in paths["/api/v1/trips/{trip_id}/save"]
    assert "/api/v1/trips/{trip_id}/itinerary" in paths
    assert "get" in paths["/api/v1/trips/{trip_id}/itinerary"]

    components = schema["components"]["schemas"]
    assert "TripSaveRequest" in components
    assert "SavedTripDetailResponse" in components
    assert "SavedItineraryItemResponse" in components
    assert "TripCostEstimateResponse" in components
