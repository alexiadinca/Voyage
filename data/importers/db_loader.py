"""Idempotent PostgreSQL loader for curated POIs and coverage summaries (VOY-18 / VOY-65)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from dotenv import dotenv_values

from data.normalization.poi_normalizer import NormalizedPOI

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BACKEND_ENV_PATH = REPO_ROOT / "backend" / ".env"

UPSERT_POI_SQL = """
insert into public.points_of_interest (
    destination_id,
    destination_slug,
    source_id,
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
    verification_status,
    price_level,
    rating,
    review_count,
    popularity_score,
    is_hidden_gem,
    wikidata_id,
    wikipedia_url,
    google_maps_url,
    image_url,
    image_attribution
)
values (
    %(destination_id)s,
    %(destination_slug)s,
    %(source_id)s,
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
    %(verification_status)s,
    %(price_level)s,
    %(rating)s,
    %(review_count)s,
    %(popularity_score)s,
    %(is_hidden_gem)s,
    %(wikidata_id)s,
    %(wikipedia_url)s,
    %(google_maps_url)s,
    %(image_url)s,
    %(image_attribution)s
)
on conflict (destination_slug, source, source_id)
do update set
    destination_id = coalesce(excluded.destination_id, public.points_of_interest.destination_id),
    osm_type = excluded.osm_type,
    osm_id = excluded.osm_id,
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
    source_attribution = excluded.source_attribution,
    source_imported_at = excluded.source_imported_at,
    source_tags = excluded.source_tags,
    curated_estimates = excluded.curated_estimates,
    price_level = excluded.price_level,
    rating = excluded.rating,
    review_count = excluded.review_count,
    popularity_score = excluded.popularity_score,
    is_hidden_gem = excluded.is_hidden_gem,
    wikidata_id = excluded.wikidata_id,
    wikipedia_url = excluded.wikipedia_url,
    google_maps_url = excluded.google_maps_url,
    image_url = coalesce(excluded.image_url, public.points_of_interest.image_url),
    image_attribution = coalesce(
        excluded.image_attribution,
        public.points_of_interest.image_attribution
    ),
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
    """In-memory mirror of the unique (destination_slug, source, source_id) upsert contract."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str, str], dict[str, Any]] = {}

    def upsert_destination_pois(
        self,
        destination_slug: str,
        pois: list[NormalizedPOI],
    ) -> UpsertStats:
        """Upsert normalized POIs in place using (destination_slug, source, source_id)."""
        inserted = 0
        updated = 0
        seen_in_batch: set[tuple[str, str, str]] = set()
        for poi in pois:
            key = (poi.destination_slug, poi.source, poi.source_id)
            if key in seen_in_batch:
                raise ValueError(f"Duplicate POI key in batch: {key}")
            seen_in_batch.add(key)

            existing = self._rows.get(key)
            record = poi.to_dict()
            if existing is not None:
                updated += 1
                record["id"] = existing["id"]
                if record.get("image_url") is None:
                    record["image_url"] = existing.get("image_url")
                if record.get("image_attribution") is None:
                    record["image_attribution"] = existing.get("image_attribution")
                if existing.get("verification_status") == "manually_verified":
                    record["verification_status"] = "manually_verified"
            else:
                inserted += 1
                record["id"] = str(uuid4())
            self._rows[key] = record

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

    def rows_for_destination(self, destination_slug: str) -> list[dict[str, Any]]:
        """Return stored POI records for one destination."""
        return [row for (slug, _, _), row in self._rows.items() if slug == destination_slug]


def _normalize_psycopg_url(conn_str: str) -> str:
    for prefix in ("postgresql+psycopg://", "postgresql+psycopg2://"):
        if conn_str.startswith(prefix):
            return "postgresql://" + conn_str[len(prefix) :]
    return conn_str


def _resolve_database_url(database_url: str | None) -> str:
    if database_url:
        return _normalize_psycopg_url(database_url)
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return _normalize_psycopg_url(env_url)
    if DEFAULT_BACKEND_ENV_PATH.exists():
        dotenv_url = dotenv_values(DEFAULT_BACKEND_ENV_PATH).get("DATABASE_URL")
        if dotenv_url:
            return _normalize_psycopg_url(str(dotenv_url))
    raise RuntimeError(
        "DATABASE_URL is not set. Pass --database-url, set DATABASE_URL, or configure backend/.env."
    )


def _poi_to_sql_params(poi: NormalizedPOI, destination_id: str | None) -> dict[str, Any]:
    return {
        "destination_id": destination_id,
        "destination_slug": poi.destination_slug,
        "source_id": poi.source_id,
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
        "price_level": poi.price_level,
        "rating": poi.rating,
        "review_count": poi.review_count,
        "popularity_score": poi.popularity_score,
        "is_hidden_gem": poi.is_hidden_gem,
        "wikidata_id": poi.wikidata_id,
        "wikipedia_url": poi.wikipedia_url,
        "google_maps_url": poi.google_maps_url,
        "image_url": poi.image_url,
        "image_attribution": poi.image_attribution,
    }


def upsert_pois_to_postgres(
    destination_slug: str,
    pois: list[NormalizedPOI],
    *,
    database_url: str | None = None,
) -> UpsertStats:
    """Idempotently upsert curated POIs into PostgreSQL in place via psycopg."""
    import psycopg

    seen_keys: set[tuple[str, str, str]] = set()
    for poi in pois:
        if poi.destination_slug != destination_slug:
            raise ValueError(
                f"POI '{poi.source_id}' has destination_slug '{poi.destination_slug}', "
                f"expected '{destination_slug}'."
            )
        key = (poi.destination_slug, poi.source, poi.source_id)
        if key in seen_keys:
            raise ValueError(f"Duplicate POI key in batch: {key}")
        seen_keys.add(key)

    conn_str = _resolve_database_url(database_url)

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
            if row is None:
                raise RuntimeError(
                    f"Destination slug '{destination_slug}' does not exist in public.destinations."
                )
            destination_id = row[0]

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

    conn_str = _resolve_database_url(database_url)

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

        # Synchronize eligibility flag if public.destinations exposes active.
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
