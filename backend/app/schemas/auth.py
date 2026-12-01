from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import APIModel


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


class AuthenticatedUser(BaseModel):
    """The signed-in user, as identified by a verified Supabase access token."""

    id: UUID
    email: str | None
    first_name: str | None
    last_name: str | None
    onboarding_completed: bool

    @classmethod
    def from_claims(cls, claims: dict[str, Any]) -> "AuthenticatedUser":
        meta: dict[str, Any] = claims.get("user_metadata") or {}
        return cls(
            id=claims["sub"],
            email=_text(claims.get("email")),
            first_name=_text(meta.get("first_name")),
            last_name=_text(meta.get("last_name")),
            onboarding_completed=meta.get("onboarding_completed") is True,
        )


class WelcomeEmailResponse(APIModel):
    """Outcome of triggering the post-verification welcome email."""

    status: Literal["sent", "already_sent", "skipped"] = Field(
        description="Whether a new welcome email was sent, already sent previously, or skipped.",
    )
    sent_at: datetime | None = Field(
        default=None,
        description="UTC timestamp when the welcome email was first sent, if applicable.",
    )
