"""Repository for admin user management, bootstrap promotion, and role checks."""

from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.admin import (
    AdminUserDetailResponse,
    AdminUserSummary,
    UpdateAdminStatusResponse,
)
from app.schemas.profile import InterestScores, TravelPreferences

_LIST_USERS_SQL = """
    select
        account.id as user_id,
        coalesce(account.email, '') as email,
        account.created_at as created_at,
        (account.email_confirmed_at is not null) as email_verified,
        coalesce(profile.onboarding_completed, false) as onboarding_completed,
        coalesce(profile.is_admin, false) as is_admin
    from auth.users as account
    left join user_profiles as profile
        on profile.user_id = account.id
    order by account.created_at desc, account.id asc
"""

_USER_DETAIL_SQL = """
    select
        account.id as user_id,
        coalesce(account.email, '') as email,
        account.created_at as created_at,
        (account.email_confirmed_at is not null) as email_verified,
        coalesce(profile.is_admin, false) as is_admin,
        coalesce(profile.onboarding_completed, false) as onboarding_completed,
        profile.questionnaire_version as questionnaire_version,
        coalesce(profile.profile_revision, 0) as profile_revision,
        profile.completed_at as completed_at,
        profile.culture_score as culture_score,
        profile.nature_score as nature_score,
        profile.adventure_score as adventure_score,
        profile.relaxation_score as relaxation_score,
        profile.gastronomy_score as gastronomy_score,
        profile.nightlife_score as nightlife_score,
        profile.beach_score as beach_score,
        profile.winter_sports_score as winter_sports_score,
        profile.travel_pace as travel_pace,
        profile.preferred_environment as preferred_environment,
        profile.climate_preference as climate_preference,
        profile.crowd_tolerance as crowd_tolerance,
        profile.planning_style as planning_style,
        profile.comfort_preference as comfort_preference
    from auth.users as account
    left join user_profiles as profile
        on profile.user_id = account.id
    where account.id = :user_id
"""


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


class AdminRepository(Protocol):
    """Persistence contract for admin role checks and user management."""

    def is_admin(self, user_id: UUID) -> bool: ...

    def promote_if_bootstrap_admin(
        self,
        user_id: UUID,
        admin_emails: frozenset[str],
    ) -> bool: ...

    def list_users(self) -> list[AdminUserSummary]: ...

    def get_user_detail(self, user_id: UUID) -> AdminUserDetailResponse | None: ...

    def get_user_admin_status(self, user_id: UUID) -> bool | None: ...

    def set_admin_status(
        self,
        user_id: UUID,
        is_admin: bool,
    ) -> UpdateAdminStatusResponse | None: ...

    def delete_training_examples(self, user_id: UUID) -> int: ...


class SQLAlchemyAdminRepository:
    """PostgreSQL (and SQLite test) admin repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def is_admin(self, user_id: UUID) -> bool:
        val = self._session.execute(
            text("select is_admin from user_profiles where user_id = :user_id"),
            {"user_id": str(user_id)},
        ).scalar()
        return bool(val) if val is not None else False

    def promote_if_bootstrap_admin(
        self,
        user_id: UUID,
        admin_emails: frozenset[str],
    ) -> bool:
        if not admin_emails:
            return False
        if self.is_admin(user_id):
            return True

        row = self._session.execute(
            text("select email, email_confirmed_at from auth.users where id = :user_id"),
            {"user_id": str(user_id)},
        ).fetchone()
        if row is None:
            return False

        mapping = row._mapping
        email = mapping["email"]
        email_confirmed_at = mapping["email_confirmed_at"]
        if (
            email_confirmed_at is not None
            and isinstance(email, str)
            and email.strip().lower() in admin_emails
        ):
            self._session.execute(
                text(
                    "insert into user_profiles (user_id, is_admin) values (:user_id, true) "
                    "on conflict (user_id) do update set is_admin = true"
                ),
                {"user_id": str(user_id)},
            )
            self._session.commit()
            return True

        return False

    def list_users(self) -> list[AdminUserSummary]:
        rows = self._session.execute(text(_LIST_USERS_SQL)).fetchall()
        results: list[AdminUserSummary] = []
        for row in rows:
            mapping = row._mapping
            created_at = _parse_datetime(mapping["created_at"])
            assert created_at is not None
            results.append(
                AdminUserSummary(
                    user_id=UUID(str(mapping["user_id"])),
                    email=str(mapping["email"] or ""),
                    created_at=created_at,
                    email_verified=bool(mapping["email_verified"]),
                    onboarding_completed=bool(mapping["onboarding_completed"]),
                    is_admin=bool(mapping["is_admin"]),
                )
            )
        return results

    def get_user_detail(self, user_id: UUID) -> AdminUserDetailResponse | None:
        row = self._session.execute(
            text(_USER_DETAIL_SQL),
            {"user_id": str(user_id)},
        ).fetchone()
        if row is None:
            return None

        mapping = row._mapping
        created_at = _parse_datetime(mapping["created_at"])
        assert created_at is not None
        completed = bool(mapping["onboarding_completed"])
        version = (
            int(mapping["questionnaire_version"])
            if mapping["questionnaire_version"] is not None
            else None
        )
        revision = int(mapping["profile_revision"] or 0)

        if not completed:
            return AdminUserDetailResponse(
                user_id=UUID(str(mapping["user_id"])),
                email=str(mapping["email"] or ""),
                created_at=created_at,
                email_verified=bool(mapping["email_verified"]),
                is_admin=bool(mapping["is_admin"]),
                onboarding_completed=False,
                questionnaire_version=version,
                profile_revision=revision,
            )

        return AdminUserDetailResponse(
            user_id=UUID(str(mapping["user_id"])),
            email=str(mapping["email"] or ""),
            created_at=created_at,
            email_verified=bool(mapping["email_verified"]),
            is_admin=bool(mapping["is_admin"]),
            onboarding_completed=True,
            questionnaire_version=version,
            profile_revision=revision,
            completed_at=_parse_datetime(mapping["completed_at"]),
            interest_scores=InterestScores(
                culture=float(mapping["culture_score"]),
                nature=float(mapping["nature_score"]),
                adventure=float(mapping["adventure_score"]),
                relaxation=float(mapping["relaxation_score"]),
                gastronomy=float(mapping["gastronomy_score"]),
                nightlife=float(mapping["nightlife_score"]),
                beach=float(mapping["beach_score"]),
                winter_sports=float(mapping["winter_sports_score"]),
            ),
            travel_preferences=TravelPreferences(
                travel_pace=mapping["travel_pace"],
                preferred_environment=mapping["preferred_environment"],
                climate_preference=mapping["climate_preference"],
                crowd_tolerance=mapping["crowd_tolerance"],
                planning_style=mapping["planning_style"],
                comfort_preference=mapping["comfort_preference"],
            ),
        )

    def get_user_admin_status(self, user_id: UUID) -> bool | None:
        row = self._session.execute(
            text(
                """
                select coalesce(profile.is_admin, false) as is_admin
                from auth.users as account
                left join user_profiles as profile
                    on profile.user_id = account.id
                where account.id = :user_id
                """
            ),
            {"user_id": str(user_id)},
        ).fetchone()
        if row is None:
            return None
        return bool(row._mapping["is_admin"])

    def set_admin_status(
        self,
        user_id: UUID,
        is_admin: bool,
    ) -> UpdateAdminStatusResponse | None:
        if self.get_user_admin_status(user_id) is None:
            return None

        self._session.execute(
            text(
                "insert into user_profiles (user_id, is_admin) values (:user_id, :is_admin) "
                "on conflict (user_id) do update set is_admin = :is_admin"
            ),
            {"user_id": str(user_id), "is_admin": is_admin},
        )
        self._session.commit()
        return UpdateAdminStatusResponse(user_id=user_id, is_admin=is_admin)

    def delete_training_examples(self, user_id: UUID) -> int:
        """Delete the user's ML examples, which no foreign key removes, and return the count."""
        try:
            result = self._session.execute(
                text("delete from ml_destination_examples where user_id = :user_id"),
                {"user_id": str(user_id)},
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return result.rowcount
