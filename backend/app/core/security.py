"""Verification of Supabase Auth access tokens.

Supabase signs access tokens either with the project's legacy shared secret (HS256) or with
asymmetric signing keys (ES256 / RS256) published at
``<SUPABASE_URL>/auth/v1/.well-known/jwks.json``. Both are accepted so the backend keeps
working while a project migrates between them.

Registration, login, email verification and password recovery happen in Supabase Auth itself;
FastAPI only checks the token the frontend sends and reads the user's identity from it.
"""

from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import settings

AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ["ES256", "RS256"]
LEEWAY_SECONDS = 10


class InvalidTokenError(Exception):
    """The access token is missing, malformed, expired or not signed by our Supabase project."""


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    # Keys are cached in memory and refetched when a token carries an unknown key id.
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=3600, timeout=5)


def _supabase_auth_url() -> str:
    return f"{settings.supabase_url.rstrip('/')}/auth/v1"


def _signing_key(token: str, algorithm: str) -> tuple[Any, list[str]]:
    if algorithm == "HS256":
        if not settings.supabase_jwt_secret:
            raise InvalidTokenError("SUPABASE_JWT_SECRET is not configured")
        return settings.supabase_jwt_secret, ["HS256"]

    if algorithm in ASYMMETRIC_ALGORITHMS:
        if not settings.supabase_url:
            raise InvalidTokenError("SUPABASE_URL is not configured")
        try:
            jwks = _jwks_client(f"{_supabase_auth_url()}/.well-known/jwks.json")
            return jwks.get_signing_key_from_jwt(token).key, ASYMMETRIC_ALGORITHMS
        except jwt.PyJWKClientError as exc:
            raise InvalidTokenError("Unknown signing key") from exc

    raise InvalidTokenError(f"Unsupported token algorithm: {algorithm}")


def verify_access_token(token: str) -> dict[str, Any]:
    """Returns the claims of a valid Supabase access token, or raises ``InvalidTokenError``."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("Malformed token") from exc

    key, algorithms = _signing_key(token, header.get("alg", ""))

    options = {"require": ["exp", "sub", "aud"]}
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience=AUDIENCE,
            issuer=_supabase_auth_url() if settings.supabase_url else None,
            leeway=LEEWAY_SECONDS,
            options=options,
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("Invalid token") from exc

    if claims.get("role") != AUDIENCE:
        raise InvalidTokenError("Token does not belong to a signed-in user")

    return claims
