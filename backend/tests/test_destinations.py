"""Automated tests for the VOY-17 / VOY-61 / VOY-62 destination catalog and API."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from data.importers.destination_bounds import ALL_DESTINATIONS  # noqa: E402
from data.seed.seed_destinations import (  # noqa: E402
    SUPABASE_SEED_SQL_PATH,
    latest_seed_migration_path,
    load_catalog_seed,
    render_seed_sql,
    seed_destinations_to_session,
    validate_catalog_seed,
)

_SQLITE_SCHEMA = """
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
"""


@pytest.fixture
def seeded_db():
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
        session.execute(
            text(
                """
                insert into destination_poi_coverage (
                    destination_slug, usable_poi_count, eligible_for_full_planning,
                    category_counts, manual_verification_status
                ) values
                (:slug1, 21194, 1, :cats1, 'verified'),
                (:slug2, 12, 0, :cats2, 'pending')
                """
            ),
            {
                "slug1": "paris",
                "cats1": json.dumps({"museum": 710, "restaurant": 10731}),
                "slug2": "bansko",
                "cats2": json.dumps({"restaurant": 12}),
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
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_seed_catalog_has_all_35_destinations_and_valid_metadata() -> None:
    records = load_catalog_seed()
    validate_catalog_seed(records)

    slugs = {dest.slug for dest in records}
    assert len(slugs) == 35
    assert {"bucharest", "mamaia", "poiana-brasov"}.issubset(slugs)
    assert {"ibiza", "tenerife", "mykonos", "miami", "punta-cana"}.issubset(slugs)


def test_seed_catalog_matches_existing_destination_bounds_slugs_and_centers() -> None:
    by_slug = {dest.slug: dest for dest in load_catalog_seed()}
    for bounds in ALL_DESTINATIONS:
        assert bounds.slug in by_slug
        seeded = by_slug[bounds.slug]
        assert seeded.primary_category == bounds.primary_category
        assert abs(seeded.latitude - bounds.center_lat) < 0.01
        assert abs(seeded.longitude - bounds.center_lon) < 0.01


def test_generated_sql_files_stay_in_sync_with_seed_json() -> None:
    expected_sql = render_seed_sql(load_catalog_seed())
    assert SUPABASE_SEED_SQL_PATH.read_text(encoding="utf-8") == expected_sql
    assert latest_seed_migration_path().read_text(encoding="utf-8") == expected_sql


def test_seeding_is_idempotent_and_preserves_destination_ids(seeded_db) -> None:
    _, session_factory = seeded_db
    records = load_catalog_seed()

    with session_factory() as session:
        before_ids = dict(
            session.execute(text("select slug, id from destinations order by slug")).fetchall()
        )
        seed_destinations_to_session(session, records)
        after_ids = dict(
            session.execute(text("select slug, id from destinations order by slug")).fetchall()
        )
        dest_count = session.execute(text("select count(*) from destinations")).scalar_one()
        feat_count = session.execute(text("select count(*) from destination_features")).scalar_one()
        climate_count = session.execute(
            text("select count(*) from destination_monthly_climate")
        ).scalar_one()

    assert before_ids == after_ids
    assert dest_count == 35
    assert feat_count == 35
    assert climate_count == 35 * 12


def test_list_destinations_returns_all_35_with_scores_and_eligibility(seeded_db) -> None:
    client, _ = seeded_db
    response = client.get("/api/v1/destinations")
    assert response.status_code == 200

    body = response.json()
    assert body["total"] == 35
    assert len(body["items"]) == 35

    by_slug = {item["slug"]: item for item in body["items"]}
    paris = by_slug["paris"]
    assert paris["city"] == "Paris"
    assert paris["primary_category"] == "city_break_cultural"
    assert set(paris["interest_scores"].keys()) == {
        "culture",
        "nature",
        "adventure",
        "relaxation",
        "gastronomy",
        "nightlife",
        "beach",
        "winter_sports",
    }
    assert paris["planning_eligibility"] == {
        "eligible_for_full_planning": True,
        "usable_poi_count": 21194,
        "category_counts": {"museum": 710, "restaurant": 10731},
        "manual_verification_status": "verified",
    }

    tenerife = by_slug["tenerife"]
    assert tenerife["planning_eligibility"] == {
        "eligible_for_full_planning": False,
        "usable_poi_count": 0,
        "category_counts": {},
        "manual_verification_status": "pending",
    }


def test_list_destinations_supports_filters(seeded_db) -> None:
    client, _ = seeded_db

    eligible = client.get("/api/v1/destinations", params={"eligible_only": True})
    assert eligible.status_code == 200
    assert eligible.json()["total"] == 1
    assert eligible.json()["items"][0]["slug"] == "paris"

    beach = client.get("/api/v1/destinations", params={"category": "beach_seaside"})
    assert beach.status_code == 200
    assert beach.json()["total"] == 11

    romania = client.get("/api/v1/destinations", params={"search": "Romania"})
    assert romania.status_code == 200
    assert [item["slug"] for item in romania.json()["items"]] == [
        "bucharest",
        "mamaia",
        "poiana-brasov",
    ]

    invalid_category = client.get("/api/v1/destinations", params={"category": "invalid"})
    assert invalid_category.status_code == 422


def test_read_destination_by_slug_returns_climate_or_404(seeded_db) -> None:
    client, _ = seeded_db

    found = client.get("/api/v1/destinations/Paris")
    assert found.status_code == 200
    detail = found.json()
    assert detail["slug"] == "paris"
    assert [row["month"] for row in detail["monthly_climate"]] == list(range(1, 13))

    missing = client.get("/api/v1/destinations/unknown-city")
    assert missing.status_code == 404
    assert missing.json() == {
        "error": "not_found",
        "message": "Destination 'unknown-city' was not found.",
        "details": [],
    }


def test_openapi_documents_destination_endpoints() -> None:
    response = TestClient(app).get("/api/v1/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/destinations" in paths
    assert "/api/v1/destinations/{slug}" in paths
