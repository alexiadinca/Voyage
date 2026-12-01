import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.database import get_db
from app.repositories.welcome_email_repository import (
    SQLAlchemyWelcomeEmailRepository,
    WelcomeEmailRepository,
)
from app.schemas.auth import AuthenticatedUser, WelcomeEmailResponse
from app.schemas.common import ErrorResponse
from app.services.brevo import EmailDeliveryError
from app.services.welcome_email import (
    EmailNotConfiguredError,
    EmailNotVerifiedError,
    send_welcome_email,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


def get_welcome_email_repository(
    db: Annotated[Session, Depends(get_db)],
) -> WelcomeEmailRepository:
    return SQLAlchemyWelcomeEmailRepository(db)


WelcomeEmailRepo = Annotated[WelcomeEmailRepository, Depends(get_welcome_email_repository)]


@router.get("/me", response_model=AuthenticatedUser)
def read_current_user(user: CurrentUser) -> AuthenticatedUser:
    """Returns the user identified by the Supabase access token.

    Registration, login, email verification and password recovery are handled by Supabase Auth
    in the frontend. The frontend sends the session's access token as a Bearer token.
    """
    return user


@router.post(
    "/welcome",
    response_model=WelcomeEmailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Send the welcome email, once per traveler",
)
def welcome(user: CurrentUser, repository: WelcomeEmailRepo) -> WelcomeEmailResponse:
    """Sends the "Account created!" email to the signed-in traveler if it has not been sent.

    Safe to call repeatedly. The frontend calls it after sign-in and ignores failures, so
    email problems never affect signing up or logging in.
    """
    try:
        result = send_welcome_email(user.id, repository)
    except EmailNotVerifiedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Confirm your email address first.",
        ) from exc
    except (EmailNotConfiguredError, EmailDeliveryError, SQLAlchemyError) as exc:
        logger.warning("Welcome email for user %s not sent: %s", user.id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The welcome email could not be sent right now.",
        ) from exc
    return WelcomeEmailResponse(status=result)
