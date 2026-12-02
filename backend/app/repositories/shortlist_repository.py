"""Transactional persistence for trip POI shortlists and destination ownership checks (VOY-77)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.shortlist import TripShortlistItem, TripShortlistItemInput

_SHORTLIST_SELECT_SQL = """
    select
        s.poi_id,
        s.selected_by_user,
        s.pinned,
        p.name,
        p.category,
        p.latitude,
        p.longitude,
        p.visit_duration_minutes,
        p.admission_cost_eur,
        p.admission_fee_status,
        p.opening_hours,
        p.indoor_outdoor,
        p.website,
        s.created_at,
        s.updated_at
    from trip_poi_selections s
    inner join points_of_interest p
        on p.id = s.poi_id
    where s.trip_id = :trip_id
    order by s.pinned desc, s.selected_by_user desc, s.created_at asc, p.name asc
"""


@dataclass(frozen=True)
class PoiDestinationRecord:
    """Minimal POI ownership metadata used to validate destination membership."""

    id: UUID
    destination_id: UUID | None
    destination_slug: str


class ShortlistRepository(Protocol):
    """Persistence contract for reading and replacing a trip's POI shortlist."""

    def get_pois_by_ids(self, poi_ids: list[UUID]) -> dict[UUID, PoiDestinationRecord]: ...

    def list_shortlist(self, trip_id: UUID) -> list[TripShortlistItem]: ...

    def replace_shortlist(
        self,
        trip_id: UUID,
        items: list[TripShortlistItemInput],
    ) -> list[TripShortlistItem]: ...


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _row_to_shortlist_item(row: Any) -> TripShortlistItem:
    m = row._mapping
    raw_cost = m["admission_cost_eur"]
    return TripShortlistItem(
        poi_id=UUID(str(m["poi_id"])),
        selected_by_user=bool(m["selected_by_user"]),
        pinned=bool(m["pinned"]),
        name=str(m["name"]),
        category=str(m["category"]),
        latitude=float(m["latitude"]),
        longitude=float(m["longitude"]),
        visit_duration_minutes=int(m["visit_duration_minutes"]),
        admission_cost_eur=float(raw_cost) if raw_cost is not None else None,
        admission_fee_status=str(m["admission_fee_status"]),
        opening_hours=str(m["opening_hours"]) if m["opening_hours"] is not None else None,
        indoor_outdoor=str(m["indoor_outdoor"]),
        website=str(m["website"]) if m["website"] is not None else None,
        created_at=_parse_datetime(m["created_at"]),
        updated_at=_parse_datetime(m["updated_at"]),
    )


class SQLAlchemyShortlistRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def get_pois_by_ids(self, poi_ids: list[UUID]) -> dict[UUID, PoiDestinationRecord]:
        unique_ids = list(dict.fromkeys(poi_ids))
        if not unique_ids:
            return {}

        placeholders = ", ".join(f":id_{idx}" for idx in range(len(unique_ids)))
        params = {f"id_{idx}": str(poi_id) for idx, poi_id in enumerate(unique_ids)}

        rows = self._session.execute(
            text(
                f"select id, destination_id, destination_slug "
                f"from points_of_interest where id in ({placeholders})",
            ),
            params,
        ).fetchall()

        records: dict[UUID, PoiDestinationRecord] = {}
        for row in rows:
            m = row._mapping
            poi_uuid = UUID(str(m["id"]))
            dest_id = UUID(str(m["destination_id"])) if m["destination_id"] is not None else None
            records[poi_uuid] = PoiDestinationRecord(
                id=poi_uuid,
                destination_id=dest_id,
                destination_slug=str(m["destination_slug"]).strip().lower(),
            )
        return records

    def list_shortlist(self, trip_id: UUID) -> list[TripShortlistItem]:
        rows = self._session.execute(
            text(_SHORTLIST_SELECT_SQL),
            {"trip_id": str(trip_id)},
        ).fetchall()
        return [_row_to_shortlist_item(row) for row in rows]

    def replace_shortlist(
        self,
        trip_id: UUID,
        items: list[TripShortlistItemInput],
    ) -> list[TripShortlistItem]:
        now = datetime.now(UTC)
        is_pg = self._is_postgres()
        ts_val = now if is_pg else now.isoformat()
        trip_id_str = str(trip_id)

        try:
            self._session.execute(
                text("delete from trip_poi_selections where trip_id = :trip_id"),
                {"trip_id": trip_id_str},
            )

            if items:
                rows = [
                    {
                        "trip_id": trip_id_str,
                        "poi_id": str(item.poi_id),
                        "selected_by_user": (
                            item.selected_by_user if is_pg else int(item.selected_by_user)
                        ),
                        "pinned": item.pinned if is_pg else int(item.pinned),
                        "created_at": ts_val,
                        "updated_at": ts_val,
                    }
                    for item in items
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
                    rows,
                )

            self._session.execute(
                text("update trips set updated_at = :updated_at where id = :trip_id"),
                {"trip_id": trip_id_str, "updated_at": ts_val},
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.list_shortlist(trip_id)
