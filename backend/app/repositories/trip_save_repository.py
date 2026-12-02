"""Transactional persistence for saving and reopening full trip itineraries (VOY-89)."""

import json
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.shortlist_repository import SQLAlchemyShortlistRepository
from app.repositories.trip_repository import SQLAlchemyTripRepository
from app.schemas.shortlist import TripShortlistItemInput
from app.schemas.trip_save import (
    SavedItineraryItemResponse,
    SavedTripDetailResponse,
    TripCostBreakdown,
    TripCostEstimateResponse,
)
from app.services.trip_schedule import (
    DestinationCostReference,
    NormalizedCostEstimate,
    NormalizedItineraryItem,
    PersistedItineraryItemRecord,
    PoiScheduleRecord,
)

_SAVED_ITEMS_SELECT_SQL = """
    select
        i.id,
        i.poi_id,
        p.name,
        p.category,
        p.latitude,
        p.longitude,
        i.scheduled_date,
        i.time_slot,
        i.start_time,
        i.end_time,
        i.position,
        p.opening_hours,
        i.opening_hours_status,
        i.opening_hours_warning,
        p.admission_cost_eur,
        p.admission_fee_status,
        p.indoor_outdoor,
        p.website,
        i.notes
    from itinerary_items i
    inner join points_of_interest p
        on p.id = i.poi_id
    where i.trip_id = :trip_id
    order by i.scheduled_date asc, i.position asc, i.start_time asc
"""

_COST_SELECT_SQL = """
    select
        estimated_total_eur,
        cost_breakdown,
        warnings,
        exclusions,
        is_indicative,
        calculated_at
    from trip_cost_estimates
    where trip_id = :trip_id
"""


class TripSaveRepository(Protocol):
    """Persistence contract for transactional trip saving and full itinerary retrieval."""

    def get_pois_for_schedule(self, poi_ids: list[UUID]) -> dict[UUID, PoiScheduleRecord]: ...

    def get_destination_cost_reference(
        self,
        destination_id: UUID,
    ) -> DestinationCostReference | None: ...

    def save_trip_transactionally(
        self,
        *,
        trip_id: UUID,
        user_id: UUID,
        items: list[NormalizedItineraryItem],
        shortlist: list[TripShortlistItemInput] | None,
        cost_estimate: NormalizedCostEstimate,
    ) -> SavedTripDetailResponse | None: ...

    def get_saved_trip_detail(
        self,
        trip_id: UUID,
        user_id: UUID,
    ) -> SavedTripDetailResponse | None: ...

    def list_itinerary_items_for_edit(
        self,
        trip_id: UUID,
    ) -> list[PersistedItineraryItemRecord]: ...

    def update_itinerary_items_transactionally(
        self,
        *,
        trip_id: UUID,
        user_id: UUID,
        items: list[NormalizedItineraryItem],
        created_at_by_item_id: dict[UUID, datetime],
        cost_estimate: NormalizedCostEstimate,
    ) -> SavedTripDetailResponse | None: ...


def _parse_date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))


def _parse_time(value: Any) -> time:
    if isinstance(value, time):
        return value
    return time.fromisoformat(str(value))


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _parse_decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_json_value(value: Any, default: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        return json.loads(stripped)
    return default


def _duration_minutes(start: time, end: time) -> int:
    start_mins = start.hour * 60 + start.minute
    end_mins = end.hour * 60 + end.minute
    return max(end_mins - start_mins, 1)


class SQLAlchemyTripSaveRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def get_pois_for_schedule(self, poi_ids: list[UUID]) -> dict[UUID, PoiScheduleRecord]:
        unique_ids = list(dict.fromkeys(poi_ids))
        if not unique_ids:
            return {}

        placeholders = ", ".join(f":id_{idx}" for idx in range(len(unique_ids)))
        params = {f"id_{idx}": str(poi_id) for idx, poi_id in enumerate(unique_ids)}

        rows = self._session.execute(
            text(
                f"select id, destination_id, destination_slug, category, "
                f"admission_cost_eur, admission_fee_status, opening_hours "
                f"from points_of_interest where id in ({placeholders})",
            ),
            params,
        ).fetchall()

        records: dict[UUID, PoiScheduleRecord] = {}
        for row in rows:
            m = row._mapping
            poi_uuid = UUID(str(m["id"]))
            dest_id = UUID(str(m["destination_id"])) if m["destination_id"] is not None else None
            raw_cost = m["admission_cost_eur"]
            records[poi_uuid] = PoiScheduleRecord(
                id=poi_uuid,
                destination_id=dest_id,
                destination_slug=str(m["destination_slug"]).strip().lower(),
                category=str(m["category"]),
                admission_cost_eur=_parse_decimal(raw_cost) if raw_cost is not None else None,
                admission_fee_status=str(m["admission_fee_status"]),
                opening_hours=(str(m["opening_hours"]) if m["opening_hours"] is not None else None),
            )
        return records

    def get_destination_cost_reference(
        self,
        destination_id: UUID,
    ) -> DestinationCostReference | None:
        row = self._session.execute(
            text(
                """
                select
                    accommodation_economy_eur,
                    accommodation_standard_eur,
                    accommodation_premium_eur,
                    daily_food_eur,
                    daily_local_transport_eur
                from destination_features
                where destination_id = :destination_id
                """,
            ),
            {"destination_id": str(destination_id)},
        ).fetchone()
        if row is None:
            return None

        m = row._mapping
        return DestinationCostReference(
            accommodation_economy_eur=_parse_decimal(m["accommodation_economy_eur"]),
            accommodation_standard_eur=_parse_decimal(m["accommodation_standard_eur"]),
            accommodation_premium_eur=_parse_decimal(m["accommodation_premium_eur"]),
            daily_food_eur=_parse_decimal(m["daily_food_eur"]),
            daily_local_transport_eur=_parse_decimal(m["daily_local_transport_eur"]),
        )

    def _replace_itinerary_items_and_cost(
        self,
        *,
        trip_id_str: str,
        items: list[NormalizedItineraryItem],
        cost_estimate: NormalizedCostEstimate,
        ts_val: Any,
        created_at_by_item_id: dict[UUID, datetime] | None = None,
    ) -> None:
        is_pg = self._is_postgres()
        breakdown_json = json.dumps(cost_estimate.cost_breakdown)
        warnings_json = json.dumps(cost_estimate.warnings)
        exclusions_json = json.dumps(cost_estimate.exclusions)
        breakdown_expr = "cast(:cost_breakdown as jsonb)" if is_pg else ":cost_breakdown"
        warnings_expr = "cast(:warnings as jsonb)" if is_pg else ":warnings"
        exclusions_expr = "cast(:exclusions as jsonb)" if is_pg else ":exclusions"

        self._session.execute(
            text("delete from itinerary_items where trip_id = :trip_id"),
            {"trip_id": trip_id_str},
        )
        item_rows = []
        for item in items:
            created_val = ts_val
            if created_at_by_item_id is not None and item.item_id in created_at_by_item_id:
                orig_created = created_at_by_item_id[item.item_id]
                created_val = orig_created if is_pg else orig_created.isoformat()
            item_rows.append(
                {
                    "id": str(item.item_id) if item.item_id is not None else str(uuid4()),
                    "trip_id": trip_id_str,
                    "poi_id": str(item.poi_id),
                    "scheduled_date": (
                        item.scheduled_date if is_pg else item.scheduled_date.isoformat()
                    ),
                    "time_slot": item.time_slot,
                    "start_time": item.start_time if is_pg else item.start_time.isoformat(),
                    "end_time": item.end_time if is_pg else item.end_time.isoformat(),
                    "position": item.position,
                    "opening_hours_status": item.opening_hours_status,
                    "opening_hours_warning": item.opening_hours_warning,
                    "notes": item.notes,
                    "created_at": created_val,
                    "updated_at": ts_val,
                },
            )

        self._session.execute(
            text(
                """
                insert into itinerary_items (
                    id,
                    trip_id,
                    poi_id,
                    scheduled_date,
                    time_slot,
                    start_time,
                    end_time,
                    position,
                    opening_hours_status,
                    opening_hours_warning,
                    notes,
                    created_at,
                    updated_at
                ) values (
                    :id,
                    :trip_id,
                    :poi_id,
                    :scheduled_date,
                    :time_slot,
                    :start_time,
                    :end_time,
                    :position,
                    :opening_hours_status,
                    :opening_hours_warning,
                    :notes,
                    :created_at,
                    :updated_at
                )
                """,
            ),
            item_rows,
        )

        self._session.execute(
            text("delete from trip_cost_estimates where trip_id = :trip_id"),
            {"trip_id": trip_id_str},
        )
        self._session.execute(
            text(
                f"""
                insert into trip_cost_estimates (
                    trip_id,
                    estimated_total_eur,
                    cost_breakdown,
                    warnings,
                    exclusions,
                    is_indicative,
                    calculated_at,
                    created_at,
                    updated_at
                ) values (
                    :trip_id,
                    :estimated_total_eur,
                    {breakdown_expr},
                    {warnings_expr},
                    {exclusions_expr},
                    :is_indicative,
                    :calculated_at,
                    :created_at,
                    :updated_at
                )
                """,
            ),
            {
                "trip_id": trip_id_str,
                "estimated_total_eur": (
                    cost_estimate.estimated_total_eur
                    if is_pg
                    else float(cost_estimate.estimated_total_eur)
                ),
                "cost_breakdown": breakdown_json,
                "warnings": warnings_json,
                "exclusions": exclusions_json,
                "is_indicative": (
                    cost_estimate.is_indicative if is_pg else int(cost_estimate.is_indicative)
                ),
                "calculated_at": ts_val,
                "created_at": ts_val,
                "updated_at": ts_val,
            },
        )

    def save_trip_transactionally(
        self,
        *,
        trip_id: UUID,
        user_id: UUID,
        items: list[NormalizedItineraryItem],
        shortlist: list[TripShortlistItemInput] | None,
        cost_estimate: NormalizedCostEstimate,
    ) -> SavedTripDetailResponse | None:
        now = datetime.now(UTC)
        is_pg = self._is_postgres()
        ts_val = now if is_pg else now.isoformat()
        trip_id_str = str(trip_id)
        user_id_str = str(user_id)

        try:
            if shortlist is not None:
                self._session.execute(
                    text("delete from trip_poi_selections where trip_id = :trip_id"),
                    {"trip_id": trip_id_str},
                )
                if shortlist:
                    shortlist_rows = [
                        {
                            "trip_id": trip_id_str,
                            "poi_id": str(entry.poi_id),
                            "selected_by_user": (
                                entry.selected_by_user if is_pg else int(entry.selected_by_user)
                            ),
                            "pinned": entry.pinned if is_pg else int(entry.pinned),
                            "created_at": ts_val,
                            "updated_at": ts_val,
                        }
                        for entry in shortlist
                    ]
                    self._session.execute(
                        text(
                            """
                            insert into trip_poi_selections (
                                trip_id,
                                poi_id,
                                selected_by_user,
                                pinned,
                                created_at,
                                updated_at
                            ) values (
                                :trip_id,
                                :poi_id,
                                :selected_by_user,
                                :pinned,
                                :created_at,
                                :updated_at
                            )
                            """,
                        ),
                        shortlist_rows,
                    )

            self._replace_itinerary_items_and_cost(
                trip_id_str=trip_id_str,
                items=items,
                cost_estimate=cost_estimate,
                ts_val=ts_val,
            )

            result = self._session.execute(
                text(
                    """
                    update trips
                    set
                        status = 'saved',
                        saved_at = :saved_at,
                        updated_at = :updated_at
                    where id = :trip_id
                      and user_id = :user_id
                      and status in ('draft', 'saved')
                    """,
                ),
                {
                    "trip_id": trip_id_str,
                    "user_id": user_id_str,
                    "saved_at": ts_val,
                    "updated_at": ts_val,
                },
            )
            if result.rowcount == 0:
                self._session.rollback()
                return None

            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_saved_trip_detail(trip_id, user_id)

    def list_itinerary_items_for_edit(
        self,
        trip_id: UUID,
    ) -> list[PersistedItineraryItemRecord]:
        rows = self._session.execute(
            text(
                """
                select
                    id,
                    poi_id,
                    scheduled_date,
                    time_slot,
                    start_time,
                    end_time,
                    position,
                    opening_hours_status,
                    opening_hours_warning,
                    notes,
                    created_at
                from itinerary_items
                where trip_id = :trip_id
                order by scheduled_date asc, position asc, start_time asc
                """,
            ),
            {"trip_id": str(trip_id)},
        ).fetchall()

        records: list[PersistedItineraryItemRecord] = []
        for row in rows:
            m = row._mapping
            records.append(
                PersistedItineraryItemRecord(
                    id=UUID(str(m["id"])),
                    poi_id=UUID(str(m["poi_id"])),
                    scheduled_date=_parse_date(m["scheduled_date"]),
                    time_slot=m["time_slot"],
                    start_time=_parse_time(m["start_time"]),
                    end_time=_parse_time(m["end_time"]),
                    position=int(m["position"]),
                    opening_hours_status=m["opening_hours_status"],
                    opening_hours_warning=(
                        str(m["opening_hours_warning"])
                        if m["opening_hours_warning"] is not None
                        else None
                    ),
                    notes=str(m["notes"]) if m["notes"] is not None else None,
                    created_at=_parse_datetime(m["created_at"]),
                ),
            )
        return records

    def update_itinerary_items_transactionally(
        self,
        *,
        trip_id: UUID,
        user_id: UUID,
        items: list[NormalizedItineraryItem],
        created_at_by_item_id: dict[UUID, datetime],
        cost_estimate: NormalizedCostEstimate,
    ) -> SavedTripDetailResponse | None:
        now = datetime.now(UTC)
        ts_val = now if self._is_postgres() else now.isoformat()
        trip_id_str = str(trip_id)
        user_id_str = str(user_id)

        try:
            self._replace_itinerary_items_and_cost(
                trip_id_str=trip_id_str,
                items=items,
                cost_estimate=cost_estimate,
                ts_val=ts_val,
                created_at_by_item_id=created_at_by_item_id,
            )

            result = self._session.execute(
                text(
                    """
                    update trips
                    set updated_at = :updated_at
                    where id = :trip_id
                      and user_id = :user_id
                      and status in ('draft', 'saved')
                    """,
                ),
                {
                    "trip_id": trip_id_str,
                    "user_id": user_id_str,
                    "updated_at": ts_val,
                },
            )
            if result.rowcount == 0:
                self._session.rollback()
                return None

            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_saved_trip_detail(trip_id, user_id)

    def get_saved_trip_detail(
        self,
        trip_id: UUID,
        user_id: UUID,
    ) -> SavedTripDetailResponse | None:
        trip = SQLAlchemyTripRepository(self._session).get_trip(trip_id, user_id)
        if trip is None:
            return None

        saved_at_row = self._session.execute(
            text("select saved_at from trips where id = :trip_id and user_id = :user_id"),
            {"trip_id": str(trip_id), "user_id": str(user_id)},
        ).fetchone()
        raw_saved_at = saved_at_row._mapping["saved_at"] if saved_at_row is not None else None
        saved_at = _parse_datetime(raw_saved_at) if raw_saved_at is not None else None

        shortlist = SQLAlchemyShortlistRepository(self._session).list_shortlist(trip_id)

        item_rows = self._session.execute(
            text(_SAVED_ITEMS_SELECT_SQL),
            {"trip_id": str(trip_id)},
        ).fetchall()
        itinerary_items: list[SavedItineraryItemResponse] = []
        for row in item_rows:
            m = row._mapping
            start_t = _parse_time(m["start_time"])
            end_t = _parse_time(m["end_time"])
            raw_cost = m["admission_cost_eur"]
            itinerary_items.append(
                SavedItineraryItemResponse(
                    id=UUID(str(m["id"])),
                    poi_id=UUID(str(m["poi_id"])),
                    name=str(m["name"]),
                    category=str(m["category"]),
                    latitude=float(m["latitude"]),
                    longitude=float(m["longitude"]),
                    scheduled_date=_parse_date(m["scheduled_date"]),
                    time_slot=m["time_slot"],
                    start_time=start_t,
                    end_time=end_t,
                    duration_minutes=_duration_minutes(start_t, end_t),
                    position=int(m["position"]),
                    opening_hours=(
                        str(m["opening_hours"]) if m["opening_hours"] is not None else None
                    ),
                    opening_hours_status=m["opening_hours_status"],
                    opening_hours_warning=(
                        str(m["opening_hours_warning"])
                        if m["opening_hours_warning"] is not None
                        else None
                    ),
                    admission_cost_eur=float(raw_cost) if raw_cost is not None else None,
                    admission_fee_status=str(m["admission_fee_status"]),
                    indoor_outdoor=str(m["indoor_outdoor"]),
                    website=str(m["website"]) if m["website"] is not None else None,
                    notes=str(m["notes"]) if m["notes"] is not None else None,
                ),
            )

        cost_row = self._session.execute(
            text(_COST_SELECT_SQL),
            {"trip_id": str(trip_id)},
        ).fetchone()
        cost_estimate: TripCostEstimateResponse | None = None
        if cost_row is not None:
            cm = cost_row._mapping
            est_total = _parse_decimal(cm["estimated_total_eur"])
            remaining = (trip.total_budget_eur - est_total).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            breakdown = TripCostBreakdown.model_validate(
                _parse_json_value(cm["cost_breakdown"], {}),
            )
            warnings = [str(w) for w in _parse_json_value(cm["warnings"], [])]
            exclusions = [str(e) for e in _parse_json_value(cm["exclusions"], [])]
            cost_estimate = TripCostEstimateResponse(
                estimated_total_eur=est_total,
                user_budget_eur=trip.total_budget_eur,
                remaining_budget_eur=remaining,
                cost_breakdown=breakdown,
                warnings=warnings,
                exclusions=exclusions,
                is_indicative=bool(cm["is_indicative"]),
                calculated_at=_parse_datetime(cm["calculated_at"]),
            )

        return SavedTripDetailResponse(
            **trip.model_dump(),
            saved_at=saved_at,
            shortlist=shortlist,
            itinerary_items=itinerary_items,
            cost_estimate=cost_estimate,
        )
