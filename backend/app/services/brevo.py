"""Sends transactional email through the Brevo API.

Supabase Auth sends its own emails through Brevo SMTP; this client is only for the
emails Voyage sends itself.
"""

import httpx

from app.core.config import settings

TIMEOUT_SECONDS = 10

# Raised before the request leaves this machine.
_NEVER_SENT = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.LocalProtocolError,
)


class EmailDeliveryError(Exception):
    """Brevo did not confirm that it accepted the email."""


class EmailRejectedError(EmailDeliveryError):
    """Brevo certainly did not accept the email, so sending it again cannot duplicate it."""


def is_configured() -> bool:
    values = (settings.brevo_api_key, settings.brevo_sender_email)
    return all(value and not value.startswith(("your-", "no-reply@your-")) for value in values)


def send_email(*, to: str, subject: str, html: str, text: str) -> None:
    payload = {
        "sender": {"name": settings.brevo_sender_name, "email": settings.brevo_sender_email},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }
    try:
        response = httpx.post(
            f"{settings.brevo_api_url.rstrip('/')}/smtp/email",
            headers={"api-key": settings.brevo_api_key},
            json=payload,
            timeout=TIMEOUT_SECONDS,
        )
    except _NEVER_SENT as exc:
        raise EmailRejectedError(f"Could not reach Brevo: {type(exc).__name__}") from exc
    except httpx.HTTPError as exc:
        raise EmailDeliveryError(f"No answer from Brevo: {type(exc).__name__}") from exc

    if response.is_success:
        return
    message = f"Brevo answered {response.status_code}: {response.text[:300]}"
    # After a server error the email may or may not have been queued.
    if response.is_server_error:
        raise EmailDeliveryError(message)
    raise EmailRejectedError(message)
