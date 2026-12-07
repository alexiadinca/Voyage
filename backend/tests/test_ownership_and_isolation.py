"""Cross-account ownership and isolation API tests (VOY-50, VOY-13, VOY-32)."""

from __future__ import annotations

import time
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth import get_welcome_email_repository
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.services import brevo
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
APP_URL = "https://voyage.example"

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
"""


def _make_token(
    user_id: str,
    *,
    role: str = "authenticated",
    email: str | None = None,
    first_name: str | None = None,
    onboarding_completed: bool = False,
) -> str:
    now = int(time.time())
    user_metadata: dict[str, object] = {"onboarding_completed": onboarding_completed}
    if first_name is not None:
        user_metadata["first_name"] = first_name

    return jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": role,
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": email or f"{user_id}@example.com",
            "user_metadata": user_metadata,
        },
        JWT_SECRET,
        algorithm="HS256",
    )


def _auth_headers(user_id: str, **token_kwargs: object) -> dict[str, str]:
    token = _make_token(user_id, **token_kwargs)  # type: ignore[arg-type]
    return {"Authorization": f"Bearer {token}"}


def _complete_answers(interest_opt: str = "A04", pref_opt: str = "A02") -> dict[str, str]:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return {q.id: interest_opt if q.kind == "interest" else pref_opt for q in definition.questions}


class PerUserWelcomeEmailRepository:
    """In-memory welcome email state keyed strictly by user_id."""

    def __init__(self, accounts: dict[UUID, tuple[str, bool]]) -> None:
        self._accounts = accounts
        self.sent: set[UUID] = set()

    def reserve(self, user_id: UUID) -> str | None:
        record = self._accounts.get(user_id)
        if record is None:
            return None
        email, verified = record
        if not verified or user_id in self.sent:
            return None
        self.sent.add(user_id)
        return email

    def release(self, user_id: UUID) -> None:
        self.sent.discard(user_id)

    def is_email_verified(self, user_id: UUID) -> bool:
        record = self._accounts.get(user_id)
        return bool(record and record[1])


class FakeBrevo:
    """In-memory Brevo HTTP mock recording all outbound deliveries."""

    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []
        self.status = 201

    def post(self, url: str, **kwargs: object) -> httpx.Response:
        self.requests.append({"url": url, **kwargs})
        request = httpx.Request("POST", url)
        return httpx.Response(self.status, json={"messageId": "<1@brevo>"}, request=request)


@pytest.fixture
def db_session_factory(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)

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
def client(db_session_factory) -> TestClient:
    return TestClient(app)


@pytest.fixture
def welcome_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test")
    monkeypatch.setattr(settings, "brevo_api_url", "https://api.brevo.com/v3")
    monkeypatch.setattr(settings, "brevo_sender_email", "hello@voyage.example")
    monkeypatch.setattr(settings, "brevo_sender_name", "Voyage")
    monkeypatch.setattr(settings, "app_url", APP_URL)

    fake_brevo = FakeBrevo()
    monkeypatch.setattr(brevo.httpx, "post", fake_brevo.post)

    user_a = uuid4()
    user_b = uuid4()
    user_c = uuid4()
    repo = PerUserWelcomeEmailRepository(
        {
            user_a: ("ana@example.com", True),
            user_b: ("bogdan@example.com", True),
            user_c: ("unverified@example.com", False),
        }
    )
    app.dependency_overrides[get_welcome_email_repository] = lambda: repo
    try:
        yield TestClient(app), repo, fake_brevo, user_a, user_b, user_c
    finally:
        app.dependency_overrides.pop(get_welcome_email_repository, None)


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/v1/auth/me", None),
        ("POST", "/api/v1/auth/welcome", None),
        ("GET", "/api/v1/profile", None),
        (
            "PUT",
            "/api/v1/profile",
            {
                "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
                "answers": _complete_answers(),
            },
        ),
        ("GET", "/api/v1/profile/questionnaire", None),
    ],
)
def test_all_private_endpoints_reject_unauthenticated_and_non_user_tokens(
    client: TestClient,
    method: str,
    path: str,
    payload: dict[str, object] | None,
) -> None:
    kwargs = {"json": payload} if payload is not None else {}

    missing = client.request(method, path, **kwargs)
    malformed = client.request(
        method, path, headers={"Authorization": "Bearer not-a-jwt"}, **kwargs
    )
    anon = client.request(method, path, headers=_auth_headers(str(uuid4()), role="anon"), **kwargs)

    assert missing.status_code == 401
    assert malformed.status_code == 401
    assert anon.status_code == 401


def test_auth_me_returns_distinct_identity_per_account(client: TestClient) -> None:
    user_a = str(uuid4())
    user_b = str(uuid4())

    res_a = client.get(
        "/api/v1/auth/me",
        headers=_auth_headers(
            user_a,
            email="ana@example.com",
            first_name="Ana",
            onboarding_completed=False,
        ),
    )
    res_b = client.get(
        "/api/v1/auth/me",
        headers=_auth_headers(
            user_b,
            email="bogdan@example.com",
            first_name="Bogdan",
            onboarding_completed=True,
        ),
    )

    assert res_a.status_code == 200
    assert res_b.status_code == 200
    assert res_a.json() == {
        "id": user_a,
        "email": "ana@example.com",
        "first_name": "Ana",
        "last_name": None,
        "onboarding_completed": False,
    }
    assert res_b.json() == {
        "id": user_b,
        "email": "bogdan@example.com",
        "first_name": "Bogdan",
        "last_name": None,
        "onboarding_completed": True,
    }


def test_two_accounts_have_isolated_profiles_and_raw_answers_across_updates(
    client: TestClient,
    db_session_factory,
) -> None:
    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    put_a = client.put(
        "/api/v1/profile",
        headers=headers_a,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A05", "A03"),
        },
    )
    assert put_a.status_code == 200
    assert put_a.json()["profile_revision"] == 1
    assert put_a.json()["interest_scores"]["culture"] == 1.0

    put_b1 = client.put(
        "/api/v1/profile",
        headers=headers_b,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A01", "A01"),
        },
    )
    assert put_b1.status_code == 200
    assert put_b1.json()["profile_revision"] == 1

    put_b2 = client.put(
        "/api/v1/profile",
        headers=headers_b,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A04", "A02"),
        },
    )
    assert put_b2.status_code == 200
    assert put_b2.json()["profile_revision"] == 2
    assert put_b2.json()["interest_scores"]["culture"] == 0.75

    get_a = client.get("/api/v1/profile", headers=headers_a)
    get_b = client.get("/api/v1/profile", headers=headers_b)
    assert get_a.status_code == 200
    assert get_b.status_code == 200
    assert get_a.json()["profile_revision"] == 1
    assert get_a.json()["interest_scores"]["culture"] == 1.0
    assert get_b.json()["profile_revision"] == 2
    assert get_b.json()["interest_scores"]["culture"] == 0.75

    with db_session_factory() as session:
        count_a = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_a},
        ).scalar_one()
        count_b = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_b},
        ).scalar_one()
        q01_a = session.execute(
            text(
                "select option_id from profile_answers where user_id = :uid and question_id = 'Q01'"
            ),
            {"uid": user_a},
        ).scalar_one()
        q01_b = session.execute(
            text(
                "select option_id from profile_answers where user_id = :uid and question_id = 'Q01'"
            ),
            {"uid": user_b},
        ).scalar_one()

        assert count_a == 20
        assert count_b == 20
        assert q01_a == "A05"
        assert q01_b == "A04"


@pytest.mark.parametrize(
    "spoof_field",
    ["user_id", "onboarding_completed", "profile_revision"],
)
def test_spoofed_ownership_and_computed_fields_are_rejected_without_touching_victim(
    client: TestClient,
    db_session_factory,
    spoof_field: str,
) -> None:
    user_a = str(uuid4())
    user_b = str(uuid4())

    saved = client.put(
        "/api/v1/profile",
        headers=_auth_headers(user_a),
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A05", "A03"),
        },
    )
    assert saved.status_code == 200

    spoof_values: dict[str, object] = {
        "user_id": user_a,
        "onboarding_completed": True,
        "profile_revision": 99,
    }
    payload = {
        "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
        "answers": _complete_answers("A01", "A01"),
        spoof_field: spoof_values[spoof_field],
    }

    rejected = client.put("/api/v1/profile", headers=_auth_headers(user_b), json=payload)
    assert rejected.status_code == 422
    assert rejected.json()["error"] == "validation_error"

    victim = client.get("/api/v1/profile", headers=_auth_headers(user_a))
    assert victim.status_code == 200
    assert victim.json()["profile_revision"] == 1
    assert victim.json()["interest_scores"]["culture"] == 1.0

    with db_session_factory() as session:
        b_profiles = session.execute(
            text("select count(*) from user_profiles where user_id = :uid"),
            {"uid": user_b},
        ).scalar_one()
        b_answers = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_b},
        ).scalar_one()
        assert b_profiles == 0
        assert b_answers == 0


def test_welcome_email_is_isolated_per_account_and_one_time_only(welcome_env) -> None:
    test_client, repo, fake_brevo, user_a, user_b, user_c = welcome_env

    first_a = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_a)))
    second_a = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_a)))
    assert first_a.status_code == 200
    assert first_a.json() == {"status": "sent"}
    assert second_a.status_code == 200
    assert second_a.json() == {"status": "already_sent"}

    unverified_c = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_c)))
    assert unverified_c.status_code == 403
    assert unverified_c.json()["error"] == "forbidden"
    assert user_c not in repo.sent

    fake_brevo.status = 429
    rejected_b = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_b)))
    assert rejected_b.status_code == 503
    assert user_b not in repo.sent
    assert user_a in repo.sent

    fake_brevo.status = 201
    retry_b = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_b)))
    still_done_a = test_client.post("/api/v1/auth/welcome", headers=_auth_headers(str(user_a)))
    assert retry_b.status_code == 200
    assert retry_b.json() == {"status": "sent"}
    assert still_done_a.status_code == 200
    assert still_done_a.json() == {"status": "already_sent"}

    sent_recipients = [
        req["json"]["to"][0]["email"]  # type: ignore[index]
        for req in fake_brevo.requests
    ]
    assert len(fake_brevo.requests) == 3
    assert sent_recipients == ["ana@example.com", "bogdan@example.com", "bogdan@example.com"]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", ["/api/v1/destinations", "/api/v1/destinations/paris"])
def test_catalog_endpoints_reject_client_write_methods(
    client: TestClient,
    method: str,
    path: str,
) -> None:
    anon_res = client.request(method, path, json={"city": "Test"})
    auth_res = client.request(
        method,
        path,
        headers=_auth_headers(str(uuid4())),
        json={"city": "Test"},
    )
    assert anon_res.status_code == 405
    assert auth_res.status_code == 405
