"""Read-only database queries for the Voyage destination catalog (VOY-17, VOY-62)."""

import json
from typing import Any, Protocol

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.schemas.destination import (
    DestinationAffordability,
    DestinationDetail,
    DestinationPlanningEligibility,
    DestinationPrimaryCategory,
    DestinationSummary,
    MonthlyClimateRecord,
)
from app.schemas.profile import InterestScores

_BASE_SELECT_SQL = """
    select
        d.id,
        d.slug,
        d.city,
        d.country,
        d.primary_category,
        d.latitude,
        d.longitude,
        d.timezone,
        d.description,
        d.supported_categories,
        d.active,
        f.culture_score,
        f.nature_score,
        f.adventure_score,
        f.relaxation_score,
        f.gastronomy_score,
        f.nightlife_score,
        f.beach_score,
        f.winter_sports_score,
        f.indicative_daily_cost_eur,
        f.accommodation_economy_eur,
        f.accommodation_standard_eur,
        f.accommodation_premium_eur,
        f.daily_food_eur,
        f.daily_local_transport_eur,
        f.crowding_index,
        c.usable_poi_count,
        c.eligible_for_full_planning,
        c.category_counts,
        c.manual_verification_status
    from destinations d
    inner join destination_features f
        on f.destination_id = d.id
    left join destination_poi_coverage c
        on c.destination_slug = d.slug
"""

_CLIMATE_SELECT_SQL = """
    select
        month,
        avg_temp_c,
        avg_precipitation_mm,
        rainy_days
    from destination_monthly_climate
    where destination_id = :destination_id
    order by month asc
"""


_CLIMATE_BATCH_SELECT_SQL = text(
    """
    select
        destination_id,
        month,
        avg_temp_c,
        avg_precipitation_mm,
        rainy_days
    from destination_monthly_climate
    where destination_id in :destination_ids
    order by destination_id asc, month asc
    """
).bindparams(bindparam("destination_ids", expanding=True))


class DestinationRepository(Protocol):
    """Persistence contract for listing and inspecting supported destinations."""

    def list_destinations(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = False,
        search: str | None = None,
    ) -> list[DestinationSummary]: ...

    def list_destinations_with_climate(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = True,
    ) -> list[DestinationDetail]: ...

    def get_destination_by_slug(self, slug: str) -> DestinationDetail | None: ...


def _parse_str_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, tuple):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            return [str(item) for item in parsed] if isinstance(parsed, list) else []
        if stripped.startswith("{") and stripped.endswith("}"):
            inner = stripped[1:-1].strip()
            if not inner:
                return []
            return [part.strip().strip('"') for part in inner.split(",")]
    return []


def _parse_int_dict(raw: Any) -> dict[str, int]:
    if isinstance(raw, str):
        stripped = raw.strip()
        raw = json.loads(stripped) if stripped else {}
    if isinstance(raw, dict):
        return {str(key): int(val) for key, val in raw.items()}
    return {}


def _row_to_destination_summary(row: Any) -> DestinationSummary:
    m = row._mapping
    eligible = (
        bool(m["eligible_for_full_planning"])
        if m["eligible_for_full_planning"] is not None
        else False
    )
    usable_count = int(m["usable_poi_count"]) if m["usable_poi_count"] is not None else 0
    manual_status = (
        str(m["manual_verification_status"])
        if m["manual_verification_status"] is not None
        else "pending"
    )

    return DestinationSummary(
        id=m["id"],
        slug=str(m["slug"]),
        city=str(m["city"]),
        country=str(m["country"]),
        primary_category=m["primary_category"],
        latitude=float(m["latitude"]),
        longitude=float(m["longitude"]),
        timezone=str(m["timezone"]),
        description=str(m["description"]),
        supported_categories=_parse_str_list(m["supported_categories"]),
        active=bool(m["active"]),
        interest_scores=InterestScores(
            culture=float(m["culture_score"]),
            nature=float(m["nature_score"]),
            adventure=float(m["adventure_score"]),
            relaxation=float(m["relaxation_score"]),
            gastronomy=float(m["gastronomy_score"]),
            nightlife=float(m["nightlife_score"]),
            beach=float(m["beach_score"]),
            winter_sports=float(m["winter_sports_score"]),
        ),
        affordability=DestinationAffordability(
            indicative_daily_cost_eur=float(m["indicative_daily_cost_eur"]),
            accommodation_economy_eur=float(m["accommodation_economy_eur"]),
            accommodation_standard_eur=float(m["accommodation_standard_eur"]),
            accommodation_premium_eur=float(m["accommodation_premium_eur"]),
            daily_food_eur=float(m["daily_food_eur"]),
            daily_local_transport_eur=float(m["daily_local_transport_eur"]),
            crowding_index=float(m["crowding_index"]),
        ),
        planning_eligibility=DestinationPlanningEligibility(
            eligible_for_full_planning=eligible,
            usable_poi_count=usable_count,
            category_counts=_parse_int_dict(m["category_counts"]),
            manual_verification_status=manual_status,
        ),
    )


class SQLAlchemyDestinationRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def list_destinations(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = False,
        search: str | None = None,
    ) -> list[DestinationSummary]:
        conditions: list[str] = []
        params: dict[str, Any] = {}

        if category is not None:
            conditions.append("d.primary_category = :category")
            params["category"] = category

        if eligible_only:
            if self._is_postgres():
                conditions.append(
                    "d.active = true and coalesce(c.eligible_for_full_planning, false) = true",
                )
            else:
                conditions.append(
                    "d.active = 1 and coalesce(c.eligible_for_full_planning, 0) = 1",
                )

        if search is not None and search.strip():
            conditions.append(
                "(lower(d.city) like :search or lower(d.country) like :search "
                "or lower(d.slug) like :search)",
            )
            params["search"] = f"%{search.strip().lower()}%"

        where_sql = f" where {' and '.join(conditions)}" if conditions else ""
        query = f"{_BASE_SELECT_SQL}{where_sql} order by d.city asc, d.slug asc"

        rows = self._session.execute(text(query), params).fetchall()
        return [_row_to_destination_summary(row) for row in rows]

    def list_destinations_with_climate(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = True,
    ) -> list[DestinationDetail]:
        """Return destinations with their 12 monthly climate records in two SQL queries."""
        summaries = self.list_destinations(category=category, eligible_only=eligible_only)
        if not summaries:
            return []

        ids = [str(item.id) for item in summaries]
        climate_rows = self._session.execute(
            _CLIMATE_BATCH_SELECT_SQL,
            {"destination_ids": ids},
        ).fetchall()

        climate_by_dest: dict[str, list[MonthlyClimateRecord]] = {}
        for row in climate_rows:
            m = row._mapping
            climate_by_dest.setdefault(str(m["destination_id"]), []).append(
                MonthlyClimateRecord(
                    month=int(m["month"]),
                    avg_temp_c=float(m["avg_temp_c"]),
                    avg_precipitation_mm=float(m["avg_precipitation_mm"]),
                    rainy_days=float(m["rainy_days"]),
                )
            )

        return [
            DestinationDetail(
                **summary.model_dump(),
                monthly_climate=climate_by_dest.get(str(summary.id), []),
            )
            for summary in summaries
        ]

    def get_destination_by_slug(self, slug: str) -> DestinationDetail | None:
        normalized_slug = slug.strip().lower()
        if not normalized_slug:
            return None

        row = self._session.execute(
            text(f"{_BASE_SELECT_SQL} where d.slug = :slug"),
            {"slug": normalized_slug},
        ).fetchone()
        if row is None:
            return None

        summary = _row_to_destination_summary(row)
        climate_rows = self._session.execute(
            text(_CLIMATE_SELECT_SQL),
            {"destination_id": str(summary.id)},
        ).fetchall()

        monthly_climate = [
            MonthlyClimateRecord(
                month=int(c._mapping["month"]),
                avg_temp_c=float(c._mapping["avg_temp_c"]),
                avg_precipitation_mm=float(c._mapping["avg_precipitation_mm"]),
                rainy_days=float(c._mapping["rainy_days"]),
            )
            for c in climate_rows
        ]
        return DestinationDetail(**summary.model_dump(), monthly_climate=monthly_climate)
