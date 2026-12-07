"""Automated tests for VOY-22 / VOY-77 trip POI shortlist persistence and validation."""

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
SHORTLIST_MIGRATION_PATH = (
    REPO_ROOT / "supabase" / "migrations" / "20261202120000_create_trip_poi_selections.sql"
)

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PARIS_ID = "11111111-1111-4111-8111-111111111111"
ROME_ID = "33333333-3333-4333-8333-333333333333"

PARIS_POI_MUSEUM_ID = "aaaa1111-1111-4111-8111-111111111111"
PARIS_POI_CAFE_ID = "aaaa2222-2222-4222-8222-222222222222"
PARIS_POI_SLUG_ONLY_ID = "aaaa3333-3333-4333-8333-333333333333"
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


def _create_trip_draft(
    client: TestClient,
    user_id: str,
    *,
    destination_id: str | None = PARIS_ID,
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
        "start_date": "2026-07-01",
        "end_date": "2026-07-04",
        "total_budget_eur": 1600,
        "traveler_count": 2,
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
                (:paris_slug_only, null, 'paris', 'way', 1003,
                 'Canal Saint-Martin Walk', 'park', 48.8712, 2.3661, 0.0,
                 'free', null, null, 60, 'outdoor'),
                (:rome_poi, :rome_id, 'rome', 'node', 2001,
                 'Colosseum', 'landmark', 41.8902, 12.4922, 18.0,
                 'known_amount', 'Mo-Su 09:00-19:00', 'https://colosseo.it', 90, 'outdoor')
                """,
            ),
            {
                "paris_museum": PARIS_POI_MUSEUM_ID,
                "paris_cafe": PARIS_POI_CAFE_ID,
                "paris_slug_only": PARIS_POI_SLUG_ONLY_ID,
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


def test_shortlist_migration_enforces_fks_constraints_and_owner_rls():
    sql = SHORTLIST_MIGRATION_PATH.read_text(encoding="utf-8")
    assert "create table public.trip_poi_selections" in sql
    assert "references public.trips (id) on delete cascade" in sql
    assert "references public.points_of_interest (id) on delete cascade" in sql
    assert "not pinned or selected_by_user" in sql
    assert "alter table public.trip_poi_selections enable row level security;" in sql
    assert re.search(
        r'create\s+policy\s+"[^"]+"\s+on\s+public\.trip_poi_selections\s+for\s+select\s+to\s+authenticated',
        sql,
        re.IGNORECASE,
    )
    assert "auth.uid()" in sql


def test_shortlist_endpoints_require_authentication(client):
    trip_id = str(uuid4())
    assert client.get(f"/api/v1/trips/{trip_id}/shortlist").status_code == 401
    assert (
        client.put(
            f"/api/v1/trips/{trip_id}/shortlist",
            json={"items": [{"poi_id": PARIS_POI_MUSEUM_ID}]},
        ).status_code
        == 401
    )


def test_empty_shortlist_and_missing_destination_conflict(client, db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft_without_dest = _create_trip_draft(client, user_id, destination_id=None)

    empty_resp = client.get(
        f"/api/v1/trips/{draft_without_dest['id']}/shortlist",
        headers=headers,
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "trip_id": draft_without_dest["id"],
        "destination_id": None,
        "items": [],
        "total": 0,
        "pinned_count": 0,
        "selected_count": 0,
    }

    conflict = client.put(
        f"/api/v1/trips/{draft_without_dest['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_POI_MUSEUM_ID}]},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"] == "conflict"

    with db_session_factory() as session:
        count = session.execute(text("select count(*) from trip_poi_selections")).scalar_one()
        assert count == 0


def test_save_reopen_update_and_clear_shortlist(client):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id, destination_id=PARIS_ID)

    # Save a pinned priority visit, a non-Top-15 city POI (slug-matched), and a deselected POI.
    save_resp = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={
            "items": [
                {"poi_id": PARIS_POI_CAFE_ID, "selected_by_user": False, "pinned": False},
                {"poi_id": PARIS_POI_SLUG_ONLY_ID, "selected_by_user": True, "pinned": False},
                {"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True, "pinned": True},
            ],
        },
    )
    assert save_resp.status_code == 200
    saved = save_resp.json()
    assert saved["trip_id"] == draft["id"]
    assert saved["destination_id"] == PARIS_ID
    assert saved["total"] == 3
    assert saved["pinned_count"] == 1
    assert saved["selected_count"] == 2

    # Pinned comes first, then selected, then explicitly deselected.
    assert [item["poi_id"] for item in saved["items"]] == [
        PARIS_POI_MUSEUM_ID,
        PARIS_POI_SLUG_ONLY_ID,
        PARIS_POI_CAFE_ID,
    ]
    museum = saved["items"][0]
    assert museum["name"] == "Louvre Museum"
    assert museum["category"] == "museum"
    assert museum["admission_cost_eur"] == 22.0
    assert museum["visit_duration_minutes"] == 120
    assert museum["pinned"] is True
    assert museum["selected_by_user"] is True

    # Simulate reopening the draft in a new request/session with a fresh JWT.
    reopen = client.get(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=_auth_headers(user_id),
    )
    assert reopen.status_code == 200
    assert reopen.json() == saved

    # Replace with a single non-pinned item, then clear completely.
    replaced = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_POI_CAFE_ID, "selected_by_user": True}]},
    )
    assert replaced.status_code == 200
    assert replaced.json()["total"] == 1
    assert replaced.json()["pinned_count"] == 0
    assert replaced.json()["selected_count"] == 1

    cleared = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": []},
    )
    assert cleared.status_code == 200
    assert cleared.json()["total"] == 0
    assert cleared.json()["items"] == []


@pytest.mark.parametrize(
    ("payload", "expected_field", "expected_type"),
    [
        (
            {"items": [{"poi_id": str(uuid4()), "selected_by_user": True}]},
            "items.0.poi_id",
            "poi_not_found",
        ),
        (
            {
                "items": [
                    {"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True},
                    {"poi_id": ROME_POI_ID, "selected_by_user": True},
                ],
            },
            "items.1.poi_id",
            "poi_destination_mismatch",
        ),
        (
            {
                "items": [
                    {"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True},
                    {"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True, "pinned": True},
                ],
            },
            "items.1.poi_id",
            "duplicate_poi",
        ),
        (
            {"items": [{"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": False, "pinned": True}]},
            "items.0",
            "value_error",
        ),
        (
            {"items": [{"poi_id": PARIS_POI_MUSEUM_ID, "extra_field": "bad"}]},
            "extra_field",
            "extra_forbidden",
        ),
    ],
    ids=[
        "unknown-poi",
        "wrong-destination-poi",
        "duplicate-poi",
        "pinned-without-selected",
        "extra-field",
    ],
)
def test_invalid_shortlist_returns_422_and_preserves_existing_selection(
    client,
    payload,
    expected_field,
    expected_type,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    draft = _create_trip_draft(client, user_id, destination_id=PARIS_ID)

    # Seed an initial valid shortlist before sending an invalid update.
    seed_resp = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True, "pinned": True}]},
    )
    assert seed_resp.status_code == 200

    bad_resp = client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json=payload,
    )
    assert bad_resp.status_code == 422
    body = bad_resp.json()
    assert body["error"] == "validation_error"
    assert any(
        expected_field in (d["field"] or "") and d["type"] == expected_type for d in body["details"]
    )

    # Prior shortlist remains untouched.
    recheck = client.get(f"/api/v1/trips/{draft['id']}/shortlist", headers=headers)
    assert recheck.status_code == 200
    assert [item["poi_id"] for item in recheck.json()["items"]] == [PARIS_POI_MUSEUM_ID]


def test_failed_shortlist_insert_rolls_back_transaction(db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)
    base_client = TestClient(app)
    draft = _create_trip_draft(base_client, user_id, destination_id=PARIS_ID)

    seed = base_client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={"items": [{"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True, "pinned": True}]},
    )
    assert seed.status_code == 200

    with db_session_factory() as session:
        session.execute(
            text(
                f"""
                create trigger fail_on_cafe_insert
                before insert on trip_poi_selections
                when new.poi_id = '{PARIS_POI_CAFE_ID}'
                begin
                    select raise(abort, 'simulated failure');
                end;
                """,
            ),
        )
        session.commit()

    failing_client = TestClient(app, raise_server_exceptions=False)
    failed = failing_client.put(
        f"/api/v1/trips/{draft['id']}/shortlist",
        headers=headers,
        json={
            "items": [
                {"poi_id": PARIS_POI_SLUG_ONLY_ID, "selected_by_user": True},
                {"poi_id": PARIS_POI_CAFE_ID, "selected_by_user": True},
            ],
        },
    )
    assert failed.status_code == 500

    # Original shortlist was NOT deleted because delete + insert ran in one transaction.
    recheck = base_client.get(f"/api/v1/trips/{draft['id']}/shortlist", headers=headers)
    assert recheck.status_code == 200
    assert [item["poi_id"] for item in recheck.json()["items"]] == [PARIS_POI_MUSEUM_ID]


def test_shortlist_blocks_non_draft_and_other_users(client, db_session_factory):
    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    draft_a = _create_trip_draft(client, user_a, destination_id=PARIS_ID)
    _create_trip_draft(client, user_b, destination_id=PARIS_ID)

    seed = client.put(
        f"/api/v1/trips/{draft_a['id']}/shortlist",
        headers=headers_a,
        json={"items": [{"poi_id": PARIS_POI_MUSEUM_ID, "selected_by_user": True}]},
    )
    assert seed.status_code == 200

    # Cross-account isolation returns 404.
    assert (
        client.get(f"/api/v1/trips/{draft_a['id']}/shortlist", headers=headers_b).status_code == 404
    )
    assert (
        client.put(
            f"/api/v1/trips/{draft_a['id']}/shortlist",
            headers=headers_b,
            json={"items": []},
        ).status_code
        == 404
    )

    # Saved trips cannot edit their shortlist via PUT /shortlist, though GET remains readable.
    with db_session_factory() as session:
        session.execute(
            text("update trips set status = 'saved' where id = :tid"),
            {"tid": draft_a["id"]},
        )
        session.commit()

    assert (
        client.get(f"/api/v1/trips/{draft_a['id']}/shortlist", headers=headers_a).status_code == 200
    )
    conflict = client.put(
        f"/api/v1/trips/{draft_a['id']}/shortlist",
        headers=headers_a,
        json={"items": []},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"] == "conflict"


def test_openapi_documents_shortlist_endpoints_and_schemas():
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    assert "/api/v1/trips/{trip_id}/shortlist" in paths
    assert "get" in paths["/api/v1/trips/{trip_id}/shortlist"]
    assert "put" in paths["/api/v1/trips/{trip_id}/shortlist"]

    components = schema["components"]["schemas"]
    assert "TripShortlistItemInput" in components
    assert "TripShortlistUpdateRequest" in components
    assert "TripShortlistItem" in components
    assert "TripShortlistResponse" in components
