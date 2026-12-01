"""Database migration RLS policy assertions and optional live Postgres checks (VOY-50)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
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
                        "(destination_slug, osm_type, osm_id, name, category, latitude, "
                        "longitude, visit_duration_minutes) "
                        "values ('paris', 'node', 99999999, 'Test POI', 'museum', "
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
