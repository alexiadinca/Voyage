"""Atomic, idempotent persistence for one-time welcome email delivery."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


class WelcomeEmailRepository(Protocol):
    """Persistence contract ensuring each user receives at most one welcome email."""

    def send_once(
        self,
        user_id: UUID,
        send_fn: Callable[[], None],
    ) -> tuple[Literal["sent", "already_sent"], datetime]: ...


class SQLAlchemyWelcomeEmailRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        bind = self._session.get_bind()
        return bind.dialect.name == "postgresql"

    def send_once(
        self,
        user_id: UUID,
        send_fn: Callable[[], None],
    ) -> tuple[Literal["sent", "already_sent"], datetime]:
        """Invoke ``send_fn`` at most once per user, guarded by a row lock on PostgreSQL."""
        user_id_str = str(user_id)
        is_pg = self._is_postgres()

        try:
            self._session.execute(
                text(
                    "insert into user_profiles (user_id) values (:user_id) "
                    "on conflict (user_id) do nothing",
                ),
                {"user_id": user_id_str},
            )

            lock_clause = " for update" if is_pg else ""
            row = self._session.execute(
                text(
                    "select welcome_email_sent_at from user_profiles "
                    f"where user_id = :user_id{lock_clause}",
                ),
                {"user_id": user_id_str},
            ).fetchone()

            existing = row[0] if row is not None else None
            if existing is not None:
                sent_at = (
                    datetime.fromisoformat(existing) if isinstance(existing, str) else existing
                )
                self._session.rollback()
                return "already_sent", sent_at

            send_fn()

            now = datetime.now(UTC)
            ts_val: datetime | str = now if is_pg else now.isoformat()
            self._session.execute(
                text(
                    """
                    update user_profiles
                    set
                        welcome_email_sent_at = :sent_at,
                        updated_at = :updated_at
                    where user_id = :user_id
                      and welcome_email_sent_at is null
                    """,
                ),
                {
                    "user_id": user_id_str,
                    "sent_at": ts_val,
                    "updated_at": ts_val,
                },
            )
            self._session.commit()
            return "sent", now
        except Exception:
            self._session.rollback()
            raise
