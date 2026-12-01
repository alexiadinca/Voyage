import time
from email.message import EmailMessage
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth import get_welcome_email_sender
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.services.welcome_email import EmailDeliveryError, build_welcome_email

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

_SQLITE_SCHEMA = """
create table user_profiles (
    user_id text primary key,
    welcome_email_sent_at text,
    updated_at text not null default current_timestamp
);
"""


class FakeWelcomeEmailSender:
    def __init__(self, *, configured: bool = True, fail: bool = False) -> None:
        self.configured = configured
        self.fail = fail
        self.sent_messages: list[EmailMessage] = []

    def is_configured(self) -> bool:
        return self.configured

    def send(self, message: EmailMessage) -> None:
        if self.fail:
            raise EmailDeliveryError("SMTP relay rejected message.")
        self.sent_messages.append(message)


def _make_token(
    user_id: str,
    *,
    email: str | None = "ana@example.com",
    first_name: str | None = "Ana",
    onboarding_completed: bool = False,
) -> str:
    now = int(time.time())
    meta: dict[str, object] = {"onboarding_completed": onboarding_completed}
    if first_name is not None:
        meta["first_name"] = first_name
    claims: dict[str, object] = {
        "sub": user_id,
        "aud": "authenticated",
        "role": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
        "user_metadata": meta,
    }
    if email is not None:
        claims["email"] = email
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


def _auth_headers(user_id: str, **token_kwargs: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user_id, **token_kwargs)}"}


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:3000")
    monkeypatch.setattr(settings, "smtp_from_email", "no-reply@voyage.example")
    monkeypatch.setattr(settings, "smtp_from_name", "Voyage")

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.execute(text(_SQLITE_SCHEMA))

    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    sender = FakeWelcomeEmailSender()

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_welcome_email_sender] = lambda: sender
    try:
        yield TestClient(app), session_factory, sender
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_welcome_email_sender, None)
        engine.dispose()


def _stored_sent_at(session_factory, user_id: str) -> str | None:
    with session_factory() as session:
        row = session.execute(
            text("select welcome_email_sent_at from user_profiles where user_id = :user_id"),
            {"user_id": user_id},
        ).fetchone()
        return row[0] if row else None


def test_welcome_email_requires_authentication(env):
    client, _, sender = env
    response = client.post("/api/v1/auth/welcome-email")
    assert response.status_code == 401
    assert sender.sent_messages == []


def test_welcome_email_sent_once_with_path_back_to_voyage(env):
    client, session_factory, sender = env
    user_id = str(uuid4())

    response = client.post("/api/v1/auth/welcome-email", headers=_auth_headers(user_id))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "sent"
    assert body["sent_at"] is not None
    assert _stored_sent_at(session_factory, user_id) is not None

    assert len(sender.sent_messages) == 1
    message = sender.sent_messages[0]
    assert message["To"] == "ana@example.com"
    assert "Voyage" in message["Subject"]

    plain = message.get_body(preferencelist=("plain",)).get_content()
    html_part = message.get_body(preferencelist=("html",)).get_content()
    assert "Hello Ana," in plain
    assert "http://localhost:3000/onboarding" in plain
    assert "http://localhost:3000/onboarding" in html_part


def test_welcome_email_links_to_dashboard_when_onboarding_completed(env):
    client, _, sender = env
    user_id = str(uuid4())

    response = client.post(
        "/api/v1/auth/welcome-email",
        headers=_auth_headers(user_id, onboarding_completed=True),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "sent"

    message = sender.sent_messages[0]
    plain = message.get_body(preferencelist=("plain",)).get_content()
    html_part = message.get_body(preferencelist=("html",)).get_content()
    assert "http://localhost:3000/dashboard" in plain
    assert "http://localhost:3000/dashboard" in html_part


def test_repeated_verification_events_do_not_send_duplicate_welcomes(env):
    client, _, sender = env
    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    first = client.post("/api/v1/auth/welcome-email", headers=headers)
    second = client.post("/api/v1/auth/welcome-email", headers=headers)
    third = client.post("/api/v1/auth/welcome-email", headers=headers)

    assert first.status_code == 200
    assert first.json()["status"] == "sent"
    original_sent_at = first.json()["sent_at"]

    assert second.status_code == 200
    assert second.json() == {"status": "already_sent", "sent_at": original_sent_at}
    assert third.status_code == 200
    assert third.json() == {"status": "already_sent", "sent_at": original_sent_at}
    assert len(sender.sent_messages) == 1


def test_distinct_users_each_receive_welcome_email(env):
    client, _, sender = env
    first_user = str(uuid4())
    second_user = str(uuid4())

    r1 = client.post(
        "/api/v1/auth/welcome-email",
        headers=_auth_headers(first_user, email="first@example.com"),
    )
    r2 = client.post(
        "/api/v1/auth/welcome-email",
        headers=_auth_headers(second_user, email="second@example.com"),
    )

    assert r1.json()["status"] == "sent"
    assert r2.json()["status"] == "sent"
    assert [m["To"] for m in sender.sent_messages] == ["first@example.com", "second@example.com"]


def test_unconfigured_smtp_skips_without_marking_sent(env):
    client, session_factory, sender = env
    sender.configured = False
    user_id = str(uuid4())

    skipped = client.post("/api/v1/auth/welcome-email", headers=_auth_headers(user_id))
    assert skipped.status_code == 200
    assert skipped.json() == {"status": "skipped", "sent_at": None}
    assert _stored_sent_at(session_factory, user_id) is None
    assert sender.sent_messages == []

    sender.configured = True
    sent = client.post("/api/v1/auth/welcome-email", headers=_auth_headers(user_id))
    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"
    assert len(sender.sent_messages) == 1


def test_smtp_failure_returns_503_and_allows_retry(env):
    client, session_factory, sender = env
    sender.fail = True
    user_id = str(uuid4())

    failed = client.post("/api/v1/auth/welcome-email", headers=_auth_headers(user_id))
    assert failed.status_code == 503
    assert failed.json() == {
        "error": "service_unavailable",
        "message": "Welcome email delivery is temporarily unavailable.",
        "details": [],
    }
    assert _stored_sent_at(session_factory, user_id) is None
    assert sender.sent_messages == []

    sender.fail = False
    retried = client.post("/api/v1/auth/welcome-email", headers=_auth_headers(user_id))
    assert retried.status_code == 200
    assert retried.json()["status"] == "sent"
    assert len(sender.sent_messages) == 1


def test_html_body_escapes_special_characters_in_name():
    message = build_welcome_email(
        recipient_email="ana@example.com",
        first_name='<script>alert("x")</script>',
        continue_url="http://localhost:3000/onboarding",
    )
    html_part = message.get_body(preferencelist=("html",)).get_content()
    assert "<script>" not in html_part
    assert "&lt;script&gt;" in html_part
