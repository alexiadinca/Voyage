"""Tests for VOY-134 destination review endpoints, audit logging, RLS, and seed export."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import settings  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from data.seed.export_destinations import (  # noqa: E402
    export_destinations_from_session,
    format_change_log_markdown,
)
from data.seed.seed_destinations import (  # noqa: E402
    load_catalog_seed,
    seed_destinations_to_session,
)

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

_SQLITE_SCHEMA = """
attach database ':memory:' as auth;

create table auth.users (
    id text primary key,
    email text,
    email_confirmed_at text,
    created_at text not null default current_timestamp
);

create table user_profiles (
    user_id text primary key,
    interest_scores text not null default '{}',
    profile_preferences text not null default '{}',
    onboarding_completed boolean not null default 0,
    is_admin boolean not null default 0,
    profile_revision integer not null default 0,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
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

create table destination_poi_coverage (
    destination_slug text primary key,
    destination_id text,
    usable_poi_count integer not null default 0,
    eligible_for_full_planning integer not null default 0,
    category_counts text not null default '{}',
    manual_verification_status text not null default 'pending'
);

create table destination_feature_changes (
    id text primary key,
    destination_id text not null references destinations (id) on delete cascade,
    field text not null,
    old_value real not null,
    new_value real not null,
    changed_by text,
    changed_at text not null default current_timestamp
);
"""


DEFAULT_ADMIN_ID = "00000000-0000-0000-0000-000000000001"


def _auth_headers(
    user_id: str | None = None, email: str = "reviewer@voyage.example"
) -> dict[str, str]:
    now = int(time.time())
    uid = user_id or DEFAULT_ADMIN_ID
    token = jwt.encode(
        {
            "sub": uid,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": email,
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _seed_user(
    session_factory: sessionmaker,
    user_id: str,
    *,
    email: str = "reviewer@voyage.example",
    is_admin: bool = True,
) -> None:
    with session_factory() as session:
        session.execute(
            text(
                "insert into auth.users (id, email, email_confirmed_at) "
                "values (:id, :email, '2026-12-01T10:00:00+00:00')"
            ),
            {"id": user_id, "email": email},
        )
        session.execute(
            text("insert into user_profiles (user_id, is_admin) values (:user_id, :is_admin)"),
            {"user_id": user_id, "is_admin": is_admin},
        )
        session.commit()


@pytest.fixture
def admin_db(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "admin_emails", "")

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
    records = load_catalog_seed()
    with session_factory() as session:
        seed_destinations_to_session(session, records)
    _seed_user(session_factory, DEFAULT_ADMIN_ID, is_admin=True)

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_admin_destination_endpoints_require_authentication(admin_db) -> None:
    client, _ = admin_db

    patch_resp = client.patch(
        "/api/v1/admin/destinations/paris/features",
        json={"culture_score": 0.95},
    )
    assert patch_resp.status_code == 401

    changes_resp = client.get("/api/v1/admin/destinations/changes")
    assert changes_resp.status_code == 401


def test_admin_destination_endpoints_return_403_for_non_admin(admin_db) -> None:
    client, session_factory = admin_db
    traveler_id = str(uuid4())
    _seed_user(
        session_factory,
        traveler_id,
        email="traveler@voyage.example",
        is_admin=False,
    )
    headers = _auth_headers(traveler_id, email="traveler@voyage.example")

    patch_resp = client.patch(
        "/api/v1/admin/destinations/paris/features",
        headers=headers,
        json={"culture_score": 0.95},
    )
    assert patch_resp.status_code == 403
    assert patch_resp.json()["error"] == "forbidden"

    changes_resp = client.get("/api/v1/admin/destinations/changes", headers=headers)
    assert changes_resp.status_code == 403
    assert changes_resp.json()["error"] == "forbidden"


def test_patch_destination_features_updates_typed_and_json_recalculates_and_logs(
    admin_db,
) -> None:
    client, session_factory = admin_db
    reviewer_id = str(uuid4())
    _seed_user(session_factory, reviewer_id, is_admin=True)

    before = client.get("/api/v1/destinations/bucharest").json()
    orig_culture = before["interest_scores"]["culture"]
    orig_food = before["affordability"]["daily_food_eur"]
    orig_std = before["affordability"]["accommodation_standard_eur"]
    orig_transport = before["affordability"]["daily_local_transport_eur"]

    response = client.patch(
        "/api/v1/admin/destinations/bucharest/features",
        headers=_auth_headers(reviewer_id),
        json={
            "culture_score": 0.72,
            "daily_food_eur": 40.0,
            "gastronomy_score": before["interest_scores"]["gastronomy"],
        },
    )
    assert response.status_code == 200
    body = response.json()

    expected_daily = round(orig_std + 40.0 + orig_transport, 2)
    assert body["destination"]["interest_scores"]["culture"] == 0.72
    assert body["destination"]["affordability"]["daily_food_eur"] == 40.0
    assert body["destination"]["affordability"]["indicative_daily_cost_eur"] == expected_daily

    # Unchanged field (gastronomy_score) must not produce a log entry.
    assert len(body["changes"]) == 2
    by_field = {c["field"]: c for c in body["changes"]}
    assert by_field["culture_score"]["old_value"] == orig_culture
    assert by_field["culture_score"]["new_value"] == 0.72
    assert by_field["culture_score"]["changed_by"] == reviewer_id
    assert by_field["daily_food_eur"]["old_value"] == orig_food
    assert by_field["daily_food_eur"]["new_value"] == 40.0

    # Verify persistence through GET /api/v1/destinations and both JSON copies in DB.
    public_list = client.get("/api/v1/destinations").json()["items"]
    bucharest_public = next(item for item in public_list if item["slug"] == "bucharest")
    assert bucharest_public["interest_scores"]["culture"] == 0.72
    assert bucharest_public["affordability"]["indicative_daily_cost_eur"] == expected_daily

    with session_factory() as session:
        row = session.execute(
            text(
                "select f.interest_category_scores, f.affordability_indicators, "
                "f.indicative_daily_cost_eur "
                "from destination_features f "
                "inner join destinations d on d.id = f.destination_id "
                "where d.slug = 'bucharest'"
            )
        ).fetchone()
        assert json.loads(row[0])["culture"] == 0.72
        afford_json = json.loads(row[1])
        assert afford_json["daily_food_eur"] == 40.0
        assert afford_json["indicative_daily_cost_eur"] == expected_daily
        assert float(row[2]) == expected_daily


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        ({"culture_score": 1.2}, 422),
        ({"crowding_index": -0.1}, 422),
        ({"daily_food_eur": 0}, 422),
        ({"daily_local_transport_eur": -5}, 422),
        ({"indicative_daily_cost_eur": 999}, 422),
        ({"accommodation_economy_eur": 500}, 422),
        ({"accommodation_standard_eur": 20, "accommodation_economy_eur": 50}, 422),
        ({"accommodation_premium_eur": 10}, 422),
        ({}, 422),
    ],
)
def test_patch_destination_features_rejects_invalid_values(
    admin_db,
    payload: dict,
    expected_status: int,
) -> None:
    client, _ = admin_db
    response = client.patch(
        "/api/v1/admin/destinations/paris/features",
        headers=_auth_headers(),
        json=payload,
    )
    assert response.status_code == expected_status
    assert response.json()["error"] == "validation_error"


def test_patch_unknown_destination_returns_404(admin_db) -> None:
    client, _ = admin_db
    response = client.patch(
        "/api/v1/admin/destinations/atlantis/features",
        headers=_auth_headers(),
        json={"culture_score": 0.5},
    )
    assert response.status_code == 404


def test_get_changes_returns_newest_first_and_filters_by_slug(admin_db) -> None:
    client, _ = admin_db
    headers = _auth_headers()

    r1 = client.patch(
        "/api/v1/admin/destinations/bucharest/features",
        headers=headers,
        json={"culture_score": 0.75},
    )
    assert r1.status_code == 200

    r2 = client.patch(
        "/api/v1/admin/destinations/paris/features",
        headers=headers,
        json={"crowding_index": 0.91},
    )
    assert r2.status_code == 200

    all_changes = client.get("/api/v1/admin/destinations/changes", headers=headers)
    assert all_changes.status_code == 200
    body = all_changes.json()
    assert body["total"] == 2
    assert body["items"][0]["destination_slug"] == "paris"
    assert body["items"][1]["destination_slug"] == "bucharest"

    filtered = client.get(
        "/api/v1/admin/destinations/changes",
        headers=headers,
        params={"slug": "bucharest"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["field"] == "culture_score"


def test_migration_enables_rls_without_client_policies() -> None:
    sql_path = (
        REPO_ROOT
        / "supabase"
        / "migrations"
        / "20261202220000_create_destination_feature_changes.sql"
    )
    sql = sql_path.read_text(encoding="utf-8")
    assert "alter table public.destination_feature_changes enable row level security;" in sql
    assert "create policy" not in sql.lower()


def test_export_destinations_updates_seed_writes_new_migration_and_renders_markdown(
    admin_db,
    tmp_path: Path,
) -> None:
    client, session_factory = admin_db
    headers = _auth_headers()

    patch_resp = client.patch(
        "/api/v1/admin/destinations/bucharest/features",
        headers=headers,
        json={"culture_score": 0.71, "daily_local_transport_eur": 10.0},
    )
    assert patch_resp.status_code == 200

    seed_copy = tmp_path / "destinations_v1.json"
    original_seed_text = (REPO_ROOT / "data" / "seed" / "destinations_v1.json").read_text(
        encoding="utf-8"
    )
    seed_copy.write_text(original_seed_text, encoding="utf-8")

    seed_sql_copy = tmp_path / "seed.sql"
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    applied_migration = migrations_dir / "20261201230500_seed_destination_catalog.sql"
    applied_migration.write_text("-- original applied migration\n", encoding="utf-8")

    with session_factory() as session:
        result = export_destinations_from_session(
            session,
            seed_path=seed_copy,
            write_sql=True,
            timestamp="20261202223000",
            seed_sql_path=seed_sql_copy,
            migrations_dir=migrations_dir,
        )

    assert result.updated_destinations == 1
    assert result.change_count == 2
    assert applied_migration.read_text(encoding="utf-8") == "-- original applied migration\n"
    assert (migrations_dir / "20261202223000_seed_destination_catalog.sql").exists()
    assert seed_sql_copy.exists()

    exported = json.loads(seed_copy.read_text(encoding="utf-8"))
    by_slug = {item["slug"]: item for item in exported}
    assert by_slug["bucharest"]["features"]["interest_scores"]["culture"] == 0.71
    assert by_slug["bucharest"]["features"]["daily_local_transport_eur"] == 10.0
    assert "| Bucharest | `culture_score` |" in result.changelog_markdown
    assert format_change_log_markdown([]) == "No logged destination feature changes."
