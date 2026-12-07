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
    TripDestinationSummary,
    TripDraftResponse,
    TripListFilter,
    TripListItem,
    TripPreferenceOverrides,
)
from app.services.trip_draft import ComputedTripDraft, DestinationCandidate

_TRIP_SELECT_SQL = """
    select
        t.id,
        t.user_id,
        t.destination_id,
        t.status,
        t.start_date,
        t.end_date,
        t.trip_days,
        t.total_budget_eur,
        t.traveler_count,
        t.travel_group,
        t.children_count,
        t.budget_per_person_eur,
        t.preference_overrides,
        t.effective_preferences,
        t.profile_revision,
        t.created_at,
        t.updated_at,
        d.slug as dest_slug,
        d.city as dest_city,
        d.country as dest_country,
        d.primary_category as dest_primary_category,
        d.latitude as dest_latitude,
        d.longitude as dest_longitude,
        d.timezone as dest_timezone,
        c.eligible_for_full_planning as dest_eligible_for_full_planning,
        c.usable_poi_count as dest_usable_poi_count
    from trips t
    left join destinations d
        on d.id = t.destination_id
    left join destination_poi_coverage c
        on c.destination_slug = d.slug
    where t.id = :trip_id and t.user_id = :user_id
"""

_DESTINATION_CANDIDATE_SQL = """
    select
        d.id,
        d.slug,
        d.city,
        d.country,
        d.primary_category,
        d.latitude,
        d.longitude,
        d.timezone,
        d.active,
        c.eligible_for_full_planning,
        c.usable_poi_count
    from destinations d
    left join destination_poi_coverage c
        on c.destination_slug = d.slug
"""


class TripRepository(Protocol):
    """Persistence contract for creating, reading, and updating owner-scoped trip drafts."""

    def get_destination_candidate(
        self,
        *,
        destination_id: UUID | None = None,
        destination_slug: str | None = None,
    ) -> DestinationCandidate | None: ...

    def create_trip(self, user_id: UUID, draft: ComputedTripDraft) -> TripDraftResponse: ...

    def get_trip(self, trip_id: UUID, user_id: UUID) -> TripDraftResponse | None: ...

    def update_trip_draft(
        self,
        trip_id: UUID,
        user_id: UUID,
        draft: ComputedTripDraft,
    ) -> TripDraftResponse | None: ...

    def set_trip_destination(
        self,
        trip_id: UUID,
        user_id: UUID,
        destination_id: UUID,
    ) -> TripDraftResponse | None: ...

    def list_trips(
        self,
        user_id: UUID,
        *,
        status: TripListFilter = "saved",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[TripListItem], int]: ...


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


_RETIRED_PREFERENCE_KEYS = frozenset({"preferred_environment", "planning_style"})


def _strip_retired_preferences(raw: dict[str, Any]) -> dict[str, Any]:
    cleaned = {k: v for k, v in raw.items() if k not in _RETIRED_PREFERENCE_KEYS}
    overridden = cleaned.get("overridden_fields")
    if isinstance(overridden, list):
        cleaned["overridden_fields"] = [
            field for field in overridden if field not in _RETIRED_PREFERENCE_KEYS
        ]
    return cleaned


def _row_to_trip_response(row: Any) -> TripDraftResponse:
    m = row._mapping
    overrides_raw = _strip_retired_preferences(_parse_json_object(m["preference_overrides"]))
    effective_raw = _strip_retired_preferences(_parse_json_object(m["effective_preferences"]))

    destination_id = UUID(str(m["destination_id"])) if m["destination_id"] is not None else None
    destination: TripDestinationSummary | None = None
    if destination_id is not None and m["dest_slug"] is not None:
        destination = TripDestinationSummary(
            id=destination_id,
            slug=str(m["dest_slug"]),
            city=str(m["dest_city"]),
            country=str(m["dest_country"]),
            primary_category=m["dest_primary_category"],
            latitude=float(m["dest_latitude"]),
            longitude=float(m["dest_longitude"]),
            timezone=str(m["dest_timezone"]),
            eligible_for_full_planning=bool(m["dest_eligible_for_full_planning"]),
            usable_poi_count=(
                int(m["dest_usable_poi_count"]) if m["dest_usable_poi_count"] is not None else 0
            ),
        )

    return TripDraftResponse(
        id=UUID(str(m["id"])),
        user_id=UUID(str(m["user_id"])),
        destination_id=destination_id,
        destination=destination,
        status=m["status"],
        start_date=_parse_date(m["start_date"]),
        end_date=_parse_date(m["end_date"]),
        trip_days=int(m["trip_days"]),
        total_budget_eur=_parse_decimal(m["total_budget_eur"]),
        traveler_count=int(m["traveler_count"]),
        travel_group=m["travel_group"],
        children_count=int(m["children_count"] or 0),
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

    def get_destination_candidate(
        self,
        *,
        destination_id: UUID | None = None,
        destination_slug: str | None = None,
    ) -> DestinationCandidate | None:
        if destination_id is not None:
            where_clause = "where d.id = :destination_id"
            params: dict[str, Any] = {"destination_id": str(destination_id)}
        elif destination_slug is not None:
            normalized_slug = destination_slug.strip().lower()
            if not normalized_slug:
                return None
            where_clause = "where d.slug = :destination_slug"
            params = {"destination_slug": normalized_slug}
        else:
            return None

        row = self._session.execute(
            text(f"{_DESTINATION_CANDIDATE_SQL} {where_clause}"),
            params,
        ).fetchone()
        if row is None:
            return None

        m = row._mapping
        return DestinationCandidate(
            id=UUID(str(m["id"])),
            slug=str(m["slug"]),
            city=str(m["city"]),
            country=str(m["country"]),
            primary_category=m["primary_category"],
            latitude=float(m["latitude"]),
            longitude=float(m["longitude"]),
            timezone=str(m["timezone"]),
            active=bool(m["active"]),
            eligible_for_full_planning=bool(m["eligible_for_full_planning"]),
            usable_poi_count=int(m["usable_poi_count"]) if m["usable_poi_count"] is not None else 0,
        )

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
            "travel_group": draft.travel_group,
            "children_count": draft.children_count,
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
                        travel_group,
                        children_count,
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
                        :travel_group,
                        :children_count,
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
            "travel_group": draft.travel_group,
            "children_count": draft.children_count,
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
                        travel_group = :travel_group,
                        children_count = :children_count,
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

    def set_trip_destination(
        self,
        trip_id: UUID,
        user_id: UUID,
        destination_id: UUID,
    ) -> TripDraftResponse | None:
        now = datetime.now(UTC)
        is_pg = self._is_postgres()
        params = {
            "trip_id": str(trip_id),
            "user_id": str(user_id),
            "destination_id": str(destination_id),
            "updated_at": now if is_pg else now.isoformat(),
        }

        try:
            result = self._session.execute(
                text(
                    """
                    update trips
                    set
                        destination_id = :destination_id,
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

    def list_trips(
        self,
        user_id: UUID,
        *,
        status: TripListFilter = "saved",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[TripListItem], int]:
        conditions = ["t.user_id = :user_id"]
        params: dict[str, Any] = {"user_id": str(user_id), "limit": limit, "offset": offset}
        if status != "all":
            conditions.append("t.status = :status")
            params["status"] = status

        where_sql = f"where {' and '.join(conditions)}"

        total = int(
            self._session.execute(
                text(f"select count(*) from trips t {where_sql}"),
                params,
            ).scalar_one(),
        )
        if total == 0:
            return [], 0

        rows = self._session.execute(
            text(
                f"""
                select
                    t.id,
                    t.status,
                    t.destination_id,
                    d.slug as dest_slug,
                    d.city as dest_city,
                    d.country as dest_country,
                    t.start_date,
                    t.end_date,
                    t.trip_days,
                    (
                        select count(*)
                        from itinerary_items i
                        where i.trip_id = t.id
                    ) as stop_count,
                    t.total_budget_eur,
                    t.traveler_count,
                    t.travel_group,
                    t.children_count,
                    t.budget_per_person_eur,
                    e.estimated_total_eur,
                    t.saved_at,
                    t.created_at,
                    t.updated_at
                from trips t
                left join destinations d
                    on d.id = t.destination_id
                left join trip_cost_estimates e
                    on e.trip_id = t.id
                {where_sql}
                order by coalesce(t.saved_at, t.updated_at) desc, t.created_at desc, t.id asc
                limit :limit offset :offset
                """,
            ),
            params,
        ).fetchall()

        items: list[TripListItem] = []
        for row in rows:
            m = row._mapping
            trip_days = int(m["trip_days"])
            items.append(
                TripListItem(
                    id=UUID(str(m["id"])),
                    status=m["status"],
                    destination_id=(
                        UUID(str(m["destination_id"])) if m["destination_id"] is not None else None
                    ),
                    destination_slug=(str(m["dest_slug"]) if m["dest_slug"] is not None else None),
                    destination=str(m["dest_city"]) if m["dest_city"] is not None else None,
                    country=str(m["dest_country"]) if m["dest_country"] is not None else None,
                    start_date=_parse_date(m["start_date"]),
                    end_date=_parse_date(m["end_date"]),
                    trip_days=trip_days,
                    day_count=trip_days,
                    stop_count=int(m["stop_count"] or 0),
                    total_budget_eur=_parse_decimal(m["total_budget_eur"]),
                    traveler_count=int(m["traveler_count"]),
                    travel_group=m["travel_group"],
                    children_count=int(m["children_count"] or 0),
                    budget_per_person_eur=_parse_decimal(m["budget_per_person_eur"]),
                    estimated_total_eur=(
                        _parse_decimal(m["estimated_total_eur"])
                        if m["estimated_total_eur"] is not None
                        else None
                    ),
                    saved_at=_parse_datetime(m["saved_at"]) if m["saved_at"] is not None else None,
                    created_at=_parse_datetime(m["created_at"]),
                    updated_at=_parse_datetime(m["updated_at"]),
                ),
            )

        return items, total
