"""Database migration RLS policy assertions and optional live Postgres checks (VOY-50)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.repositories.welcome_email_repository import (
    _RELEASE_SQL,
    _RESERVE_SQL,
    _VERIFIED_SQL,
    SQLAlchemyWelcomeEmailRepository,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "supabase" / "migrations"


def _read_migrations() -> dict[str, str]:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    assert files, f"No SQL migrations found in {MIGRATIONS_DIR}"
    return {path.name: path.read_text(encoding="utf-8") for path in files}


def _extract_policies(sql: str, table: str) -> list[tuple[str, str, str]]:
    """Return (policy_name, operation, roles_and_body) for policies created on a table."""
    pattern = re.compile(
        rf'create\s+policy\s+"([^"]+)"\s+on\s+{re.escape(table)}\s+for\s+'
        rf"(select|insert|update|delete|all)\b(.*?);",
        re.IGNORECASE | re.DOTALL,
    )
    return [(m.group(1), m.group(2).lower(), m.group(3)) for m in pattern.finditer(sql)]


def test_user_owned_tables_enable_rls_and_restrict_access_to_owner() -> None:
    migrations = _read_migrations()
    all_sql = "\n".join(migrations.values())

    user_profiles_sql = migrations["20261201120000_create_user_profiles.sql"]
    assert "user_id" in user_profiles_sql
    assert re.search(
        r"user_id\s+uuid\s+primary\s+key\s+references\s+auth\.users\s*\(id\)\s+on\s+delete\s+cascade",
        user_profiles_sql,
        re.IGNORECASE,
    )
    assert "alter table public.user_profiles enable row level security;" in user_profiles_sql

    onboarding_sql = migrations["20261201180000_onboarding_questionnaire_v1.sql"]
    assert (
        'drop policy if exists "Users can update their own profile" on public.user_profiles;'
        in onboarding_sql
    )

    dropped_names = {
        m.group(1)
        for m in re.finditer(
            r'drop\s+policy\s+(?:if\s+exists\s+)?"([^"]+)"\s+on\s+public\.user_profiles',
            all_sql,
            re.IGNORECASE,
        )
    }
    remaining_profile_policies = [
        policy
        for policy in _extract_policies(all_sql, "public.user_profiles")
        if policy[0] not in dropped_names
    ]
    assert len(remaining_profile_policies) == 1
    _, op, body = remaining_profile_policies[0]
    assert op == "select"
    assert "to authenticated" in body.lower()
    assert "auth.uid()) = user_id" in body.lower() or "auth.uid() = user_id" in body.lower()

    assert re.search(
        r"user_id\s+uuid\s+not\s+null\s+references\s+public\.user_profiles\s*\(user_id\)\s+on\s+delete\s+cascade",
        onboarding_sql,
        re.IGNORECASE,
    )
    assert "alter table public.profile_answers enable row level security;" in onboarding_sql

    answer_policies = _extract_policies(all_sql, "public.profile_answers")
    assert len(answer_policies) == 1
    _, ans_op, ans_body = answer_policies[0]
    assert ans_op == "select"
    assert "to authenticated" in ans_body.lower()
    assert "auth.uid()) = user_id" in ans_body.lower() or "auth.uid() = user_id" in ans_body.lower()


def test_welcome_sent_at_column_is_protected_by_trigger_and_repository_sql() -> None:
    migrations = _read_migrations()
    welcome_sql = migrations["20261201190000_add_welcome_email.sql"]

    assert "create function public.protect_welcome_sent_at()" in welcome_sql
    assert "current_user in ('anon', 'authenticated')" in welcome_sql
    assert "new.welcome_sent_at is distinct from old.welcome_sent_at" in welcome_sql
    assert "before update on public.user_profiles" in welcome_sql
    assert "execute function public.protect_welcome_sent_at();" in welcome_sql

    assert ":user_id" in _RESERVE_SQL
    assert "profile.welcome_sent_at is null" in _RESERVE_SQL
    assert "account.email_confirmed_at is not null" in _RESERVE_SQL
    assert ":user_id" in _RELEASE_SQL
    assert ":user_id" in _VERIFIED_SQL


@pytest.mark.parametrize(
    "table",
    [
        "public.points_of_interest",
        "public.destination_poi_coverage",
        "public.destinations",
        "public.destination_features",
        "public.destination_monthly_climate",
    ],
)
def test_catalog_tables_are_publicly_readable_and_writable_only_by_privileged_roles(
    table: str,
) -> None:
    all_sql = "\n".join(_read_migrations().values())
    assert f"alter table {table} enable row level security;" in all_sql

    policies = _extract_policies(all_sql, table)
    assert policies, f"Expected at least one RLS policy on {table}"
    for _, op, body in policies:
        assert op == "select", f"Unexpected client write policy ({op}) on catalog table {table}"
        assert "to anon, authenticated" in body.lower()


@pytest.fixture
def pg_session():
    db_url = os.environ.get("TEST_POSTGRES_URL")
    if not db_url:
        pytest.skip("Set TEST_POSTGRES_URL to run live PostgreSQL RLS policy tests.")

    engine = create_engine(db_url)
    connection = engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, autoflush=False, expire_on_commit=False)
    session = session_factory()

    user_a = uuid4()
    user_b = uuid4()

    session.execute(
        text(
            """
            insert into auth.users (
                id, instance_id, aud, role, email, encrypted_password,
                email_confirmed_at, raw_app_meta_data, raw_user_meta_data, created_at, updated_at
            ) values (
                :id, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
                :email, 'not-a-real-hash', now(),
                '{"provider":"email","providers":["email"]}'::jsonb,
                '{"first_name":"Ana"}'::jsonb, now(), now()
            )
            """
        ),
        {"id": str(user_a), "email": f"{user_a}@example.com"},
    )
    session.execute(
        text(
            """
            insert into auth.users (
                id, instance_id, aud, role, email, encrypted_password,
                email_confirmed_at, raw_app_meta_data, raw_user_meta_data, created_at, updated_at
            ) values (
                :id, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
                :email, 'not-a-real-hash', null,
                '{"provider":"email","providers":["email"]}'::jsonb,
                '{"first_name":"Bogdan"}'::jsonb, now(), now()
            )
            """
        ),
        {"id": str(user_b), "email": f"{user_b}@example.com"},
    )
    session.execute(
        text(
            """
            insert into public.profile_answers (
                user_id, questionnaire_version, question_id, option_id
            )
            values (:ua, 1, 'Q01', 'A05'), (:ub, 1, 'Q01', 'A01')
            """
        ),
        {"ua": str(user_a), "ub": str(user_b)},
    )
    session.flush()

    try:
        yield session, user_a, user_b
    finally:
        session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()


def _impersonate(session, role: str, user_id: str | None = None) -> None:
    session.execute(text(f"set local role {role}"))
    claims = {"role": role}
    if user_id is not None:
        claims["sub"] = user_id
    session.execute(
        text("select set_config('request.jwt.claims', :claims, true)"),
        {"claims": json.dumps(claims)},
    )


def test_postgres_rls_isolates_user_profiles_and_profile_answers_between_accounts(
    pg_session,
) -> None:
    session, user_a, user_b = pg_session

    count = session.execute(
        text("select count(*) from public.user_profiles where user_id in (:a, :b)"),
        {"a": str(user_a), "b": str(user_b)},
    ).scalar_one()
    assert count == 2

    with session.begin_nested():
        _impersonate(session, "authenticated", str(user_a))
        visible_profiles = [
            str(r[0])
            for r in session.execute(text("select user_id from public.user_profiles")).fetchall()
        ]
        visible_answers = [
            str(r[0])
            for r in session.execute(text("select user_id from public.profile_answers")).fetchall()
        ]
        assert visible_profiles == [str(user_a)]
        assert visible_answers == [str(user_a)]

        with pytest.raises(ProgrammingError):
            session.execute(
                text("update public.user_profiles set culture_score = 0.9 where user_id = :b"),
                {"b": str(user_b)},
            )

    with session.begin_nested():
        _impersonate(session, "authenticated", str(user_a))
        with pytest.raises(ProgrammingError):
            session.execute(
                text(
                    "insert into public.profile_answers "
                    "(user_id, questionnaire_version, question_id, option_id) "
                    "values (:b, 1, 'Q02', 'A01')"
                ),
                {"b": str(user_b)},
            )

    with session.begin_nested():
        _impersonate(session, "anon")
        try:
            anon_profiles = session.execute(
                text("select user_id from public.user_profiles")
            ).fetchall()
            assert anon_profiles == []
        except ProgrammingError:
            pass


def test_postgres_rls_blocks_catalog_writes_for_authenticated_and_anon(pg_session) -> None:
    session, user_a, _ = pg_session

    for role, uid in [("authenticated", str(user_a)), ("anon", None)]:
        with session.begin_nested():
            _impersonate(session, role, uid)
            rows = session.execute(text("select count(*) from public.destinations")).scalar_one()
            assert rows >= 0
            with pytest.raises(ProgrammingError):
                session.execute(
                    text(
                        "insert into public.destinations "
                        "(slug, city, country, primary_category, latitude, longitude, "
                        "timezone, description) "
                        "values ('test-slug', 'Test', 'Testland', 'city_break_cultural', "
                        "0, 0, 'UTC', 'Test')"
                    )
                )

        with session.begin_nested():
            _impersonate(session, role, uid)
            with pytest.raises(ProgrammingError):
                session.execute(
                    text(
                        "insert into public.points_of_interest "
                        "(destination_slug, source_id, osm_type, osm_id, name, category, latitude, "
                        "longitude, visit_duration_minutes) "
                        "values ('paris', 'node/99999999', 'node', 99999999, 'Test POI', 'museum', "
                        "48.8, 2.3, 60)"
                    )
                )


def test_postgres_welcome_email_repository_enforces_one_time_send_for_verified_users(
    pg_session,
) -> None:
    session, user_a, user_b = pg_session
    repo = SQLAlchemyWelcomeEmailRepository(session)

    assert repo.is_email_verified(user_a) is True
    assert repo.is_email_verified(user_b) is False

    assert repo.reserve(user_b) is None
    assert repo.reserve(user_a) == f"{user_a}@example.com"
    assert repo.reserve(user_a) is None

    repo.release(user_a)
    assert repo.reserve(user_a) == f"{user_a}@example.com"


_RATINGS_MIGRATION = "20261202233000_create_destination_ratings_and_ml_examples.sql"


def test_destination_ratings_are_owner_readable_and_have_no_client_writes() -> None:
    migrations = _read_migrations()
    assert (
        "alter table public.destination_ratings enable row level security;"
        in migrations[_RATINGS_MIGRATION]
    )

    policies = _extract_policies("\n".join(migrations.values()), "public.destination_ratings")
    assert len(policies) == 1
    _, op, body = policies[0]
    assert op == "select"
    assert "to authenticated" in body.lower()
    assert "auth.uid()) = user_id" in body.lower()


def test_ml_examples_have_rls_without_policies_and_only_the_destination_foreign_key() -> None:
    migrations = _read_migrations()
    sql = migrations[_RATINGS_MIGRATION]
    assert "alter table public.ml_destination_examples enable row level security;" in sql
    assert not _extract_policies("\n".join(migrations.values()), "public.ml_destination_examples")

    table_match = re.search(
        r"create table public\.ml_destination_examples \((.*?)\n\);", sql, re.DOTALL
    )
    assert table_match is not None
    references = re.findall(r"references\s+(\S+)\s*\(id\)\s+on delete (\w+)", table_match.group(1))
    assert references == [("public.destinations", "restrict")]


@pytest.fixture
def rating_session(pg_session):
    """Live session with two users and six temporary catalog destinations."""
    session, user_a, user_b = pg_session
    destinations = [uuid4() for _ in range(6)]
    for destination_id in destinations:
        session.execute(
            text(
                "insert into public.destinations (id, slug, city, country, primary_category, "
                "latitude, longitude, timezone, description) values (:id, :slug, 'Test', "
                "'Testland', 'city_break_cultural', 0, 0, 'UTC', 'Test')"
            ),
            {"id": str(destination_id), "slug": f"test-{destination_id}"},
        )
    return session, user_a, user_b, destinations


def _insert_rating(
    session, user_id, destination_id, answer, stars=None, season=None, top_rank=None
) -> None:
    session.execute(
        text(
            "insert into public.destination_ratings "
            "(user_id, destination_id, answer, stars, season, top_rank) "
            "values (:user_id, :destination_id, :answer, :stars, :season, :top_rank)"
        ),
        {
            "user_id": str(user_id),
            "destination_id": str(destination_id),
            "answer": answer,
            "stars": stars,
            "season": season,
            "top_rank": top_rank,
        },
    )


def _insert_example(session, user_id, destination_id, **overrides) -> None:
    values: dict[str, object] = {
        "user_id": str(user_id),
        "destination_id": str(destination_id),
        "destination_slug": "test",
        "profile_revision": 1,
        "questionnaire_version": 1,
        "user_travel_pace": "balanced",
        "user_climate_preference": "warm",
        "user_comfort_preference": "standard",
        "user_preferred_environment": "mixed",
        "user_crowd_tolerance": "medium",
        "user_planning_style": "flexible",
        "dest_primary_category": "city_break_cultural",
        "dest_crowding_index": 0.5,
        "dest_indicative_daily_cost_eur": 100,
        "dest_accommodation_economy_eur": 40,
        "dest_accommodation_standard_eur": 60,
        "dest_accommodation_premium_eur": 90,
        "dest_daily_food_eur": 30,
        "dest_daily_local_transport_eur": 10,
        "dest_year_avg_temp_c": 15.1234,
        "dest_year_avg_rainy_days": 8.5,
        "answer": "no_opinion",
        "label_version": 1,
    }
    for dimension in (
        "culture",
        "nature",
        "adventure",
        "relaxation",
        "gastronomy",
        "nightlife",
        "beach",
        "winter_sports",
    ):
        values[f"user_{dimension}_score"] = 0.5
        values[f"dest_{dimension}_score"] = 0.5
    values.update(overrides)
    session.execute(
        text(
            f"insert into public.ml_destination_examples ({', '.join(values)}) "
            f"values ({', '.join(f':{name}' for name in values)})"
        ),
        values,
    )


@pytest.mark.parametrize(
    ("answer", "stars", "season", "top_rank"),
    [
        ("visited", 1, None, None),
        ("visited", 5, "winter", 1),
        ("want_to_go", None, None, 5),
        ("not_for_me", None, None, None),
        ("no_opinion", None, None, None),
    ],
)
def test_postgres_destination_ratings_accept_valid_states(
    rating_session, answer, stars, season, top_rank
) -> None:
    session, user_a, _, destinations = rating_session
    _insert_rating(session, user_a, destinations[0], answer, stars, season, top_rank)


@pytest.mark.parametrize(
    ("answer", "stars", "season", "top_rank"),
    [
        ("loved_it", None, None, None),
        ("visited", None, None, None),
        ("visited", 0, None, None),
        ("visited", 6, None, None),
        ("visited", 4, "monsoon", None),
        ("want_to_go", 4, None, None),
        ("want_to_go", None, "summer", None),
        ("no_opinion", 3, None, None),
        ("want_to_go", None, None, 0),
        ("want_to_go", None, None, 6),
        ("not_for_me", None, None, 1),
        ("no_opinion", None, None, 1),
    ],
)
def test_postgres_destination_ratings_reject_invalid_states(
    rating_session, answer, stars, season, top_rank
) -> None:
    session, user_a, _, destinations = rating_session
    with pytest.raises(IntegrityError), session.begin_nested():
        _insert_rating(session, user_a, destinations[0], answer, stars, season, top_rank)


def test_postgres_top_ranks_are_unique_per_user_and_swappable(rating_session) -> None:
    session, user_a, user_b, destinations = rating_session
    for rank, destination_id in enumerate(destinations[:2], start=1):
        _insert_rating(session, user_a, destination_id, "want_to_go", top_rank=rank)
    _insert_rating(session, user_b, destinations[0], "want_to_go", top_rank=1)

    # One row at a time, so both rows briefly hold the same rank.
    for rank, destination_id in ((2, destinations[0]), (1, destinations[1])):
        session.execute(
            text(
                "update public.destination_ratings set top_rank = :rank "
                "where user_id = :user_id and destination_id = :destination_id"
            ),
            {"rank": rank, "user_id": str(user_a), "destination_id": str(destination_id)},
        )
    session.execute(text("set constraints all immediate"))

    with pytest.raises(IntegrityError), session.begin_nested():
        _insert_rating(session, user_a, destinations[2], "want_to_go", top_rank=1)


def test_postgres_ratings_rls_isolates_users_and_blocks_client_writes(rating_session) -> None:
    session, user_a, user_b, destinations = rating_session
    _insert_rating(session, user_a, destinations[0], "want_to_go")
    _insert_rating(session, user_b, destinations[1], "want_to_go")

    with session.begin_nested() as savepoint:
        _impersonate(session, "authenticated", str(user_a))
        rows = session.execute(text("select user_id from public.destination_ratings")).fetchall()
        assert [str(row[0]) for row in rows] == [str(user_a)]
        # Even the user's own row cannot be written from the client.
        with pytest.raises(ProgrammingError), session.begin_nested():
            _insert_rating(session, user_a, destinations[2], "want_to_go")
        updated = session.execute(
            text("update public.destination_ratings set answer = 'no_opinion'")
        )
        assert updated.rowcount == 0
        savepoint.rollback()


@pytest.mark.parametrize("role", ["authenticated", "anon"])
def test_postgres_ml_examples_are_hidden_from_clients(rating_session, role) -> None:
    session, user_a, _, destinations = rating_session
    _insert_example(session, user_a, destinations[0])

    with session.begin_nested() as savepoint:
        _impersonate(session, role, str(user_a))
        with pytest.raises(ProgrammingError), session.begin_nested():
            session.execute(text("select * from public.ml_destination_examples"))
        savepoint.rollback()


@pytest.mark.parametrize(
    "overrides",
    [
        {"answer": "no_opinion", "label": 15, "sample_weight": 0.5, "label_source": "wish"},
        {"answer": "want_to_go", "label": 65},
        {"answer": "want_to_go", "label": 101, "sample_weight": 0.5, "label_source": "wish"},
        {"answer": "visited", "label": 50, "sample_weight": 1, "label_source": "visit"},
        {"answer": "visited", "stars": 3, "season": "summer"},
        {"answer": "visited", "stars": 3, "season_avg_temp_c": 20, "season_avg_rainy_days": 3},
        {"answer": "not_for_me", "top_rank": 1},
        {"label_version": None},
        {"dest_year_avg_temp_c": None},
    ],
)
def test_postgres_ml_examples_reject_inconsistent_rows(rating_session, overrides) -> None:
    session, user_a, _, destinations = rating_session
    with pytest.raises(IntegrityError), session.begin_nested():
        _insert_example(session, user_a, destinations[0], **overrides)


def test_postgres_deletes_cascade_to_ratings_but_not_to_examples(rating_session) -> None:
    session, user_a, _, destinations = rating_session
    _insert_rating(session, user_a, destinations[0], "want_to_go")
    _insert_example(session, user_a, destinations[0])
    _insert_rating(session, user_a, destinations[1], "want_to_go")

    count_ratings = text("select count(*) from public.destination_ratings where user_id = :user_id")
    params = {"user_id": str(user_a)}

    # A destination that has examples cannot be deleted; one without them cascades.
    with pytest.raises(IntegrityError), session.begin_nested():
        session.execute(
            text("delete from public.destinations where id = :id"), {"id": str(destinations[0])}
        )
    session.execute(
        text("delete from public.destinations where id = :id"), {"id": str(destinations[1])}
    )
    assert session.execute(count_ratings, params).scalar_one() == 1

    session.execute(text("delete from auth.users where id = :user_id"), params)
    assert session.execute(count_ratings, params).scalar_one() == 0
    assert (
        session.execute(
            text("select count(*) from public.ml_destination_examples where user_id = :user_id"),
            params,
        ).scalar_one()
        == 1
    )


_CURATED_POI_MIGRATION = "20261203231500_extend_points_of_interest_curated.sql"
_DROP_PRICE_LEVEL_MIGRATION = "20261204024000_drop_poi_price_level.sql"


def test_drop_poi_price_level_migration_removes_column() -> None:
    migrations = _read_migrations()
    sql = migrations[_DROP_PRICE_LEVEL_MIGRATION].lower()
    assert "alter table public.points_of_interest" in sql
    assert "drop column if exists price_level" in sql


def test_curated_poi_migration_adds_columns_relaxes_osm_and_updates_unique_key() -> None:
    migrations = _read_migrations()
    sql = migrations[_CURATED_POI_MIGRATION].lower()

    for column in (
        "source_id",
        "price_level",
        "rating",
        "review_count",
        "popularity_score",
        "is_hidden_gem",
        "wikidata_id",
        "wikipedia_url",
        "google_maps_url",
        "image_url",
        "image_attribution",
    ):
        assert f"add column {column}" in sql

    assert "alter column osm_type drop not null" in sql
    assert "alter column osm_id drop not null" in sql
    assert "unique (destination_slug, source, source_id)" in sql
    assert (
        "source = 'openstreetmap_overpass' and osm_type is not null and osm_id is not null"
        in sql
    )


def test_postgres_curated_poi_constraints_and_idempotent_upsert(pg_session) -> None:
    session, _, _ = pg_session
    slug = f"test-poi-{uuid4().hex[:8]}"
    dest_id = uuid4()
    session.execute(
        text(
            "insert into public.destinations (id, slug, city, country, primary_category, "
            "latitude, longitude, timezone, description) values (:id, :slug, 'Test', "
            "'Testland', 'city_break_cultural', 44.43, 26.10, 'UTC', 'Test')"
        ),
        {"id": str(dest_id), "slug": slug},
    )

    # Google row succeeds without osm_type/osm_id.
    google_id = session.execute(
        text(
            "insert into public.points_of_interest ("
            "destination_id, destination_slug, source, source_id, name, category, "
            "latitude, longitude, visit_duration_minutes, rating, "
            "review_count, popularity_score, is_hidden_gem, google_maps_url"
            ") values ("
            ":dest_id, :slug, 'google_maps', 'ChIJtest1', 'Test Bistro', 'restaurant', "
            "44.43, 26.10, 75, 4.6, 120, 0.8250, true, 'https://maps.google.com/?cid=1'"
            ") returning id::text"
        ),
        {"dest_id": str(dest_id), "slug": slug},
    ).scalar_one()

    # Duplicate (destination_slug, source, source_id) is rejected.
    with pytest.raises(IntegrityError), session.begin_nested():
        session.execute(
            text(
                "insert into public.points_of_interest ("
                "destination_slug, source, source_id, name, category, "
                "latitude, longitude, visit_duration_minutes"
                ") values ("
                ":slug, 'google_maps', 'ChIJtest1', 'Dup Bistro', 'restaurant', "
                "44.43, 26.10, 75"
                ")"
            ),
            {"slug": slug},
        )

    # OSM row without osm_type/osm_id is rejected.
    with pytest.raises(IntegrityError), session.begin_nested():
        session.execute(
            text(
                "insert into public.points_of_interest ("
                "destination_slug, source, source_id, name, category, "
                "latitude, longitude, visit_duration_minutes"
                ") values ("
                ":slug, 'openstreetmap_overpass', 'way/123', 'Broken Sight', 'landmark', "
                "44.43, 26.10, 45"
                ")"
            ),
            {"slug": slug},
        )

    # Updating on conflict preserves row id.
    updated_id = session.execute(
        text(
            "insert into public.points_of_interest ("
            "destination_id, destination_slug, source, source_id, name, category, "
            "latitude, longitude, visit_duration_minutes, rating"
            ") values ("
            ":dest_id, :slug, 'google_maps', 'ChIJtest1', 'Test Bistro Renamed', 'restaurant', "
            "44.43, 26.10, 75, 4.7"
            ") on conflict (destination_slug, source, source_id) do update set "
            "name = excluded.name, rating = excluded.rating returning id::text"
        ),
        {"dest_id": str(dest_id), "slug": slug},
    ).scalar_one()
    assert updated_id == google_id
