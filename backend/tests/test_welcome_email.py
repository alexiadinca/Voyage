import json
import time
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1.auth import get_welcome_email_repository
from app.core.config import settings
from app.main import app
from app.services import brevo

JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
APP_URL = "https://voyage.example"
USER_ID = uuid4()

client = TestClient(app)


class FakeRepository:
    """Keeps the same promises as the SQL repository, in memory."""

    def __init__(self, *, verified: bool = True) -> None:
        self.verified = verified
        self.sent: set[UUID] = set()
        self.error: Exception | None = None

    def reserve(self, user_id: UUID) -> str | None:
        if self.error:
            raise self.error
        if not self.verified or user_id in self.sent:
            return None
        self.sent.add(user_id)
        return "ana@example.com"

    def release(self, user_id: UUID) -> None:
        self.sent.discard(user_id)

    def is_email_verified(self, user_id: UUID) -> bool:
        return self.verified


class FakeBrevo:
    """Stands in for httpx.post. Set `status` or `error` to simulate a failure."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.status = 201
        self.error: type[httpx.HTTPError] | None = None

    def post(self, url: str, **kwargs) -> httpx.Response:
        self.requests.append({"url": url, **kwargs})
        request = httpx.Request("POST", url)
        if self.error:
            raise self.error("boom", request=request)
        return httpx.Response(self.status, json={"messageId": "<1@brevo>"}, request=request)


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test")
    monkeypatch.setattr(settings, "brevo_api_url", "https://api.brevo.com/v3")
    monkeypatch.setattr(settings, "brevo_sender_email", "hello@voyage.example")
    monkeypatch.setattr(settings, "brevo_sender_name", "Voyage")
    monkeypatch.setattr(settings, "app_url", APP_URL)


@pytest.fixture
def repository():
    fake = FakeRepository()
    app.dependency_overrides[get_welcome_email_repository] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def brevo_api(monkeypatch):
    fake = FakeBrevo()
    monkeypatch.setattr(brevo.httpx, "post", fake.post)
    return fake


def welcome(user_id: UUID = USER_ID):
    now = int(time.time())
    claims = {"sub": str(user_id), "aud": "authenticated", "role": "authenticated", "exp": now + 60}
    token = jwt.encode(claims, JWT_SECRET, algorithm="HS256")
    return client.post("/api/v1/auth/welcome", headers={"Authorization": f"Bearer {token}"})


def test_sends_the_welcome_email_with_a_link_back(repository, brevo_api):
    response = welcome()

    assert response.status_code == 200
    assert response.json() == {"status": "sent"}
    [request] = brevo_api.requests
    assert request["url"] == "https://api.brevo.com/v3/smtp/email"
    assert request["headers"] == {"api-key": "xkeysib-test"}
    body = request["json"]
    assert body["sender"] == {"name": "Voyage", "email": "hello@voyage.example"}
    assert body["to"] == [{"email": "ana@example.com"}]
    assert body["subject"] == "Account created! Welcome to Voyage"
    assert f'href="{APP_URL}"' in body["htmlContent"]
    assert APP_URL in body["textContent"]
    assert "{{" not in json.dumps(body)


def test_repeated_requests_send_only_one_email(repository, brevo_api):
    welcome()
    second = welcome()
    third = welcome()

    assert second.json() == third.json() == {"status": "already_sent"}
    assert len(brevo_api.requests) == 1


def test_each_traveler_gets_their_own_email(repository, brevo_api):
    welcome(uuid4())
    welcome(uuid4())

    assert len(brevo_api.requests) == 2


def test_unverified_email_gets_nothing(repository, brevo_api):
    repository.verified = False

    response = welcome()

    assert response.status_code == 403
    assert response.json()["error"] == "forbidden"
    assert brevo_api.requests == []


def test_requires_authentication(repository, brevo_api):
    response = client.post("/api/v1/auth/welcome")

    assert response.status_code == 401
    assert brevo_api.requests == []


@pytest.mark.parametrize(
    "failure",
    [{"status": 400}, {"status": 401}, {"status": 429}, {"error": httpx.ConnectError}],
)
def test_rejected_email_is_sent_on_a_later_request(repository, brevo_api, failure):
    vars(brevo_api).update(failure)

    failed = welcome()

    assert failed.status_code == 503
    assert failed.json()["error"] == "service_unavailable"
    assert USER_ID not in repository.sent

    brevo_api.status, brevo_api.error = 201, None
    assert welcome().json() == {"status": "sent"}


@pytest.mark.parametrize(
    "failure",
    [{"status": 500}, {"status": 503}, {"error": httpx.ReadTimeout}],
)
def test_unknown_outcome_is_not_retried(repository, brevo_api, failure):
    vars(brevo_api).update(failure)

    assert welcome().status_code == 503

    brevo_api.status, brevo_api.error = 201, None
    assert welcome().json() == {"status": "already_sent"}
    assert len(brevo_api.requests) == 1


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("brevo_api_key", ""),
        ("brevo_api_key", "your-brevo-api-key"),
        ("brevo_sender_email", "no-reply@your-domain.com"),
    ],
)
def test_missing_configuration_leaves_the_email_unsent(
    repository, brevo_api, monkeypatch, name, value
):
    monkeypatch.setattr(settings, name, value)

    assert welcome().status_code == 503
    assert repository.sent == set()
    assert brevo_api.requests == []


def test_database_failure_is_reported_without_details(repository, brevo_api):
    repository.error = OperationalError("select", {}, Exception("password authentication failed"))

    response = welcome()

    assert response.status_code == 503
    assert "password" not in response.text
    assert brevo_api.requests == []
