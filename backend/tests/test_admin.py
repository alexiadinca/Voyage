"""Admin panel API, bootstrap promotion, and Supabase Auth deletion tests (VOY-133)."""

from __future__ import annotations

import time
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.admin import get_auth_user_deleter
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.repositories.admin_repository import SQLAlchemyAdminRepository
from app.services import supabase_admin
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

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

create table ml_destination_examples (
    id integer primary key autoincrement,
    user_id text not null
);
"""


def _make_token(user_id: str, email: str | None = None) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": email or f"{user_id}@example.com",
            "user_metadata": {"first_name": "Tester"},
        },
        JWT_SECRET,
        algorithm="HS256",
    )


def _auth_headers(user_id: str, email: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user_id, email=email)}"}


def _complete_answers(interest_opt: str = "A04", pref_opt: str = "A02") -> dict[str, str]:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return {q.id: interest_opt if q.kind == "interest" else pref_opt for q in definition.questions}


def _seed_user(
    session_factory: sessionmaker,
    user_id: str,
    email: str,
    *,
    verified: bool = True,
    is_admin: bool = False,
    created_at: str = "2026-12-01T10:00:00+00:00",
    create_profile: bool = True,
) -> None:
    with session_factory() as session:
        session.execute(
            text(
                "insert into auth.users (id, email, email_confirmed_at, created_at) "
                "values (:id, :email, :confirmed_at, :created_at)"
            ),
            {
                "id": user_id,
                "email": email,
                "confirmed_at": "2026-12-01T10:05:00+00:00" if verified else None,
                "created_at": created_at,
            },
        )
        if create_profile:
            session.execute(
                text("insert into user_profiles (user_id, is_admin) values (:id, :is_admin)"),
                {"id": user_id, "is_admin": is_admin},
            )
        session.commit()


@pytest.fixture
def admin_env(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "supabase_service_role_key", "service-role-secret")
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
    deleted_ids: list[UUID] = []

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    def _fake_delete_auth_user(user_id: UUID) -> None:
        deleted_ids.append(user_id)
        with session_factory() as session:
            session.execute(
                text("delete from profile_answers where user_id = :uid"), {"uid": str(user_id)}
            )
            session.execute(
                text("delete from user_profiles where user_id = :uid"), {"uid": str(user_id)}
            )
            session.execute(text("delete from auth.users where id = :uid"), {"uid": str(user_id)})
            session.commit()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_auth_user_deleter] = lambda: _fake_delete_auth_user

    try:
        yield TestClient(app), session_factory, deleted_ids
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_admin_endpoints_require_authentication(admin_env):
    client, _, _ = admin_env
    target = str(uuid4())

    assert client.get("/api/v1/admin/users").status_code == 401
    assert client.get(f"/api/v1/admin/users/{target}").status_code == 401
    assert (
        client.put(f"/api/v1/admin/users/{target}/admin", json={"is_admin": True}).status_code
        == 401
    )
    assert client.delete(f"/api/v1/admin/users/{target}").status_code == 401


def test_non_admin_gets_403_on_every_admin_endpoint_and_revocation_takes_effect_immediately(
    admin_env,
):
    client, session_factory, deleted_ids = admin_env
    user_id = str(uuid4())
    target_id = str(uuid4())
    _seed_user(session_factory, user_id, "traveler@example.com", is_admin=False)
    _seed_user(session_factory, target_id, "other@example.com", is_admin=False)

    headers = _auth_headers(user_id, "traveler@example.com")

    for method, url, kwargs in [
        ("GET", "/api/v1/admin/users", {}),
        ("GET", f"/api/v1/admin/users/{target_id}", {}),
        ("PUT", f"/api/v1/admin/users/{target_id}/admin", {"json": {"is_admin": True}}),
        ("DELETE", f"/api/v1/admin/users/{target_id}", {}),
    ]:
        response = client.request(method, url, headers=headers, **kwargs)
        assert response.status_code == 403
        assert response.json()["error"] == "forbidden"

    assert deleted_ids == []

    # Grant admin in DB -> immediate access; revoke in DB -> immediate 403 on next request.
    with session_factory() as session:
        session.execute(
            text("update user_profiles set is_admin = 1 where user_id = :uid"),
            {"uid": user_id},
        )
        session.commit()

    assert client.get("/api/v1/admin/users", headers=headers).status_code == 200

    with session_factory() as session:
        session.execute(
            text("update user_profiles set is_admin = 0 where user_id = :uid"),
            {"uid": user_id},
        )
        session.commit()

    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403


def test_list_users_and_user_detail(admin_env):
    client, session_factory, _ = admin_env
    admin_id = str(uuid4())
    completed_user_id = str(uuid4())
    unverified_user_id = str(uuid4())

    _seed_user(
        session_factory,
        admin_id,
        "admin@example.com",
        verified=True,
        is_admin=True,
        created_at="2026-12-02T12:00:00+00:00",
    )
    _seed_user(
        session_factory,
        completed_user_id,
        "completed@example.com",
        verified=True,
        is_admin=False,
        created_at="2026-12-01T09:00:00+00:00",
    )
    _seed_user(
        session_factory,
        unverified_user_id,
        "pending@example.com",
        verified=False,
        is_admin=False,
        created_at="2026-11-30T08:00:00+00:00",
        create_profile=False,
    )

    put_resp = client.put(
        "/api/v1/profile",
        headers=_auth_headers(completed_user_id, "completed@example.com"),
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A05", "A03"),
        },
    )
    assert put_resp.status_code == 200

    admin_headers = _auth_headers(admin_id, "admin@example.com")
    list_resp = client.get("/api/v1/admin/users", headers=admin_headers)
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["total"] == 3
    by_email = {item["email"]: item for item in body["users"]}

    assert by_email["admin@example.com"]["is_admin"] is True
    assert by_email["admin@example.com"]["email_verified"] is True
    assert by_email["admin@example.com"]["onboarding_completed"] is False

    assert by_email["completed@example.com"]["is_admin"] is False
    assert by_email["completed@example.com"]["email_verified"] is True
    assert by_email["completed@example.com"]["onboarding_completed"] is True

    assert by_email["pending@example.com"]["is_admin"] is False
    assert by_email["pending@example.com"]["email_verified"] is False
    assert by_email["pending@example.com"]["onboarding_completed"] is False

    detail_completed = client.get(
        f"/api/v1/admin/users/{completed_user_id}",
        headers=admin_headers,
    )
    assert detail_completed.status_code == 200
    detail_json = detail_completed.json()
    assert detail_json["onboarding_completed"] is True
    assert detail_json["questionnaire_version"] == CURRENT_QUESTIONNAIRE_VERSION
    assert detail_json["completed_at"] is not None
    assert len(detail_json["interest_scores"]) == 8
    assert detail_json["interest_scores"]["culture"] == 1.0
    assert len(detail_json["travel_preferences"]) == 4
    assert detail_json["travel_preferences"]["travel_pace"] == "active"

    detail_incomplete = client.get(
        f"/api/v1/admin/users/{unverified_user_id}",
        headers=admin_headers,
    )
    assert detail_incomplete.status_code == 200
    inc_json = detail_incomplete.json()
    assert inc_json["onboarding_completed"] is False
    assert inc_json["interest_scores"] is None
    assert inc_json["travel_preferences"] is None
    assert inc_json["completed_at"] is None

    missing_resp = client.get(f"/api/v1/admin/users/{uuid4()}", headers=admin_headers)
    assert missing_resp.status_code == 404


def test_grant_and_revoke_admin_rights_and_reject_self_change(admin_env):
    client, session_factory, _ = admin_env
    admin_id = str(uuid4())
    other_id = str(uuid4())
    _seed_user(session_factory, admin_id, "admin@example.com", is_admin=True)
    _seed_user(
        session_factory, other_id, "member@example.com", is_admin=False, create_profile=False
    )

    headers = _auth_headers(admin_id, "admin@example.com")

    # Cannot remove or change own admin rights.
    for is_admin_flag in (False, True):
        self_resp = client.put(
            f"/api/v1/admin/users/{admin_id}/admin",
            headers=headers,
            json={"is_admin": is_admin_flag},
        )
        assert self_resp.status_code == 409
        assert self_resp.json()["error"] == "conflict"

    # Grant admin rights to another user.
    grant_resp = client.put(
        f"/api/v1/admin/users/{other_id}/admin",
        headers=headers,
        json={"is_admin": True},
    )
    assert grant_resp.status_code == 200
    assert grant_resp.json() == {"user_id": other_id, "is_admin": True}

    # Revoke admin rights from another admin.
    revoke_resp = client.put(
        f"/api/v1/admin/users/{other_id}/admin",
        headers=headers,
        json={"is_admin": False},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json() == {"user_id": other_id, "is_admin": False}

    # Unknown user returns 404.
    unknown_resp = client.put(
        f"/api/v1/admin/users/{uuid4()}/admin",
        headers=headers,
        json={"is_admin": True},
    )
    assert unknown_resp.status_code == 404


def test_delete_non_admin_user_and_reject_admin_or_self_deletion(admin_env):
    client, session_factory, deleted_ids = admin_env
    admin_id = str(uuid4())
    other_admin_id = str(uuid4())
    member_id = str(uuid4())

    _seed_user(session_factory, admin_id, "admin@example.com", is_admin=True)
    _seed_user(session_factory, other_admin_id, "admin2@example.com", is_admin=True)
    _seed_user(session_factory, member_id, "member@example.com", is_admin=False)

    headers = _auth_headers(admin_id, "admin@example.com")

    # Reject self deletion.
    self_del = client.delete(f"/api/v1/admin/users/{admin_id}", headers=headers)
    assert self_del.status_code == 409
    assert self_del.json()["error"] == "conflict"

    # Reject deleting another admin.
    admin_del = client.delete(f"/api/v1/admin/users/{other_admin_id}", headers=headers)
    assert admin_del.status_code == 409
    assert admin_del.json()["error"] == "conflict"
    assert deleted_ids == []

    # Reject unknown user.
    missing_del = client.delete(f"/api/v1/admin/users/{uuid4()}", headers=headers)
    assert missing_del.status_code == 404

    # Delete non-admin user succeeds.
    ok_del = client.delete(f"/api/v1/admin/users/{member_id}", headers=headers)
    assert ok_del.status_code == 204
    assert deleted_ids == [UUID(member_id)]


def test_delete_returns_503_when_supabase_admin_api_fails(admin_env):
    client, session_factory, _ = admin_env
    admin_id = str(uuid4())
    member_id = str(uuid4())
    _seed_user(session_factory, admin_id, "admin@example.com", is_admin=True)
    _seed_user(session_factory, member_id, "member@example.com", is_admin=False)

    def _failing_deleter(_user_id: UUID) -> None:
        raise supabase_admin.SupabaseAdminNotConfiguredError("not configured")

    app.dependency_overrides[get_auth_user_deleter] = lambda: _failing_deleter
    resp = client.delete(
        f"/api/v1/admin/users/{member_id}",
        headers=_auth_headers(admin_id, "admin@example.com"),
    )
    assert resp.status_code == 503
    assert resp.json()["error"] == "service_unavailable"


def test_bootstrap_admin_promotion_on_signin_only_for_verified_listed_emails(
    admin_env,
    monkeypatch,
):
    client, session_factory, _ = admin_env
    monkeypatch.setattr(
        settings,
        "admin_emails",
        "  Owner@Example.COM , partner@example.com  ",
    )

    verified_listed_id = str(uuid4())
    unverified_listed_id = str(uuid4())
    verified_other_id = str(uuid4())

    _seed_user(
        session_factory,
        verified_listed_id,
        "owner@example.com",
        verified=True,
        is_admin=False,
    )
    _seed_user(
        session_factory,
        unverified_listed_id,
        "partner@example.com",
        verified=False,
        is_admin=False,
    )
    _seed_user(
        session_factory,
        verified_other_id,
        "traveler@example.com",
        verified=True,
        is_admin=False,
    )

    # Verified + in ADMIN_EMAILS -> promoted on GET /profile and allowed into /admin/users.
    listed_headers = _auth_headers(verified_listed_id, "owner@example.com")
    profile_resp = client.get("/api/v1/profile", headers=listed_headers)
    assert profile_resp.status_code == 200
    assert profile_resp.json()["is_admin"] is True
    assert client.get("/api/v1/admin/users", headers=listed_headers).status_code == 200

    # Unverified + in ADMIN_EMAILS -> NOT promoted.
    unverified_headers = _auth_headers(unverified_listed_id, "partner@example.com")
    unverified_profile = client.get("/api/v1/profile", headers=unverified_headers)
    assert unverified_profile.status_code == 200
    assert unverified_profile.json()["is_admin"] is False
    assert client.get("/api/v1/admin/users", headers=unverified_headers).status_code == 403

    # Verified + NOT in ADMIN_EMAILS -> NOT promoted.
    other_headers = _auth_headers(verified_other_id, "traveler@example.com")
    other_profile = client.get("/api/v1/profile", headers=other_headers)
    assert other_profile.status_code == 200
    assert other_profile.json()["is_admin"] is False
    assert client.get("/api/v1/admin/users", headers=other_headers).status_code == 403


def test_supabase_admin_delete_auth_user_calls_auth_admin_endpoint(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "secret-role-key")

    captured: list[dict] = []

    def _fake_delete(url: str, **kwargs) -> httpx.Response:
        captured.append({"url": url, **kwargs})
        return httpx.Response(200, request=httpx.Request("DELETE", url))

    monkeypatch.setattr(supabase_admin.httpx, "delete", _fake_delete)
    target = uuid4()
    supabase_admin.delete_auth_user(target)

    assert len(captured) == 1
    assert captured[0]["url"] == f"https://proj.supabase.co/auth/v1/admin/users/{target}"
    assert captured[0]["headers"] == {
        "apikey": "secret-role-key",
        "Authorization": "Bearer secret-role-key",
    }


def test_supabase_admin_delete_auth_user_error_cases(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://your-project-ref.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "your-service-role-key")
    with pytest.raises(supabase_admin.SupabaseAdminNotConfiguredError):
        supabase_admin.delete_auth_user(uuid4())

    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "secret-role-key")

    monkeypatch.setattr(
        supabase_admin.httpx,
        "delete",
        lambda url, **_kwargs: httpx.Response(404, request=httpx.Request("DELETE", url)),
    )
    with pytest.raises(supabase_admin.SupabaseUserNotFoundError):
        supabase_admin.delete_auth_user(uuid4())

    monkeypatch.setattr(
        supabase_admin.httpx,
        "delete",
        lambda url, **_kwargs: httpx.Response(
            500, text="oops", request=httpx.Request("DELETE", url)
        ),
    )
    with pytest.raises(supabase_admin.SupabaseAdminError):
        supabase_admin.delete_auth_user(uuid4())


def _seed_examples(session_factory: sessionmaker, user_id: str, count: int = 2) -> None:
    with session_factory() as session:
        for _ in range(count):
            session.execute(
                text("insert into ml_destination_examples (user_id) values (:u)"), {"u": user_id}
            )
        session.commit()


def _count_examples(session_factory: sessionmaker, user_id: str) -> int:
    with session_factory() as session:
        return session.execute(
            text("select count(*) from ml_destination_examples where user_id = :u"),
            {"u": user_id},
        ).scalar_one()


@pytest.fixture
def deletion_env(admin_env):
    """An admin, a member with two ML examples and a bystander with two ML examples."""
    client, session_factory, _ = admin_env
    admin_id, member_id, other_id = (str(uuid4()) for _ in range(3))
    _seed_user(session_factory, admin_id, "admin@example.com", is_admin=True)
    for user_id in (member_id, other_id):
        _seed_user(session_factory, user_id, f"{user_id}@example.com")
        _seed_examples(session_factory, user_id)

    def delete_member():
        return client.delete(
            f"/api/v1/admin/users/{member_id}",
            headers=_auth_headers(admin_id, "admin@example.com"),
        )

    return session_factory, member_id, other_id, delete_member


def test_deleting_an_account_removes_only_its_training_examples(deletion_env):
    session_factory, member_id, other_id, delete_member = deletion_env
    assert delete_member().status_code == 204
    assert _count_examples(session_factory, member_id) == 0
    assert _count_examples(session_factory, other_id) == 2


def test_examples_added_while_the_account_is_deleted_are_removed(deletion_env):
    session_factory, member_id, _, delete_member = deletion_env
    delete_auth = app.dependency_overrides[get_auth_user_deleter]()

    def _delete_after_late_save(user_id: UUID) -> None:
        _seed_examples(session_factory, str(user_id), 1)
        delete_auth(user_id)

    app.dependency_overrides[get_auth_user_deleter] = lambda: _delete_after_late_save
    assert delete_member().status_code == 204
    assert _count_examples(session_factory, member_id) == 0


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (supabase_admin.SupabaseAdminError("down"), 503),
        # The account still exists in our database, so a 404 from Auth is not trusted.
        (supabase_admin.SupabaseUserNotFoundError("wrong project"), 404),
    ],
)
def test_failed_account_deletion_keeps_training_examples(deletion_env, error, status_code):
    session_factory, member_id, _, delete_member = deletion_env

    def _failing_deleter(_user_id: UUID) -> None:
        raise error

    app.dependency_overrides[get_auth_user_deleter] = lambda: _failing_deleter
    assert delete_member().status_code == status_code
    assert _count_examples(session_factory, member_id) == 2


def test_account_deleted_at_the_same_time_still_loses_its_examples(deletion_env):
    session_factory, member_id, _, delete_member = deletion_env
    delete_auth = app.dependency_overrides[get_auth_user_deleter]()

    def _already_deleted(user_id: UUID) -> None:
        delete_auth(user_id)
        raise supabase_admin.SupabaseUserNotFoundError("gone")

    app.dependency_overrides[get_auth_user_deleter] = lambda: _already_deleted
    assert delete_member().status_code == 404
    assert _count_examples(session_factory, member_id) == 0


def test_repeating_a_deletion_removes_examples_left_behind(deletion_env, monkeypatch):
    session_factory, member_id, _, delete_member = deletion_env

    def _broken(_self, _user_id: UUID) -> int:
        raise OperationalError("delete", {}, Exception("connection lost"))

    with monkeypatch.context() as patch:
        patch.setattr(SQLAlchemyAdminRepository, "delete_training_examples", _broken)
        response = delete_member()
    assert response.status_code == 503
    assert "training data" in response.json()["message"]
    assert _count_examples(session_factory, member_id) == 2

    assert delete_member().status_code == 204
    assert _count_examples(session_factory, member_id) == 0
    assert delete_member().status_code == 404
