from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.auth import AuthenticatedUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=AuthenticatedUser)
def read_current_user(user: CurrentUser) -> AuthenticatedUser:
    """Returns the user identified by the Supabase access token.

    Registration, login, email verification and password recovery are handled by Supabase Auth
    in the frontend. The frontend sends the session's access token as a Bearer token.
    """
    return user
