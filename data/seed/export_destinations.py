"""Export corrected destination features from the database back into seed files (VOY-134)."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from data.seed.seed_destinations import (
    DEFAULT_SEED_PATH,
    MIGRATIONS_DIR,
    SUPABASE_SEED_SQL_PATH,
    load_catalog_seed,
    validate_catalog_seed,
    write_seed_sql_files,
)

_SCORE_COLUMN_TO_JSON_KEY: tuple[tuple[str, str], ...] = (
    ("culture_score", "culture"),
    ("nature_score", "nature"),
    ("adventure_score", "adventure"),
    ("relaxation_score", "relaxation"),
    ("gastronomy_score", "gastronomy"),
    ("nightlife_score", "nightlife"),
    ("beach_score", "beach"),
    ("winter_sports_score", "winter_sports"),
)

_COST_COLUMNS: tuple[str, ...] = (
    "accommodation_economy_eur",
    "accommodation_standard_eur",
    "accommodation_premium_eur",
    "daily_food_eur",
    "daily_local_transport_eur",
)


@dataclass(frozen=True, slots=True)
class ExportDestinationsResult:
    """Summary of exported seed paths and formatted change log."""

    seed_path: Path
    seed_sql_path: Path | None
    migration_sql_path: Path | None
    updated_destinations: int
    change_count: int
    changelog_markdown: str


def _normalize_float(value: float, decimals: int) -> float | int:
    rounded = round(float(value), decimals)
    return rounded


def apply_db_features_to_seed_data(
    raw_seed: list[dict[str, Any]],
    db_features_by_slug: dict[str, dict[str, float]],
) -> tuple[list[dict[str, Any]], int]:
    """Update only changed feature values in raw_seed, preserving key order and untouched rows."""
    updated_count = 0

    for entry in raw_seed:
        slug = str(entry.get("slug", "")).strip().lower()
        db_row = db_features_by_slug.get(slug)
        if db_row is None:
            continue

        feat = entry["features"]
        scores = feat["interest_scores"]
        entry_changed = False

        for col_name, json_key in _SCORE_COLUMN_TO_JSON_KEY:
            if col_name not in db_row:
                continue
            new_val = _normalize_float(db_row[col_name], 4)
            if float(scores[json_key]) != new_val:
                scores[json_key] = new_val
                entry_changed = True

        if "crowding_index" in db_row:
            new_crowd = _normalize_float(db_row["crowding_index"], 4)
            if float(feat["crowding_index"]) != new_crowd:
                feat["crowding_index"] = new_crowd
                entry_changed = True

        cost_changed = False
        for cost_col in _COST_COLUMNS:
            if cost_col not in db_row:
                continue
            new_cost = _normalize_float(db_row[cost_col], 2)
            if float(feat[cost_col]) != new_cost:
                feat[cost_col] = new_cost
                cost_changed = True
                entry_changed = True

        if cost_changed or "indicative_daily_cost_eur" in db_row:
            expected_daily = _normalize_float(
                float(feat["accommodation_standard_eur"])
                + float(feat["daily_food_eur"])
                + float(feat["daily_local_transport_eur"]),
                2,
            )
            if float(feat["indicative_daily_cost_eur"]) != expected_daily:
                feat["indicative_daily_cost_eur"] = expected_daily
                entry_changed = True

        if entry_changed:
            updated_count += 1

    return raw_seed, updated_count


def format_change_log_markdown(changes: list[dict[str, Any]]) -> str:
    """Format destination feature change log rows as a Markdown table for a PR."""
    if not changes:
        return "No logged destination feature changes."

    lines = [
        "| Changed At | Changed By | Destination | Field | Old Value | New Value |",
        "|---|---|---|---|---:|---:|",
    ]
    for row in changes:
        changed_at = row.get("changed_at")
        if isinstance(changed_at, datetime):
            ts_str = changed_at.isoformat()
        else:
            ts_str = str(changed_at or "")
        actor = str(row.get("changed_by_email") or row.get("changed_by") or "unknown")
        dest_label = str(row.get("destination_city") or row.get("destination_slug") or "")
        field = str(row.get("field") or "")
        old_val = f"{float(row['old_value']):g}"
        new_val = f"{float(row['new_value']):g}"
        lines.append(
            f"| {ts_str} | {actor} | {dest_label} | `{field}` | {old_val} | {new_val} |"
        )
    return "\n".join(lines)


def _fetch_db_features_and_changes(
    session: Session,
) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
    is_pg = session.get_bind().dialect.name == "postgresql"
    feature_rows = session.execute(
        text(
            """
            select
                d.slug,
                f.culture_score,
                f.nature_score,
                f.adventure_score,
                f.relaxation_score,
                f.gastronomy_score,
                f.nightlife_score,
                f.beach_score,
                f.winter_sports_score,
                f.crowding_index,
                f.indicative_daily_cost_eur,
                f.accommodation_economy_eur,
                f.accommodation_standard_eur,
                f.accommodation_premium_eur,
                f.daily_food_eur,
                f.daily_local_transport_eur
            from destinations d
            inner join destination_features f on f.destination_id = d.id
            order by d.slug asc
            """
        )
    ).fetchall()

    db_features: dict[str, dict[str, float]] = {}
    for row in feature_rows:
        m = row._mapping
        slug = str(m["slug"]).strip().lower()
        db_features[slug] = {
            key: float(m[key])
            for key in m.keys()
            if key != "slug"
        }

    email_select = "u.email as changed_by_email" if is_pg else "null as changed_by_email"
    user_join = "left join auth.users u on u.id = c.changed_by" if is_pg else ""
    change_rows = session.execute(
        text(
            f"""
            select
                c.changed_at,
                c.changed_by,
                {email_select},
                d.slug as destination_slug,
                d.city as destination_city,
                c.field,
                c.old_value,
                c.new_value
            from destination_feature_changes c
            inner join destinations d on d.id = c.destination_id
            {user_join}
            order by c.changed_at desc, c.id desc
            """
        )
    ).fetchall()

    changes = [dict(row._mapping) for row in change_rows]
    return db_features, changes


def export_destinations_from_session(
    session: Session,
    *,
    seed_path: Path = DEFAULT_SEED_PATH,
    write_sql: bool = True,
    timestamp: str | None = None,
    seed_sql_path: Path = SUPABASE_SEED_SQL_PATH,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> ExportDestinationsResult:
    """Read DB features & change log, update seed JSON cleanly, validate, and emit SQL."""
    raw_seed = json.loads(seed_path.read_text(encoding="utf-8"))
    if not isinstance(raw_seed, list):
        raise ValueError(f"Expected a JSON array in {seed_path}.")

    db_features, changes = _fetch_db_features_and_changes(session)
    updated_seed, updated_destinations = apply_db_features_to_seed_data(raw_seed, db_features)

    seed_path.write_text(
        json.dumps(updated_seed, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    records = load_catalog_seed(seed_path)
    validate_catalog_seed(records)

    written_seed_sql: Path | None = None
    written_migration_sql: Path | None = None
    if write_sql:
        written_seed_sql, written_migration_sql = write_seed_sql_files(
            records,
            timestamp=timestamp,
            seed_sql_path=seed_sql_path,
            migrations_dir=migrations_dir,
        )

    return ExportDestinationsResult(
        seed_path=seed_path,
        seed_sql_path=written_seed_sql,
        migration_sql_path=written_migration_sql,
        updated_destinations=updated_destinations,
        change_count=len(changes),
        changelog_markdown=format_change_log_markdown(changes),
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export destination_features from PostgreSQL back to seed JSON and SQL."
    )
    parser.add_argument(
        "--seed-file",
        type=Path,
        default=DEFAULT_SEED_PATH,
        help="Path to data/seed/destinations_v1.json.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional SQLAlchemy database URL overriding DATABASE_URL.",
    )
    parser.add_argument(
        "--no-write-sql",
        action="store_true",
        help="Update seed JSON only without regenerating supabase/seed.sql and migration SQL.",
    )
    parser.add_argument(
        "--timestamp",
        default=None,
        help="Optional UTC migration timestamp (YYYYMMDDHHMMSS).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    raw_url = args.database_url or os.environ.get("DATABASE_URL")
    if not raw_url:
        raise RuntimeError("DATABASE_URL is not set. Pass --database-url or set DATABASE_URL.")
    if raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif raw_url.startswith("postgresql://"):
        raw_url = raw_url.replace("postgresql://", "postgresql+psycopg://", 1)

    engine = create_engine(raw_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with session_factory() as session:
            result = export_destinations_from_session(
                session,
                seed_path=args.seed_file,
                write_sql=not args.no_write_sql,
                timestamp=args.timestamp,
            )
    finally:
        engine.dispose()

    print(
        f"Updated {result.updated_destinations} destination(s) in {result.seed_path} "
        f"({result.change_count} logged change(s))."
    )
    if result.seed_sql_path and result.migration_sql_path:
        print(f"Wrote {result.seed_sql_path} and {result.migration_sql_path}.")
    print("\n## Destination Feature Change Log\n")
    print(result.changelog_markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
