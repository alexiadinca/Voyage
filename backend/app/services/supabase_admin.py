"""Supabase Auth Admin API operations executed with the service-role key."""

from uuid import UUID

import httpx

from app.core.config import settings

TIMEOUT_SECONDS = 10


class SupabaseAdminError(Exception):
    """Raised when the Supabase Auth Admin API cannot complete a requested operation."""


class SupabaseAdminNotConfiguredError(SupabaseAdminError):
    """Raised when SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing or placeholder."""


class SupabaseUserNotFoundError(SupabaseAdminError):
    """Raised when the target user no longer exists in Supabase Auth."""


def is_configured() -> bool:
    """Return True when Supabase URL and service-role key are configured with non-placeholders."""
    url = settings.supabase_url.strip()
    key = settings.supabase_service_role_key.strip()
    if not url or not key:
        return False
    return not (
        url.startswith("https://your-") or "your-project-ref" in url or key.startswith("your-")
    )


def delete_auth_user(user_id: UUID) -> None:
    """Delete a user from Supabase Auth so cascade rules clean up user-owned records."""
    if not is_configured():
        raise SupabaseAdminNotConfiguredError(
            "Supabase admin credentials are not configured.",
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users/{user_id}"
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    try:
        response = httpx.delete(url, headers=headers, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise SupabaseAdminError(
            f"Could not reach Supabase Auth Admin API: {type(exc).__name__}",
        ) from exc

    if response.status_code == 404:
        raise SupabaseUserNotFoundError("User not found in Supabase Auth.")

    if not response.is_success:
        raise SupabaseAdminError(
            f"Supabase Auth Admin API answered {response.status_code}: {response.text[:300]}",
        )
