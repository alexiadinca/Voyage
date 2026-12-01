"""Tracks which travelers have received the welcome email."""

from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

# One statement, so that of several simultaneous requests only one gets the address back.
_RESERVE_SQL = """
    update public.user_profiles as profile
    set welcome_sent_at = now()
    from auth.users as account
    where profile.user_id = :user_id
      and account.id = profile.user_id
      and profile.welcome_sent_at is null
      and account.email_confirmed_at is not null
      and account.email is not null
    returning account.email
"""

_RELEASE_SQL = """
    update public.user_profiles
    set welcome_sent_at = null
    where user_id = :user_id
"""

_VERIFIED_SQL = """
    select 1
    from auth.users
    where id = :user_id
      and email_confirmed_at is not null
"""


class WelcomeEmailRepository(Protocol):
    def reserve(self, user_id: UUID) -> str | None:
        """Marks the welcome email as sent and returns the address to send it to.

        Returns None when there is nothing to send: already marked, or email not verified.
        """

    def release(self, user_id: UUID) -> None:
        """Clears the mark so that a later request can try again."""

    def is_email_verified(self, user_id: UUID) -> bool: ...


class SQLAlchemyWelcomeEmailRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def reserve(self, user_id: UUID) -> str | None:
        email = self._session.execute(text(_RESERVE_SQL), {"user_id": user_id}).scalar()
        # Committed before sending, so other requests see the reservation.
        self._session.commit()
        return email

    def release(self, user_id: UUID) -> None:
        self._session.execute(text(_RELEASE_SQL), {"user_id": user_id})
        self._session.commit()

    def is_email_verified(self, user_id: UUID) -> bool:
        return self._session.execute(text(_VERIFIED_SQL), {"user_id": user_id}).scalar() == 1
