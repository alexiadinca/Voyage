"""Idempotent PostgreSQL loader for normalized POIs and coverage summaries (VOY-18)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from data.normalization.poi_normalizer import NormalizedPOI

UPSERT_POI_SQL = """
insert into public.points_of_interest (
    destination_id,
    destination_slug,
    osm_type,
    osm_id,
    name,
    category,
    interest_tags,
    latitude,
    longitude,
    description,
    admission_cost_eur,
    admission_fee_status,
    opening_hours,
    website,
    visit_duration_minutes,
    indoor_outdoor,
    source,
    source_attribution,
    source_imported_at,
    source_tags,
    curated_estimates,
    verification_status
)
values (
    %(destination_id)s,
    %(destination_slug)s,
    %(osm_type)s,
    %(osm_id)s,
    %(name)s,
    %(category)s,
    %(interest_tags)s,
    %(latitude)s,
    %(longitude)s,
    %(description)s,
    %(admission_cost_eur)s,
    %(admission_fee_status)s,
    %(opening_hours)s,
    %(website)s,
    %(visit_duration_minutes)s,
    %(indoor_outdoor)s,
    %(source)s,
    %(source_attribution)s,
    %(source_imported_at)s,
    %(source_tags)s::jsonb,
    %(curated_estimates)s::jsonb,
    %(verification_status)s
)
on conflict (destination_slug, osm_type, osm_id)
do update set
    destination_id = coalesce(excluded.destination_id, public.points_of_interest.destination_id),
    name = excluded.name,
    category = excluded.category,
    interest_tags = excluded.interest_tags,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    description = excluded.description,
    admission_cost_eur = excluded.admission_cost_eur,
    admission_fee_status = excluded.admission_fee_status,
    opening_hours = excluded.opening_hours,
    website = excluded.website,
    visit_duration_minutes = excluded.visit_duration_minutes,
    indoor_outdoor = excluded.indoor_outdoor,
    source = excluded.source,
    source_attribution = excluded.source_attribution,
    source_imported_at = excluded.source_imported_at,
    source_tags = excluded.source_tags,
    curated_estimates = excluded.curated_estimates,
    verification_status = case
        when public.points_of_interest.verification_status = 'manually_verified'
            then 'manually_verified'
        else excluded.verification_status
    end;
"""

UPSERT_COVERAGE_SQL = """
insert into public.destination_poi_coverage (
    destination_slug,
    destination_id,
    usable_poi_count,
    eligible_for_full_planning,
    category_counts,
    manual_verification_status,
    manual_verification_notes,
    last_imported_at
)
values (
    %(destination_slug)s,
    %(destination_id)s,
    %(usable_poi_count)s,
    %(eligible_for_full_planning)s,
    %(category_counts)s::jsonb,
    %(manual_verification_status)s,
    %(manual_verification_notes)s,
    %(last_imported_at)s
)
on conflict (destination_slug)
do update set
    destination_id = coalesce(
        excluded.destination_id,
        public.destination_poi_coverage.destination_id
    ),
    usable_poi_count = excluded.usable_poi_count,
    eligible_for_full_planning = excluded.eligible_for_full_planning,
    category_counts = excluded.category_counts,
    manual_verification_status = excluded.manual_verification_status,
    manual_verification_notes = excluded.manual_verification_notes,
    last_imported_at = excluded.last_imported_at;
"""


@dataclass(slots=True)
class UpsertStats:
    """Counts produced by an idempotent POI upsert run."""

    destination_slug: str
    inserted: int
    updated: int
    total_after_upsert: int


class InMemoryPOIStore:
    """In-memory mirror of the unique (destination_slug, osm_type, osm_id) upsert contract."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str, int], dict[str, Any]] = {}

    def upsert_destination_pois(
        self,
        destination_slug: str,
        pois: list[NormalizedPOI],
    ) -> UpsertStats:
        """Upsert normalized POIs using (destination_slug, osm_type, osm_id)."""
        inserted = 0
        updated = 0
        for poi in pois:
            key = (poi.destination_slug, poi.osm_type, poi.osm_id)
            if key in self._rows:
                updated += 1
            else:
                inserted += 1
            self._rows[key] = poi.to_dict()

        total = sum(1 for slug, _, _ in self._rows if slug == destination_slug)
        return UpsertStats(
            destination_slug=destination_slug,
            inserted=inserted,
            updated=updated,
            total_after_upsert=total,
        )

    def count_for_destination(self, destination_slug: str) -> int:
        """Return total stored POIs for one destination."""
        return sum(1 for slug, _, _ in self._rows if slug == destination_slug)


def _poi_to_sql_params(poi: NormalizedPOI, destination_id: str | None) -> dict[str, Any]:
    return {
        "destination_id": destination_id,
        "destination_slug": poi.destination_slug,
        "osm_type": poi.osm_type,
        "osm_id": poi.osm_id,
        "name": poi.name,
        "category": poi.category,
        "interest_tags": poi.interest_tags,
        "latitude": poi.latitude,
        "longitude": poi.longitude,
        "description": poi.description,
        "admission_cost_eur": poi.admission_cost_eur,
        "admission_fee_status": poi.admission_fee_status,
        "opening_hours": poi.opening_hours,
        "website": poi.website,
        "visit_duration_minutes": poi.visit_duration_minutes,
        "indoor_outdoor": poi.indoor_outdoor,
        "source": poi.source,
        "source_attribution": poi.source_attribution,
        "source_imported_at": poi.source_imported_at,
        "source_tags": json.dumps(poi.source_tags, ensure_ascii=False),
        "curated_estimates": json.dumps(poi.curated_estimates, ensure_ascii=False),
        "verification_status": poi.verification_status,
    }


def upsert_pois_to_postgres(
    destination_slug: str,
    pois: list[NormalizedPOI],
    *,
    database_url: str | None = None,
) -> UpsertStats:
    """Idempotently upsert normalized POIs into PostgreSQL via psycopg."""
    import psycopg

    conn_str = database_url or os.environ.get("DATABASE_URL")
    if not conn_str:
        raise RuntimeError("DATABASE_URL is not set. Pass --database-url or set DATABASE_URL.")

    with psycopg.connect(conn_str) as conn, conn.cursor() as cur:
        cur.execute("select to_regclass('public.destinations')")
        has_destinations = cur.fetchone()[0] is not None

        destination_id: str | None = None
        if has_destinations:
            cur.execute(
                "select id::text from public.destinations where slug = %s",
                (destination_slug,),
            )
            row = cur.fetchone()
            destination_id = row[0] if row else None

        cur.execute(
            "select count(*) from public.points_of_interest where destination_slug = %s",
            (destination_slug,),
        )
        before_count = int(cur.fetchone()[0])

        params = [_poi_to_sql_params(poi, destination_id) for poi in pois]
        if params:
            cur.executemany(UPSERT_POI_SQL, params)

        cur.execute(
            "select count(*) from public.points_of_interest where destination_slug = %s",
            (destination_slug,),
        )
        after_count = int(cur.fetchone()[0])
        conn.commit()

    inserted = max(0, after_count - before_count)
    updated = max(0, len(pois) - inserted)
    return UpsertStats(
        destination_slug=destination_slug,
        inserted=inserted,
        updated=updated,
        total_after_upsert=after_count,
    )


def upsert_coverage_to_postgres(
    coverage_row: dict[str, Any],
    *,
    database_url: str | None = None,
) -> None:
    """Publish a destination's coverage summary and eligibility flag into PostgreSQL."""
    import psycopg

    conn_str = database_url or os.environ.get("DATABASE_URL")
    if not conn_str:
        raise RuntimeError("DATABASE_URL is not set. Pass --database-url or set DATABASE_URL.")

    with psycopg.connect(conn_str) as conn, conn.cursor() as cur:
        cur.execute("select to_regclass('public.destinations')")
        has_destinations = cur.fetchone()[0] is not None

        destination_id: str | None = None
        if has_destinations:
            cur.execute(
                "select id::text from public.destinations where slug = %s",
                (coverage_row["destination_slug"],),
            )
            row = cur.fetchone()
            destination_id = row[0] if row else None

        cur.execute(
            UPSERT_COVERAGE_SQL,
            {
                "destination_slug": coverage_row["destination_slug"],
                "destination_id": destination_id,
                "usable_poi_count": coverage_row["usable_poi_count"],
                "eligible_for_full_planning": coverage_row["eligible_for_full_planning"],
                "category_counts": json.dumps(coverage_row["category_counts"], ensure_ascii=False),
                "manual_verification_status": coverage_row["manual_verification"]["status"],
                "manual_verification_notes": coverage_row["manual_verification"]["notes"],
                "last_imported_at": coverage_row["last_imported_at"],
            },
        )

        # If VOY-17 destinations table exposes an active flag, synchronize eligibility safely.
        if has_destinations and destination_id is not None:
            cur.execute(
                """
                select 1
                from information_schema.columns
                where table_schema = 'public'
                  and table_name = 'destinations'
                  and column_name = 'active'
                """
            )
            if cur.fetchone() is not None:
                cur.execute(
                    "update public.destinations set active = %s where id = %s",
                    (coverage_row["eligible_for_full_planning"], destination_id),
                )
        conn.commit()
