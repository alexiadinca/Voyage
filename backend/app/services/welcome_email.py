"""The "Account created!" email: exactly one per traveler, after email verification."""

from html import escape
from pathlib import Path
from typing import Literal
from uuid import UUID

from app.core.config import settings
from app.repositories.welcome_email_repository import WelcomeEmailRepository
from app.services import brevo

SUBJECT = "Account created! Welcome to Voyage"
TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"


class EmailNotVerifiedError(Exception):
    """The traveler has not confirmed their email address yet."""


class EmailNotConfiguredError(Exception):
    """The Brevo API key or sender address is missing."""


def _render(filename: str, app_url: str) -> str:
    return (TEMPLATES_DIR / filename).read_text(encoding="utf-8").replace("{{ app_url }}", app_url)


def send_welcome_email(
    user_id: UUID, repository: WelcomeEmailRepository
) -> Literal["sent", "already_sent"]:
    if not brevo.is_configured():
        raise EmailNotConfiguredError("BREVO_API_KEY or BREVO_SENDER_EMAIL is not set.")

    # Rendered first: nothing may fail between reserving the send and calling Brevo.
    html = _render("welcome.html", escape(settings.app_url))
    text = _render("welcome.txt", settings.app_url)

    email = repository.reserve(user_id)
    if email is None:
        if repository.is_email_verified(user_id):
            return "already_sent"
        raise EmailNotVerifiedError

    try:
        brevo.send_email(to=email, subject=SUBJECT, html=html, text=text)
    except brevo.EmailRejectedError:
        repository.release(user_id)
        raise
    return "sent"
