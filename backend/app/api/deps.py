from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import InvalidTokenError, verify_access_token
from app.schemas.auth import AuthenticatedUser

# auto_error=False so a missing header returns our 401 (the default would be 403).
_bearer = HTTPBearer(auto_error=False, description="Supabase access token")


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthenticatedUser:
    """Requires a valid Supabase access token in the ``Authorization: Bearer`` header."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing or invalid authentication.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        claims = verify_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise unauthorized from exc
    return AuthenticatedUser.from_claims(claims)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
