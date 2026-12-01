import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core import security
from app.core.config import settings
from app.main import app

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
USER_ID = str(uuid4())

client = TestClient(app)


@pytest.fixture(autouse=True)
def supabase_settings(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)


@pytest.fixture
def ec_key(monkeypatch):
    """Serves an ES256 key pair as if it came from the project's JWKS endpoint."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    fake_jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=private_key.public_key())
    )
    monkeypatch.setattr(security, "_jwks_client", lambda _url: fake_jwks)
    return private_key


def claims(**overrides):
    now = int(time.time())
    base = {
        "sub": USER_ID,
        "aud": "authenticated",
        "role": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
        "email": "ana@example.com",
        "user_metadata": {"first_name": "Ana", "last_name": "Pop"},
    }
    base.update(overrides)
    return base


def hs256_token(**overrides):
    return jwt.encode(claims(**overrides), JWT_SECRET, algorithm="HS256")


def me(token: str | None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get("/api/v1/auth/me", headers=headers)


def test_me_returns_user_from_hs256_token():
    response = me(hs256_token())
    assert response.status_code == 200
    assert response.json() == {
        "id": USER_ID,
        "email": "ana@example.com",
        "first_name": "Ana",
        "last_name": "Pop",
        "onboarding_completed": False,
    }


def test_me_returns_user_from_es256_token(ec_key):
    token = jwt.encode(
        claims(user_metadata={"onboarding_completed": True}),
        ec_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )
    response = me(token)
    assert response.status_code == 200
    assert response.json()["onboarding_completed"] is True
    assert response.json()["first_name"] is None


def test_missing_token_is_rejected():
    response = me(None)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "token",
    [
        "not-a-jwt",
        hs256_token(exp=int(time.time()) - 3600),
        hs256_token(aud="something-else"),
        hs256_token(iss="https://other-project.supabase.co/auth/v1"),
        hs256_token(role="anon"),
        jwt.encode(claims(), "a-different-secret-that-is-also-long-enough", algorithm="HS256"),
    ],
    ids=["malformed", "expired", "wrong-audience", "wrong-issuer", "anon-role", "wrong-secret"],
)
def test_invalid_tokens_are_rejected(token):
    assert me(token).status_code == 401


def test_es256_token_signed_with_another_key_is_rejected(ec_key):
    other_key = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode(claims(), other_key, algorithm="ES256", headers={"kid": "test-key"})
    assert me(token).status_code == 401


def test_hs256_token_is_rejected_when_secret_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "supabase_jwt_secret", "")
    assert me(hs256_token()).status_code == 401
