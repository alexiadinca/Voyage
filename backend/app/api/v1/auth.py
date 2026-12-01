import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.database import get_db
from app.repositories.welcome_email_repository import (
    SQLAlchemyWelcomeEmailRepository,
    WelcomeEmailRepository,
)
from app.schemas.auth import AuthenticatedUser, WelcomeEmailResponse
from app.schemas.common import ErrorResponse
from app.services.welcome_email import (
    EmailDeliveryError,
    SMTPWelcomeEmailSender,
    WelcomeEmailSender,
    trigger_welcome_email,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


def get_welcome_email_repository(
    db: Annotated[Session, Depends(get_db)],
) -> WelcomeEmailRepository:
    """Provide the welcome email persistence implementation for request handlers."""
    return SQLAlchemyWelcomeEmailRepository(db)


def get_welcome_email_sender() -> WelcomeEmailSender:
    """Provide the SMTP sender used for post-verification welcome emails."""
    return SMTPWelcomeEmailSender()


WelcomeEmailRepo = Annotated[WelcomeEmailRepository, Depends(get_welcome_email_repository)]
WelcomeEmailSenderDep = Annotated[WelcomeEmailSender, Depends(get_welcome_email_sender)]


@router.get("/me", response_model=AuthenticatedUser)
def read_current_user(user: CurrentUser) -> AuthenticatedUser:
    """Returns the user identified by the Supabase access token.

    Registration, login, email verification and password recovery are handled by Supabase Auth
    in the frontend. The frontend sends the session's access token as a Bearer token.
    """
    return user


@router.post(
    "/welcome-email",
    response_model=WelcomeEmailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Send the one-time welcome email after verification",
)
def send_welcome_email(
    user: CurrentUser,
    repo: WelcomeEmailRepo,
    sender: WelcomeEmailSenderDep,
) -> WelcomeEmailResponse:
    """Send a single welcome email for the authenticated verified traveler."""
    try:
        return trigger_welcome_email(user, repo, sender)
    except EmailDeliveryError as exc:
        logger.exception("Failed to send welcome email for user %s.", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Welcome email delivery is temporarily unavailable.",
        ) from exc
