"""Read-only database queries for weather previews, destination climate, and indoor POI swaps."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.destination import DestinationPrimaryCategory
from app.services.weather.scoring import IndoorPoiCandidate, MonthlyClimateData


@dataclass(frozen=True)
class DestinationClimateBundle:
    """Destination metadata paired with its 12-month historical climate map."""

    id: UUID
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    latitude: float
    longitude: float
    timezone: str
    active: bool
    monthly_climate: dict[int, MonthlyClimateData]


class WeatherRepository(Protocol):
    """Persistence contract for loading destination climate bundles and indoor POIs."""

    def list_destinations_with_climate(
        self,
        *,
        destination_ids: Sequence[UUID] | None = None,
        category: DestinationPrimaryCategory | None = None,
    ) -> list[DestinationClimateBundle]: ...

    def get_destination_with_climate(
        self,
        destination_id: UUID,
    ) -> DestinationClimateBundle | None: ...

    def list_indoor_pois(
        self,
        *,
        destination_slug: str,
        exclude_poi_ids: Sequence[UUID] = (),
    ) -> list[IndoorPoiCandidate]: ...


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return {}
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _parse_interest_tags(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, (list, tuple)):
        return tuple(str(item) for item in raw)
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return tuple(str(item) for item in parsed)
        elif stripped.startswith("{") and stripped.endswith("}"):
            inner = stripped[1:-1].strip()
            if not inner:
                return ()
            return tuple(part.strip().strip('"') for part in inner.split(","))
    return ()


class SQLAlchemyWeatherRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def list_destinations_with_climate(
        self,
        *,
        destination_ids: Sequence[UUID] | None = None,
        category: DestinationPrimaryCategory | None = None,
    ) -> list[DestinationClimateBundle]:
        conditions: list[str] = []
        params: dict[str, Any] = {}

        if destination_ids is not None:
            unique_ids = list(dict.fromkeys(destination_ids))
            if not unique_ids:
                return []
            placeholders = ", ".join(f":id_{idx}" for idx in range(len(unique_ids)))
            for idx, uid in enumerate(unique_ids):
                params[f"id_{idx}"] = str(uid)
            conditions.append(f"d.id in ({placeholders})")

        if category is not None:
            conditions.append("d.primary_category = :category")
            params["category"] = category
            conditions.append("d.active = true" if self._is_postgres() else "d.active = 1")

        where_sql = f" where {' and '.join(conditions)}" if conditions else ""
        sql = f"""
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
                c.month,
                c.avg_temp_c,
                c.avg_precipitation_mm,
                c.rainy_days,
                c.precipitation_indicators
            from destinations d
            left join destination_monthly_climate c
                on c.destination_id = d.id
            {where_sql}
            order by d.city asc, d.slug asc, c.month asc
        """
        rows = self._session.execute(text(sql), params).fetchall()

        grouped: dict[UUID, dict[str, Any]] = {}
        for row in rows:
            m = row._mapping
            dest_id = UUID(str(m["id"]))
            entry = grouped.get(dest_id)
            if entry is None:
                entry = {
                    "id": dest_id,
                    "slug": str(m["slug"]),
                    "city": str(m["city"]),
                    "country": str(m["country"]),
                    "primary_category": m["primary_category"],
                    "latitude": float(m["latitude"]),
                    "longitude": float(m["longitude"]),
                    "timezone": str(m["timezone"]),
                    "active": bool(m["active"]),
                    "monthly_climate": {},
                }
                grouped[dest_id] = entry

            if m["month"] is not None:
                month_int = int(m["month"])
                entry["monthly_climate"][month_int] = MonthlyClimateData(
                    month=month_int,
                    avg_temp_c=float(m["avg_temp_c"]),
                    avg_precipitation_mm=float(m["avg_precipitation_mm"]),
                    rainy_days=float(m["rainy_days"]),
                    precipitation_indicators=_parse_json_dict(m["precipitation_indicators"]),
                )

        bundles = {dest_id: DestinationClimateBundle(**data) for dest_id, data in grouped.items()}
        if destination_ids is not None:
            return [bundles[uid] for uid in dict.fromkeys(destination_ids) if uid in bundles]
        return list(bundles.values())

    def get_destination_with_climate(
        self,
        destination_id: UUID,
    ) -> DestinationClimateBundle | None:
        items = self.list_destinations_with_climate(destination_ids=[destination_id])
        return items[0] if items else None

    def list_indoor_pois(
        self,
        *,
        destination_slug: str,
        exclude_poi_ids: Sequence[UUID] = (),
    ) -> list[IndoorPoiCandidate]:
        conditions = ["destination_slug = :slug", "indoor_outdoor = 'indoor'"]
        params: dict[str, Any] = {"slug": destination_slug.strip().lower()}

        unique_excluded = list(dict.fromkeys(exclude_poi_ids))
        if unique_excluded:
            placeholders = ", ".join(f":ex_{idx}" for idx in range(len(unique_excluded)))
            for idx, pid in enumerate(unique_excluded):
                params[f"ex_{idx}"] = str(pid)
            conditions.append(f"id not in ({placeholders})")

        where_sql = " and ".join(conditions)
        sql = f"""
            select
                id,
                name,
                category,
                interest_tags,
                latitude,
                longitude,
                visit_duration_minutes,
                admission_cost_eur,
                indoor_outdoor,
                popularity_score
            from points_of_interest
            where {where_sql}
            order by name asc, id asc
        """
        rows = self._session.execute(text(sql), params).fetchall()
        results: list[IndoorPoiCandidate] = []
        for row in rows:
            m = row._mapping
            raw_cost = m["admission_cost_eur"]
            raw_pop = m["popularity_score"]
            results.append(
                IndoorPoiCandidate(
                    id=UUID(str(m["id"])),
                    name=str(m["name"]),
                    category=str(m["category"]),
                    interest_tags=_parse_interest_tags(m["interest_tags"]),
                    latitude=float(m["latitude"]),
                    longitude=float(m["longitude"]),
                    visit_duration_minutes=int(m["visit_duration_minutes"]),
                    admission_cost_eur=float(raw_cost) if raw_cost is not None else None,
                    indoor_outdoor=str(m["indoor_outdoor"]),
                    popularity_score=float(raw_pop) if raw_pop is not None else None,
                ),
            )
        return results
