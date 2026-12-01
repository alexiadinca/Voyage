"""Owner-scoped persistence for trip drafts and effective trip preferences (VOY-59)."""

import json
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.trip import (
    EffectiveTripPreferences,
    TripDraftResponse,
    TripPreferenceOverrides,
)
from app.services.trip_draft import ComputedTripDraft

_TRIP_SELECT_SQL = """
    select
        id,
        user_id,
        destination_id,
        status,
        start_date,
        end_date,
        trip_days,
        total_budget_eur,
        traveler_count,
        budget_per_person_eur,
        preference_overrides,
        effective_preferences,
        profile_revision,
        created_at,
        updated_at
    from trips
    where id = :trip_id and user_id = :user_id
"""


class TripRepository(Protocol):
    """Persistence contract for creating, reading, and updating owner-scoped trip drafts."""

    def destination_exists_and_active(self, destination_id: UUID) -> bool: ...

    def create_trip(self, user_id: UUID, draft: ComputedTripDraft) -> TripDraftResponse: ...

    def get_trip(self, trip_id: UUID, user_id: UUID) -> TripDraftResponse | None: ...

    def update_trip_draft(
        self,
        trip_id: UUID,
        user_id: UUID,
        draft: ComputedTripDraft,
    ) -> TripDraftResponse | None: ...


def _parse_date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _parse_decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return {}
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _row_to_trip_response(row: Any) -> TripDraftResponse:
    m = row._mapping
    overrides_raw = _parse_json_object(m["preference_overrides"])
    effective_raw = _parse_json_object(m["effective_preferences"])

    return TripDraftResponse(
        id=UUID(str(m["id"])),
        user_id=UUID(str(m["user_id"])),
        destination_id=UUID(str(m["destination_id"])) if m["destination_id"] is not None else None,
        status=m["status"],
        start_date=_parse_date(m["start_date"]),
        end_date=_parse_date(m["end_date"]),
        trip_days=int(m["trip_days"]),
        total_budget_eur=_parse_decimal(m["total_budget_eur"]),
        traveler_count=int(m["traveler_count"]),
        budget_per_person_eur=_parse_decimal(m["budget_per_person_eur"]),
        preference_overrides=TripPreferenceOverrides.model_validate(overrides_raw),
        effective_preferences=EffectiveTripPreferences.model_validate(effective_raw),
        profile_revision=(
            int(m["profile_revision"]) if m["profile_revision"] is not None else None
        ),
        created_at=_parse_datetime(m["created_at"]),
        updated_at=_parse_datetime(m["updated_at"]),
    )


class SQLAlchemyTripRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def destination_exists_and_active(self, destination_id: UUID) -> bool:
        active_clause = "active = true" if self._is_postgres() else "active = 1"
        row = self._session.execute(
            text(f"select 1 from destinations where id = :destination_id and {active_clause}"),
            {"destination_id": str(destination_id)},
        ).fetchone()
        return row is not None

    def create_trip(self, user_id: UUID, draft: ComputedTripDraft) -> TripDraftResponse:
        trip_id = uuid4()
        now = datetime.now(UTC)
        is_pg = self._is_postgres()

        overrides_json = json.dumps(draft.preference_overrides)
        effective_json = json.dumps(draft.effective_preferences.model_dump())

        overrides_expr = (
            "cast(:preference_overrides as jsonb)" if is_pg else ":preference_overrides"
        )
        effective_expr = (
            "cast(:effective_preferences as jsonb)" if is_pg else ":effective_preferences"
        )

        dest_id_str = str(draft.destination_id) if draft.destination_id is not None else None
        params = {
            "id": str(trip_id),
            "user_id": str(user_id),
            "destination_id": dest_id_str,
            "status": "draft",
            "start_date": draft.start_date if is_pg else draft.start_date.isoformat(),
            "end_date": draft.end_date if is_pg else draft.end_date.isoformat(),
            "trip_days": draft.trip_days,
            "total_budget_eur": draft.total_budget_eur if is_pg else float(draft.total_budget_eur),
            "traveler_count": draft.traveler_count,
            "budget_per_person_eur": (
                draft.budget_per_person_eur if is_pg else float(draft.budget_per_person_eur)
            ),
            "preference_overrides": overrides_json,
            "effective_preferences": effective_json,
            "profile_revision": draft.profile_revision,
            "created_at": now if is_pg else now.isoformat(),
            "updated_at": now if is_pg else now.isoformat(),
        }

        try:
            self._session.execute(
                text(
                    f"""
                    insert into trips (
                        id,
                        user_id,
                        destination_id,
                        status,
                        start_date,
                        end_date,
                        trip_days,
                        total_budget_eur,
                        traveler_count,
                        budget_per_person_eur,
                        preference_overrides,
                        effective_preferences,
                        profile_revision,
                        created_at,
                        updated_at
                    ) values (
                        :id,
                        :user_id,
                        :destination_id,
                        :status,
                        :start_date,
                        :end_date,
                        :trip_days,
                        :total_budget_eur,
                        :traveler_count,
                        :budget_per_person_eur,
                        {overrides_expr},
                        {effective_expr},
                        :profile_revision,
                        :created_at,
                        :updated_at
                    )
                    """,
                ),
                params,
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        created = self.get_trip(trip_id, user_id)
        assert created is not None
        return created

    def get_trip(self, trip_id: UUID, user_id: UUID) -> TripDraftResponse | None:
        row = self._session.execute(
            text(_TRIP_SELECT_SQL),
            {"trip_id": str(trip_id), "user_id": str(user_id)},
        ).fetchone()
        if row is None:
            return None
        return _row_to_trip_response(row)

    def update_trip_draft(
        self,
        trip_id: UUID,
        user_id: UUID,
        draft: ComputedTripDraft,
    ) -> TripDraftResponse | None:
        now = datetime.now(UTC)
        is_pg = self._is_postgres()

        overrides_json = json.dumps(draft.preference_overrides)
        effective_json = json.dumps(draft.effective_preferences.model_dump())

        overrides_expr = (
            "cast(:preference_overrides as jsonb)" if is_pg else ":preference_overrides"
        )
        effective_expr = (
            "cast(:effective_preferences as jsonb)" if is_pg else ":effective_preferences"
        )

        dest_id_str = str(draft.destination_id) if draft.destination_id is not None else None
        params = {
            "trip_id": str(trip_id),
            "user_id": str(user_id),
            "destination_id": dest_id_str,
            "start_date": draft.start_date if is_pg else draft.start_date.isoformat(),
            "end_date": draft.end_date if is_pg else draft.end_date.isoformat(),
            "trip_days": draft.trip_days,
            "total_budget_eur": draft.total_budget_eur if is_pg else float(draft.total_budget_eur),
            "traveler_count": draft.traveler_count,
            "budget_per_person_eur": (
                draft.budget_per_person_eur if is_pg else float(draft.budget_per_person_eur)
            ),
            "preference_overrides": overrides_json,
            "effective_preferences": effective_json,
            "profile_revision": draft.profile_revision,
            "updated_at": now if is_pg else now.isoformat(),
        }

        try:
            result = self._session.execute(
                text(
                    f"""
                    update trips
                    set
                        destination_id = :destination_id,
                        start_date = :start_date,
                        end_date = :end_date,
                        trip_days = :trip_days,
                        total_budget_eur = :total_budget_eur,
                        traveler_count = :traveler_count,
                        budget_per_person_eur = :budget_per_person_eur,
                        preference_overrides = {overrides_expr},
                        effective_preferences = {effective_expr},
                        profile_revision = :profile_revision,
                        updated_at = :updated_at
                    where id = :trip_id and user_id = :user_id and status = 'draft'
                    """,
                ),
                params,
            )
            if result.rowcount == 0:
                self._session.rollback()
                return None
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_trip(trip_id, user_id)
