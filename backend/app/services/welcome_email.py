"""Welcome email construction and Brevo SMTP delivery."""

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Protocol

from app.core.config import settings
from app.repositories.welcome_email_repository import WelcomeEmailRepository
from app.schemas.auth import AuthenticatedUser, WelcomeEmailResponse

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when sending the welcome email through SMTP fails."""


class WelcomeEmailSender(Protocol):
    """Transport contract for delivering transactional welcome emails."""

    def is_configured(self) -> bool: ...

    def send(self, message: EmailMessage) -> None: ...


def _is_usable_value(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return False
    lowered = stripped.lower()
    return not (lowered.startswith("your-") or "<" in stripped)


class SMTPWelcomeEmailSender:
    """Delivers transactional emails via Brevo SMTP (STARTTLS on 587 or SSL on 465)."""

    def is_configured(self) -> bool:
        return (
            _is_usable_value(settings.smtp_host)
            and settings.smtp_port > 0
            and _is_usable_value(settings.smtp_username)
            and _is_usable_value(settings.smtp_password)
            and _is_usable_value(settings.smtp_from_email)
        )

    def send(self, message: EmailMessage) -> None:
        context = ssl.create_default_context()
        timeout = settings.smtp_timeout_seconds
        try:
            if settings.smtp_port == 465:
                with smtplib.SMTP_SSL(
                    settings.smtp_host,
                    settings.smtp_port,
                    timeout=timeout,
                    context=context,
                ) as server:
                    server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(message)
            else:
                with smtplib.SMTP(
                    settings.smtp_host,
                    settings.smtp_port,
                    timeout=timeout,
                ) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailDeliveryError("Failed to deliver welcome email via SMTP.") from exc


def build_continue_url(onboarding_completed: bool, base_url: str | None = None) -> str:
    """Return the Voyage entry URL where the newly verified traveler should begin."""
    base = (base_url if base_url is not None else settings.frontend_base_url).strip().rstrip("/")
    path = "/dashboard" if onboarding_completed else "/onboarding"
    return f"{base}{path}"


def build_welcome_email(
    recipient_email: str,
    first_name: str | None,
    continue_url: str,
) -> EmailMessage:
    """Build the plain-text and HTML welcome email confirming account verification."""
    cleaned_name = first_name.strip() if first_name and first_name.strip() else None
    greeting = f"Hello {cleaned_name}," if cleaned_name else "Hello,"
    escaped_greeting = html.escape(greeting, quote=True)
    escaped_url = html.escape(continue_url, quote=True)

    text_body = (
        f"{greeting}\n\n"
        "Your Voyage account is verified and ready.\n\n"
        "Continue to Voyage to complete your travel profile, explore recommended "
        "destinations, and plan your trip day by day:\n"
        f"{continue_url}\n\n"
        "Voyage is a travel planning tool, not a booking agency.\n"
    )

    html_body = (
        "<!DOCTYPE html>"
        '<html lang="en">'
        '<body style="margin:0;padding:24px;background-color:#FAF5E9;color:#163644;'
        "font-family:'DM Sans',Arial,sans-serif;font-size:16px;line-height:1.5;\">"
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:560px;margin:0 auto;background-color:#FAF5E9;'
        'border:1px solid #ACD9EF;border-radius:16px;overflow:hidden;">'
        "<tr>"
        '<td style="background-color:#174F59;padding:20px 28px;color:#FAF5E9;">'
        '<span style="font-size:20px;font-weight:700;letter-spacing:-0.01em;">Voyage</span>'
        "</td>"
        "</tr>"
        "<tr>"
        '<td style="padding:28px;">'
        f'<h1 style="margin:0 0 16px;font-size:24px;line-height:1.25;color:#163644;">'
        "Your account is ready"
        "</h1>"
        f'<p style="margin:0 0 12px;color:#163644;">{escaped_greeting}</p>'
        '<p style="margin:0 0 24px;color:#163644;">'
        "Your email is verified and your Voyage account is ready. "
        "Head back to Voyage to set your travel preferences and start planning your next trip."
        "</p>"
        '<p style="margin:0 0 24px;">'
        f'<a href="{escaped_url}" '
        'style="display:inline-block;padding:12px 22px;background-color:#174F59;'
        'color:#FAF5E9;text-decoration:none;font-weight:600;border-radius:12px;">'
        "Continue to Voyage"
        "</a>"
        "</p>"
        '<p style="margin:0;font-size:13px;color:#163644;">'
        f'If the button does not work, open this link: <a href="{escaped_url}" '
        f'style="color:#174F59;">{escaped_url}</a>'
        "</p>"
        "</td>"
        "</tr>"
        "<tr>"
        '<td style="padding:16px 28px;border-top:1px solid #ACD9EF;font-size:12px;color:#163644;">'
        "Voyage is a travel planning tool, not a booking agency."
        "</td>"
        "</tr>"
        "</table>"
        "</body>"
        "</html>"
    )

    sender_name = settings.smtp_from_name.strip() or "Voyage"
    message = EmailMessage()
    message["Subject"] = "Welcome to Voyage - your account is ready"
    message["From"] = formataddr((sender_name, settings.smtp_from_email.strip()))
    message["To"] = recipient_email
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    return message


def trigger_welcome_email(
    user: AuthenticatedUser,
    repo: WelcomeEmailRepository,
    sender: WelcomeEmailSender,
) -> WelcomeEmailResponse:
    """Send a one-time welcome email for a newly verified traveler."""
    if not user.email:
        logger.warning("Skipping welcome email for user %s without an email address.", user.id)
        return WelcomeEmailResponse(status="skipped")

    if not sender.is_configured():
        logger.warning("Skipping welcome email because SMTP is not configured.")
        return WelcomeEmailResponse(status="skipped")

    continue_url = build_continue_url(user.onboarding_completed)
    message = build_welcome_email(
        recipient_email=user.email,
        first_name=user.first_name,
        continue_url=continue_url,
    )
    outcome, sent_at = repo.send_once(user.id, lambda: sender.send(message))
    return WelcomeEmailResponse(status=outcome, sent_at=sent_at)
