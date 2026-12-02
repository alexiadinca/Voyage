"""35-destination catalog validator, SQL generator, and database seeder (VOY-17, VOY-61)."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEED_PATH = Path(__file__).resolve().with_name("destinations_v1.json")
SUPABASE_SEED_SQL_PATH = REPO_ROOT / "supabase" / "seed.sql"
MIGRATIONS_DIR = REPO_ROOT / "supabase" / "migrations"
SEED_MIGRATION_SQL_PATH = MIGRATIONS_DIR / "20261201230500_seed_destination_catalog.sql"

EXPECTED_TOTAL_DESTINATIONS = 35
EXPECTED_CATEGORY_COUNTS: dict[str, int] = {
    "city_break_cultural": 17,
    "beach_seaside": 11,
    "mountain_ski": 4,
    "nature_adventure": 3,
}
INTEREST_KEYS: tuple[str, ...] = (
    "culture",
    "nature",
    "adventure",
    "relaxation",
    "gastronomy",
    "nightlife",
    "beach",
    "winter_sports",
)
VALID_POI_CATEGORIES: frozenset[str] = frozenset(
    {
        "museum",
        "landmark",
        "park",
        "restaurant",
        "cafe",
        "nature",
        "adventure",
        "entertainment",
        "nightlife",
        "other",
    }
)


@dataclass(frozen=True, slots=True)
class MonthlyClimateSeed:
    """Historical monthly temperature and precipitation record for one destination."""

    month: int
    avg_temp_c: float
    avg_precipitation_mm: float
    rainy_days: float


@dataclass(frozen=True, slots=True)
class DestinationFeaturesSeed:
    """Eight interest scores, EUR cost references, and crowding indicator for a destination."""

    interest_scores: dict[str, float]
    indicative_daily_cost_eur: float
    accommodation_economy_eur: float
    accommodation_standard_eur: float
    accommodation_premium_eur: float
    daily_food_eur: float
    daily_local_transport_eur: float
    crowding_index: float


@dataclass(frozen=True, slots=True)
class DestinationSeed:
    """Complete catalog record for one supported Voyage destination."""

    id: str
    slug: str
    city: str
    country: str
    primary_category: str
    latitude: float
    longitude: float
    timezone: str
    description: str
    supported_categories: tuple[str, ...]
    active: bool
    features: DestinationFeaturesSeed
    monthly_climate: tuple[MonthlyClimateSeed, ...]


def stable_destination_uuid(slug: str) -> str:
    """Return the deterministic UUIDv5 assigned to a destination slug."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"voyage.destination.{slug}"))


def load_catalog_seed(path: Path = DEFAULT_SEED_PATH) -> list[DestinationSeed]:
    """Load the destination catalog seed JSON into typed dataclasses."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"Expected a JSON array in {path}.")

    records: list[DestinationSeed] = []
    for item in raw:
        feat = item["features"]
        climate = tuple(
            MonthlyClimateSeed(
                month=int(row["month"]),
                avg_temp_c=float(row["avg_temp_c"]),
                avg_precipitation_mm=float(row["avg_precipitation_mm"]),
                rainy_days=float(row["rainy_days"]),
            )
            for row in item["monthly_climate"]
        )
        records.append(
            DestinationSeed(
                id=str(item["id"]),
                slug=str(item["slug"]),
                city=str(item["city"]),
                country=str(item["country"]),
                primary_category=str(item["primary_category"]),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                timezone=str(item["timezone"]),
                description=str(item["description"]),
                supported_categories=tuple(str(cat) for cat in item["supported_categories"]),
                active=bool(item.get("active", True)),
                features=DestinationFeaturesSeed(
                    interest_scores={k: float(feat["interest_scores"][k]) for k in INTEREST_KEYS},
                    indicative_daily_cost_eur=float(feat["indicative_daily_cost_eur"]),
                    accommodation_economy_eur=float(feat["accommodation_economy_eur"]),
                    accommodation_standard_eur=float(feat["accommodation_standard_eur"]),
                    accommodation_premium_eur=float(feat["accommodation_premium_eur"]),
                    daily_food_eur=float(feat["daily_food_eur"]),
                    daily_local_transport_eur=float(feat["daily_local_transport_eur"]),
                    crowding_index=float(feat["crowding_index"]),
                ),
                monthly_climate=climate,
            )
        )
    return records


def validate_catalog_seed(records: list[DestinationSeed]) -> None:
    """Validate completeness, uniqueness, category counts, and numeric invariants."""
    if len(records) != EXPECTED_TOTAL_DESTINATIONS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_DESTINATIONS} destinations, found {len(records)}."
        )

    seen_ids: set[str] = set()
    seen_slugs: set[str] = set()
    category_counts: dict[str, int] = {key: 0 for key in EXPECTED_CATEGORY_COUNTS}

    for dest in records:
        if not dest.slug or dest.slug != dest.slug.strip().lower():
            raise ValueError(f"Invalid destination slug: {dest.slug!r}")
        if dest.slug in seen_slugs:
            raise ValueError(f"Duplicate destination slug: {dest.slug}")
        seen_slugs.add(dest.slug)

        expected_id = stable_destination_uuid(dest.slug)
        if dest.id != expected_id:
            raise ValueError(
                f"Destination {dest.slug} has id {dest.id}, expected UUID {expected_id}."
            )
        if dest.id in seen_ids:
            raise ValueError(f"Duplicate destination id: {dest.id}")
        seen_ids.add(dest.id)

        if dest.primary_category not in EXPECTED_CATEGORY_COUNTS:
            raise ValueError(
                f"Destination {dest.slug} has invalid category {dest.primary_category!r}."
            )
        category_counts[dest.primary_category] += 1

        if not (-90.0 <= dest.latitude <= 90.0) or not (-180.0 <= dest.longitude <= 180.0):
            raise ValueError(f"Destination {dest.slug} has out-of-range coordinates.")

        try:
            ZoneInfo(dest.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(
                f"Destination {dest.slug} has invalid timezone {dest.timezone!r}."
            ) from exc

        if not dest.description.strip():
            raise ValueError(f"Destination {dest.slug} has an empty description.")

        if not dest.supported_categories:
            raise ValueError(f"Destination {dest.slug} has no supported_categories.")
        unknown_cats = set(dest.supported_categories) - VALID_POI_CATEGORIES
        if unknown_cats:
            raise ValueError(
                f"Destination {dest.slug} has invalid supported_categories: {sorted(unknown_cats)}"
            )

        feat = dest.features
        for key in INTEREST_KEYS:
            score = feat.interest_scores.get(key)
            if score is None or not (0.0 <= score <= 1.0):
                raise ValueError(
                    f"Destination {dest.slug} interest score {key!r} out of range: {score!r}"
                )

        if not (0.0 <= feat.crowding_index <= 1.0):
            raise ValueError(f"Destination {dest.slug} crowding_index out of range.")

        if (
            feat.accommodation_economy_eur <= 0
            or feat.accommodation_standard_eur <= 0
            or feat.accommodation_premium_eur <= 0
            or feat.daily_food_eur <= 0
            or feat.daily_local_transport_eur < 0
            or feat.indicative_daily_cost_eur <= 0
        ):
            raise ValueError(f"Destination {dest.slug} has invalid EUR cost values.")

        if not (
            feat.accommodation_economy_eur
            <= feat.accommodation_standard_eur
            <= feat.accommodation_premium_eur
        ):
            raise ValueError(f"Destination {dest.slug} accommodation tiers must be ordered.")

        months = [row.month for row in dest.monthly_climate]
        if months != list(range(1, 13)):
            raise ValueError(f"Destination {dest.slug} must provide months 1..12 in order.")
        for row in dest.monthly_climate:
            if row.avg_precipitation_mm < 0 or not (0.0 <= row.rainy_days <= 31.0):
                raise ValueError(
                    f"Destination {dest.slug} month {row.month} has invalid precipitation metrics."
                )

    if category_counts != EXPECTED_CATEGORY_COUNTS:
        raise ValueError(
            f"Category counts {category_counts} do not match expected {EXPECTED_CATEGORY_COUNTS}."
        )


def _sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql_text_array(values: tuple[str, ...]) -> str:
    items = ", ".join(_sql_str(v) for v in values)
    return f"array[{items}]::text[]"


def _affordability_payload(features: DestinationFeaturesSeed) -> dict[str, float]:
    return {
        "currency": "EUR",
        "indicative_daily_cost_eur": features.indicative_daily_cost_eur,
        "accommodation_economy_eur": features.accommodation_economy_eur,
        "accommodation_standard_eur": features.accommodation_standard_eur,
        "accommodation_premium_eur": features.accommodation_premium_eur,
        "daily_food_eur": features.daily_food_eur,
        "daily_local_transport_eur": features.daily_local_transport_eur,
        "crowding_index": features.crowding_index,
    }


def _precipitation_payload(climate: MonthlyClimateSeed) -> dict[str, float]:
    return {
        "avg_precipitation_mm": climate.avg_precipitation_mm,
        "rainy_days": climate.rainy_days,
    }


def render_seed_sql(records: list[DestinationSeed]) -> str:
    """Render an idempotent PostgreSQL seed script that preserves existing destination IDs."""
    validate_catalog_seed(records)

    lines: list[str] = [
        "-- Idempotent seed data for the 35 supported Voyage destinations (VOY-17, VOY-61).",
        "-- Re-running preserves existing destination UUIDs and updates catalog metadata safely.",
        "",
    ]

    for dest in records:
        feat = dest.features
        interest_json = json.dumps(feat.interest_scores, ensure_ascii=False)
        afford_json = json.dumps(_affordability_payload(feat), ensure_ascii=False)

        lines.extend(
            [
                "insert into public.destinations (",
                "    id, slug, city, country, primary_category, latitude, longitude,",
                "    timezone, description, supported_categories, active",
                ") values (",
                f"    {_sql_str(dest.id)}::uuid,",
                f"    {_sql_str(dest.slug)},",
                f"    {_sql_str(dest.city)},",
                f"    {_sql_str(dest.country)},",
                f"    {_sql_str(dest.primary_category)},",
                f"    {dest.latitude:.4f},",
                f"    {dest.longitude:.4f},",
                f"    {_sql_str(dest.timezone)},",
                f"    {_sql_str(dest.description)},",
                f"    {_sql_text_array(dest.supported_categories)},",
                f"    {'true' if dest.active else 'false'}",
                ")",
                "on conflict (slug) do update set",
                "    city = excluded.city,",
                "    country = excluded.country,",
                "    primary_category = excluded.primary_category,",
                "    latitude = excluded.latitude,",
                "    longitude = excluded.longitude,",
                "    timezone = excluded.timezone,",
                "    description = excluded.description,",
                "    supported_categories = excluded.supported_categories;",
                "",
                "insert into public.destination_features (",
                "    destination_id,",
                "    culture_score, nature_score, adventure_score, relaxation_score,",
                "    gastronomy_score, nightlife_score, beach_score, winter_sports_score,",
                "    interest_category_scores,",
                "    indicative_daily_cost_eur, accommodation_economy_eur,",
                "    accommodation_standard_eur, accommodation_premium_eur,",
                "    daily_food_eur, daily_local_transport_eur,",
                "    affordability_indicators, crowding_index",
                ") values (",
                f"    (select id from public.destinations where slug = {_sql_str(dest.slug)}),",
                f"    {feat.interest_scores['culture']:.4f},",
                f"    {feat.interest_scores['nature']:.4f},",
                f"    {feat.interest_scores['adventure']:.4f},",
                f"    {feat.interest_scores['relaxation']:.4f},",
                f"    {feat.interest_scores['gastronomy']:.4f},",
                f"    {feat.interest_scores['nightlife']:.4f},",
                f"    {feat.interest_scores['beach']:.4f},",
                f"    {feat.interest_scores['winter_sports']:.4f},",
                f"    {_sql_str(interest_json)}::jsonb,",
                f"    {feat.indicative_daily_cost_eur:.2f},",
                f"    {feat.accommodation_economy_eur:.2f},",
                f"    {feat.accommodation_standard_eur:.2f},",
                f"    {feat.accommodation_premium_eur:.2f},",
                f"    {feat.daily_food_eur:.2f},",
                f"    {feat.daily_local_transport_eur:.2f},",
                f"    {_sql_str(afford_json)}::jsonb,",
                f"    {feat.crowding_index:.4f}",
                ")",
                "on conflict (destination_id) do update set",
                "    culture_score = excluded.culture_score,",
                "    nature_score = excluded.nature_score,",
                "    adventure_score = excluded.adventure_score,",
                "    relaxation_score = excluded.relaxation_score,",
                "    gastronomy_score = excluded.gastronomy_score,",
                "    nightlife_score = excluded.nightlife_score,",
                "    beach_score = excluded.beach_score,",
                "    winter_sports_score = excluded.winter_sports_score,",
                "    interest_category_scores = excluded.interest_category_scores,",
                "    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,",
                "    accommodation_economy_eur = excluded.accommodation_economy_eur,",
                "    accommodation_standard_eur = excluded.accommodation_standard_eur,",
                "    accommodation_premium_eur = excluded.accommodation_premium_eur,",
                "    daily_food_eur = excluded.daily_food_eur,",
                "    daily_local_transport_eur = excluded.daily_local_transport_eur,",
                "    affordability_indicators = excluded.affordability_indicators,",
                "    crowding_index = excluded.crowding_index;",
                "",
                "insert into public.destination_monthly_climate (",
                "    destination_id, month, avg_temp_c, avg_precipitation_mm,",
                "    rainy_days, precipitation_indicators",
                ") values",
            ]
        )

        climate_rows = []
        for row in dest.monthly_climate:
            precip_json = json.dumps(_precipitation_payload(row), ensure_ascii=False)
            climate_rows.append(
                f"    ((select id from public.destinations where slug = {_sql_str(dest.slug)}), "
                f"{row.month}, {row.avg_temp_c:.2f}, {row.avg_precipitation_mm:.2f}, "
                f"{row.rainy_days:.1f}, {_sql_str(precip_json)}::jsonb)"
            )
        lines.append(",\n".join(climate_rows))
        lines.extend(
            [
                "on conflict (destination_id, month) do update set",
                "    avg_temp_c = excluded.avg_temp_c,",
                "    avg_precipitation_mm = excluded.avg_precipitation_mm,",
                "    rainy_days = excluded.rainy_days,",
                "    precipitation_indicators = excluded.precipitation_indicators;",
                "",
            ]
        )

    lines.extend(
        [
            "do $$",
            "begin",
            "    if to_regclass('public.points_of_interest') is not null then",
            "        update public.points_of_interest as poi",
            "        set destination_id = dest.id",
            "        from public.destinations as dest",
            "        where poi.destination_slug = dest.slug",
            "          and poi.destination_id is distinct from dest.id;",
            "    end if;",
            "",
            "    if to_regclass('public.destination_poi_coverage') is not null then",
            "        update public.destination_poi_coverage as cov",
            "        set destination_id = dest.id",
            "        from public.destinations as dest",
            "        where cov.destination_slug = dest.slug",
            "          and cov.destination_id is distinct from dest.id;",
            "    end if;",
            "end;",
            "$$;",
            "",
        ]
    )
    return "\n".join(lines)


def seed_destinations_to_session(session: Session, records: list[DestinationSeed]) -> int:
    """Idempotently upsert all 35 destinations, features, and monthly climate rows."""
    validate_catalog_seed(records)
    is_pg = session.get_bind().dialect.name == "postgresql"

    categories_expr = "cast(:supported_categories as text[])" if is_pg else ":supported_categories"
    jsonb_expr = (
        (lambda param: f"cast(:{param} as jsonb)") if is_pg else (lambda param: f":{param}")
    )

    try:
        for dest in records:
            feat = dest.features
            session.execute(
                text(
                    f"""
                    insert into destinations (
                        id, slug, city, country, primary_category, latitude, longitude,
                        timezone, description, supported_categories, active
                    ) values (
                        :id, :slug, :city, :country, :primary_category, :latitude, :longitude,
                        :timezone, :description, {categories_expr}, :active
                    )
                    on conflict (slug) do update set
                        city = excluded.city,
                        country = excluded.country,
                        primary_category = excluded.primary_category,
                        latitude = excluded.latitude,
                        longitude = excluded.longitude,
                        timezone = excluded.timezone,
                        description = excluded.description,
                        supported_categories = excluded.supported_categories
                    """
                ),
                {
                    "id": dest.id,
                    "slug": dest.slug,
                    "city": dest.city,
                    "country": dest.country,
                    "primary_category": dest.primary_category,
                    "latitude": dest.latitude,
                    "longitude": dest.longitude,
                    "timezone": dest.timezone,
                    "description": dest.description,
                    "supported_categories": (
                        list(dest.supported_categories)
                        if is_pg
                        else json.dumps(list(dest.supported_categories))
                    ),
                    "active": dest.active if is_pg else int(dest.active),
                },
            )

            resolved_id_row = session.execute(
                text("select id from destinations where slug = :slug"),
                {"slug": dest.slug},
            ).fetchone()
            assert resolved_id_row is not None
            destination_id = str(resolved_id_row[0])

            session.execute(
                text(
                    f"""
                    insert into destination_features (
                        destination_id,
                        culture_score, nature_score, adventure_score, relaxation_score,
                        gastronomy_score, nightlife_score, beach_score, winter_sports_score,
                        interest_category_scores,
                        indicative_daily_cost_eur, accommodation_economy_eur,
                        accommodation_standard_eur, accommodation_premium_eur,
                        daily_food_eur, daily_local_transport_eur,
                        affordability_indicators, crowding_index
                    ) values (
                        :destination_id,
                        :culture_score, :nature_score, :adventure_score, :relaxation_score,
                        :gastronomy_score, :nightlife_score, :beach_score, :winter_sports_score,
                        {jsonb_expr("interest_category_scores")},
                        :indicative_daily_cost_eur, :accommodation_economy_eur,
                        :accommodation_standard_eur, :accommodation_premium_eur,
                        :daily_food_eur, :daily_local_transport_eur,
                        {jsonb_expr("affordability_indicators")}, :crowding_index
                    )
                    on conflict (destination_id) do update set
                        culture_score = excluded.culture_score,
                        nature_score = excluded.nature_score,
                        adventure_score = excluded.adventure_score,
                        relaxation_score = excluded.relaxation_score,
                        gastronomy_score = excluded.gastronomy_score,
                        nightlife_score = excluded.nightlife_score,
                        beach_score = excluded.beach_score,
                        winter_sports_score = excluded.winter_sports_score,
                        interest_category_scores = excluded.interest_category_scores,
                        indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
                        accommodation_economy_eur = excluded.accommodation_economy_eur,
                        accommodation_standard_eur = excluded.accommodation_standard_eur,
                        accommodation_premium_eur = excluded.accommodation_premium_eur,
                        daily_food_eur = excluded.daily_food_eur,
                        daily_local_transport_eur = excluded.daily_local_transport_eur,
                        affordability_indicators = excluded.affordability_indicators,
                        crowding_index = excluded.crowding_index
                    """
                ),
                {
                    "destination_id": destination_id,
                    "culture_score": feat.interest_scores["culture"],
                    "nature_score": feat.interest_scores["nature"],
                    "adventure_score": feat.interest_scores["adventure"],
                    "relaxation_score": feat.interest_scores["relaxation"],
                    "gastronomy_score": feat.interest_scores["gastronomy"],
                    "nightlife_score": feat.interest_scores["nightlife"],
                    "beach_score": feat.interest_scores["beach"],
                    "winter_sports_score": feat.interest_scores["winter_sports"],
                    "interest_category_scores": json.dumps(feat.interest_scores),
                    "indicative_daily_cost_eur": feat.indicative_daily_cost_eur,
                    "accommodation_economy_eur": feat.accommodation_economy_eur,
                    "accommodation_standard_eur": feat.accommodation_standard_eur,
                    "accommodation_premium_eur": feat.accommodation_premium_eur,
                    "daily_food_eur": feat.daily_food_eur,
                    "daily_local_transport_eur": feat.daily_local_transport_eur,
                    "affordability_indicators": json.dumps(_affordability_payload(feat)),
                    "crowding_index": feat.crowding_index,
                },
            )

            climate_params: list[dict[str, Any]] = [
                {
                    "destination_id": destination_id,
                    "month": row.month,
                    "avg_temp_c": row.avg_temp_c,
                    "avg_precipitation_mm": row.avg_precipitation_mm,
                    "rainy_days": row.rainy_days,
                    "precipitation_indicators": json.dumps(_precipitation_payload(row)),
                }
                for row in dest.monthly_climate
            ]
            session.execute(
                text(
                    f"""
                    insert into destination_monthly_climate (
                        destination_id, month, avg_temp_c, avg_precipitation_mm,
                        rainy_days, precipitation_indicators
                    ) values (
                        :destination_id, :month, :avg_temp_c, :avg_precipitation_mm,
                        :rainy_days, {jsonb_expr("precipitation_indicators")}
                    )
                    on conflict (destination_id, month) do update set
                        avg_temp_c = excluded.avg_temp_c,
                        avg_precipitation_mm = excluded.avg_precipitation_mm,
                        rainy_days = excluded.rainy_days,
                        precipitation_indicators = excluded.precipitation_indicators
                    """
                ),
                climate_params,
            )

        session.commit()
    except Exception:
        session.rollback()
        raise

    return len(records)


def latest_seed_migration_path(migrations_dir: Path = MIGRATIONS_DIR) -> Path:
    """Return the latest timestamped destination catalog seed migration file."""
    candidates = sorted(migrations_dir.glob("*_seed_destination_catalog.sql"))
    if candidates:
        return candidates[-1]
    return SEED_MIGRATION_SQL_PATH


def write_seed_sql_files(
    records: list[DestinationSeed],
    *,
    timestamp: str | None = None,
    seed_sql_path: Path = SUPABASE_SEED_SQL_PATH,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> tuple[Path, Path]:
    """Write idempotent SQL to supabase/seed.sql and a new timestamped migration file."""
    sql = render_seed_sql(records)
    seed_sql_path.write_text(sql, encoding="utf-8")

    ts = timestamp or datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    migration_path = migrations_dir / f"{ts}_seed_destination_catalog.sql"
    if migration_path == SEED_MIGRATION_SQL_PATH:
        raise ValueError(
            "Refusing to overwrite the already-applied 20261201230500 seed migration."
        )
    migration_path.write_text(sql, encoding="utf-8")
    return seed_sql_path, migration_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate and seed the 35 Voyage destinations.")
    parser.add_argument(
        "--seed-file",
        type=Path,
        default=DEFAULT_SEED_PATH,
        help="Path to the canonical destinations JSON seed file.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the JSON seed file without writing SQL or touching a database.",
    )
    parser.add_argument(
        "--write-sql",
        action="store_true",
        help="Generate supabase/seed.sql and the idempotent seed migration SQL.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply the idempotent seed directly to PostgreSQL via DATABASE_URL.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional SQLAlchemy database URL overriding DATABASE_URL.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    records = load_catalog_seed(args.seed_file)
    validate_catalog_seed(records)

    if args.write_sql:
        seed_path, migration_path = write_seed_sql_files(records)
        print(f"Wrote {seed_path} and {migration_path} for {len(records)} destinations.")

    if args.apply:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        raw_url = args.database_url or os.environ.get("DATABASE_URL")
        if not raw_url:
            raise RuntimeError("DATABASE_URL is not set. Pass --database-url or set DATABASE_URL.")
        if raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql+psycopg://", 1)
        elif raw_url.startswith("postgresql://"):
            raw_url = raw_url.replace("postgresql://", "postgresql+psycopg://", 1)

        engine = create_engine(raw_url)
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with session_factory() as session:
            count = seed_destinations_to_session(session, records)
        engine.dispose()
        print(f"Seeded {count} destinations into database.")

    if args.validate_only or (not args.write_sql and not args.apply):
        print(f"Validated {len(records)} destinations in {args.seed_file}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
