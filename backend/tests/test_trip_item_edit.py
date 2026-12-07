"""Automated tests for VOY-116 shared schedule validation and transactional item editing."""

import time
from datetime import date
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.repositories.trip_repository import SQLAlchemyTripRepository
from app.repositories.trip_save_repository import SQLAlchemyTripSaveRepository
from app.schemas.trip_save import ItineraryItemPatchRequest
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire
from app.services.trip_edit import edit_itinerary_item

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


def _create_saved_paris_trip(
    client: TestClient,
    user_id: str,
    *,
    start_date: str = "2026-07-01",
    end_date: str = "2026-07-03",
    total_budget_eur: float = 1500.0,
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

    trip_resp = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "start_date": start_date,
            "end_date": end_date,
            "total_budget_eur": total_budget_eur,
            "traveler_count": 2,
            "destination_id": PARIS_ID,
        },
    )
    assert trip_resp.status_code == 201
    trip_id = trip_resp.json()["id"]

    save_resp = client.post(
        f"/api/v1/trips/{trip_id}/save",
        headers=headers,
        json={
            "items": [
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": start_date,
                    "start_time": "09:30:00",
                    "end_time": "11:30:00",
                    "opening_hours_status": "known",
                    "notes": "Book timed ticket",
                },
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": start_date,
                    "start_time": "14:00:00",
                    "end_time": "15:00:00",
                    "opening_hours_status": "unknown",
                    "opening_hours_warning": (
                        "Opening hours are not confirmed; verify locally before visiting."
                    ),
                },
                {
                    "poi_id": PARIS_CAFE_ID,
                    "scheduled_date": end_date,
                    "start_time": "10:00:00",
                    "end_time": "11:00:00",
                    "opening_hours_status": "known",
                },
            ],
        },
    )
    assert save_resp.status_code == 200
    return save_resp.json()


def test_patch_item_requires_authentication(db_session_factory) -> None:
    client = TestClient(app)
    resp = client.patch(
        f"/api/v1/trips/{uuid4()}/items/{uuid4()}",
        json={"notes": "Unauthenticated edit"},
    )
    assert resp.status_code == 401


def test_patch_item_enforces_owner_and_item_lookup(db_session_factory) -> None:
    client = TestClient(app)
    owner_id = str(uuid4())
    other_id = str(uuid4())
    saved = _create_saved_paris_trip(client, owner_id)
    first_item_id = saved["itinerary_items"][0]["id"]

    # Another user receives 404.
    other_resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{first_item_id}",
        headers=_auth_headers(other_id),
        json={"notes": "Unauthorized"},
    )
    assert other_resp.status_code == 404

    # Owner with non-existent item_id receives 404.
    missing_item_resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{uuid4()}",
        headers=_auth_headers(owner_id),
        json={"notes": "Missing item"},
    )
    assert missing_item_resp.status_code == 404


def test_patch_item_rejects_archived_trip(db_session_factory) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    first_item = saved["itinerary_items"][0]

    with db_session_factory() as session:
        session.execute(
            text("update trips set status = 'archived' where id = :trip_id"),
            {"trip_id": saved["id"]},
        )
        session.commit()

    resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{first_item['id']}",
        headers=_auth_headers(user_id),
        json={"notes": "Cannot edit archived"},
    )
    assert resp.status_code == 409

    reopen = client.get(
        f"/api/v1/trips/{saved['id']}/itinerary",
        headers=_auth_headers(user_id),
    )
    assert reopen.status_code == 200
    assert reopen.json()["itinerary_items"][0]["notes"] == "Book timed ticket"


def test_patch_item_reschedules_same_day_reorders_positions_and_preserves_ids(
    db_session_factory,
) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    museum_item, park_item, cafe_item = saved["itinerary_items"]

    # Move Louvre Museum from morning (09:30-11:30) to evening (18:30-20:00) on day 1.
    resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={
            "start_time": "18:30:00",
            "end_time": "20:00:00",
        },
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "saved"
    assert body["saved_at"] == saved["saved_at"]

    day1_items = [i for i in body["itinerary_items"] if i["scheduled_date"] == "2026-07-01"]
    assert [i["id"] for i in day1_items] == [park_item["id"], museum_item["id"]]
    assert [i["position"] for i in day1_items] == [1, 2]
    assert day1_items[1]["time_slot"] == "evening"
    assert day1_items[1]["duration_minutes"] == 90

    # Day 2 item ID and position remain intact.
    day2_items = [i for i in body["itinerary_items"] if i["scheduled_date"] == "2026-07-03"]
    assert len(day2_items) == 1
    assert day2_items[0]["id"] == cafe_item["id"]
    assert day2_items[0]["position"] == 1


def test_patch_item_moves_across_days_and_reindexes_both_days(db_session_factory) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    museum_item, park_item, cafe_item = saved["itinerary_items"]

    # Move Park from 2026-07-01 to 2026-07-03 morning (before Cafe at 10:00).
    resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{park_item['id']}",
        headers=_auth_headers(user_id),
        json={
            "scheduled_date": "2026-07-03",
            "start_time": "08:00:00",
            "end_time": "09:00:00",
        },
    )
    assert resp.status_code == 200
    items = resp.json()["itinerary_items"]

    day1_items = [i for i in items if i["scheduled_date"] == "2026-07-01"]
    day3_items = [i for i in items if i["scheduled_date"] == "2026-07-03"]
    assert [i["id"] for i in day1_items] == [museum_item["id"]]
    assert [i["position"] for i in day1_items] == [1]

    assert [i["id"] for i in day3_items] == [park_item["id"], cafe_item["id"]]
    assert [i["position"] for i in day3_items] == [1, 2]


def test_patch_item_replaces_poi_recomputes_costs_and_opening_hours(
    db_session_factory,
) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    # Mon Jun 29 .. Wed Jul 01 (2026-06-30 is Tuesday, when Louvre is closed).
    saved = _create_saved_paris_trip(
        client,
        user_id,
        start_date="2026-06-29",
        end_date="2026-07-01",
        total_budget_eur=950.0,
    )
    museum_item = saved["itinerary_items"][0]
    assert saved["cost_estimate"]["cost_breakdown"]["attractions_eur"] == 44.0
    assert saved["cost_estimate"]["estimated_total_eur"] == 976.0

    # First move Louvre Museum onto Tuesday 2026-06-30 (closed per 'Mo,We-Su 09:00-18:00').
    tuesday_resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={"scheduled_date": "2026-06-30"},
    )
    assert tuesday_resp.status_code == 200
    moved = next(i for i in tuesday_resp.json()["itinerary_items"] if i["id"] == museum_item["id"])
    assert moved["opening_hours_status"] == "known"
    assert "outside known opening hours" in (moved["opening_hours_warning"] or "")

    # Now replace Louvre Museum (22 EUR * 2 = 44 EUR) with Historic Passage (unknown fee/hours).
    replace_resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={"poi_id": PARIS_LANDMARK_UNKNOWN_FEE_ID},
    )
    assert replace_resp.status_code == 200
    body = replace_resp.json()

    replaced = next(i for i in body["itinerary_items"] if i["id"] == museum_item["id"])
    assert replaced["poi_id"] == PARIS_LANDMARK_UNKNOWN_FEE_ID
    assert replaced["name"] == "Historic Passage"
    assert replaced["opening_hours_status"] == "unknown"
    assert (
        replaced["opening_hours_warning"]
        == "Opening hours are not confirmed; verify locally before visiting."
    )

    cost = body["cost_estimate"]
    assert cost["cost_breakdown"] == {
        "accommodation_eur": 560.0,
        "food_eur": 300.0,
        "local_transport_eur": 72.0,
        "attractions_eur": 0.0,
        "unknown_admission_count": 1,
    }
    assert cost["estimated_total_eur"] == 932.0
    assert cost["remaining_budget_eur"] == 18.0
    assert any("unavailable admission prices" in w for w in cost["warnings"])


def test_patch_item_updates_and_clears_notes_and_time_slot(db_session_factory) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    museum_item = saved["itinerary_items"][0]

    resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={"notes": "Use Pyramid entrance", "time_slot": "afternoon"},
    )
    assert resp.status_code == 200
    updated = resp.json()["itinerary_items"][0]
    assert updated["notes"] == "Use Pyramid entrance"
    assert updated["time_slot"] == "afternoon"

    clear_resp = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={"notes": None},
    )
    assert clear_resp.status_code == 200
    assert clear_resp.json()["itinerary_items"][0]["notes"] is None


def test_patch_item_rejects_invalid_updates_and_keeps_state_unchanged(
    db_session_factory,
) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    museum_item = saved["itinerary_items"][0]

    invalid_payloads: list[dict] = [
        {},
        {"poi_id": None},
        {"scheduled_date": None},
        {"start_time": None},
        {"end_time": None},
        {"opening_hours_status": None},
        {"start_time": "12:00:00", "end_time": "12:00:00"},
        {"end_time": "09:00:00"},  # <= existing start_time 09:30:00
        {"scheduled_date": "2026-07-05"},  # outside 2026-07-01..2026-07-03
        {"start_time": "14:30:00", "end_time": "15:30:00"},  # overlaps Park 14:00-15:00
        {"poi_id": str(uuid4())},  # missing POI
        {"poi_id": ROME_POI_ID},  # belongs to Rome, not Paris
    ]

    for payload in invalid_payloads:
        resp = client.patch(
            f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
            headers=_auth_headers(user_id),
            json=payload,
        )
        assert resp.status_code == 422, f"Expected 422 for {payload}, got {resp.status_code}"

    # Verify saved items and cost breakdown are completely untouched.
    reopen = client.get(
        f"/api/v1/trips/{saved['id']}/itinerary",
        headers=_auth_headers(user_id),
    )
    assert reopen.status_code == 200
    assert reopen.json()["itinerary_items"] == saved["itinerary_items"]
    assert (
        reopen.json()["cost_estimate"]["estimated_total_eur"]
        == saved["cost_estimate"]["estimated_total_eur"]
    )


def test_patch_item_rolls_back_atomically_on_mid_transaction_failure(
    db_session_factory,
) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    museum_item = saved["itinerary_items"][0]

    with db_session_factory() as session:
        before_updated_at = session.execute(
            text("select updated_at from trips where id = :trip_id"),
            {"trip_id": saved["id"]},
        ).scalar_one()
        session.execute(
            text(
                """
                create trigger fail_on_cost_estimate_recompute
                before insert on trip_cost_estimates
                begin
                    select raise(abort, 'Simulated cost estimate failure');
                end;
                """,
            ),
        )
        session.commit()

    failing_client = TestClient(app, raise_server_exceptions=False)
    resp = failing_client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum_item['id']}",
        headers=_auth_headers(user_id),
        json={"poi_id": PARIS_LANDMARK_UNKNOWN_FEE_ID, "notes": "Should roll back"},
    )
    assert resp.status_code == 500

    with db_session_factory() as session:
        session.execute(text("drop trigger if exists fail_on_cost_estimate_recompute"))
        session.commit()
        after_updated_at = session.execute(
            text("select updated_at from trips where id = :trip_id"),
            {"trip_id": saved["id"]},
        ).scalar_one()

    assert after_updated_at == before_updated_at

    reopen = client.get(
        f"/api/v1/trips/{saved['id']}/itinerary",
        headers=_auth_headers(user_id),
    )
    assert reopen.status_code == 200
    assert reopen.json()["itinerary_items"] == saved["itinerary_items"]
    assert reopen.json()["cost_estimate"]["cost_breakdown"]["attractions_eur"] == 44.0


def test_edit_itinerary_item_service_can_be_reused_directly(db_session_factory) -> None:
    client = TestClient(app)
    user_id = str(uuid4())
    saved = _create_saved_paris_trip(client, user_id)
    park_item = saved["itinerary_items"][1]

    with db_session_factory() as session:
        detail = edit_itinerary_item(
            trip_id=UUID(saved["id"]),
            item_id=UUID(park_item["id"]),
            user_id=UUID(user_id),
            payload=ItineraryItemPatchRequest(
                poi_id=UUID(PARIS_CAFE_ID),
                scheduled_date=date(2026, 7, 2),
                notes="Replaced outdoor walk via service",
            ),
            trip_repo=SQLAlchemyTripRepository(session),
            trip_save_repo=SQLAlchemyTripSaveRepository(session),
        )

    updated = next(i for i in detail.itinerary_items if i.id == UUID(park_item["id"]))
    assert updated.poi_id == UUID(PARIS_CAFE_ID)
    assert updated.scheduled_date == date(2026, 7, 2)
    assert updated.notes == "Replaced outdoor walk via service"
