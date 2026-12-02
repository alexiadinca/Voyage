"""Append-only snapshots of destination ratings for ranking model training (VOY-135)."""

from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.services.destination_labels import SEASON_MONTHS, compute_destination_label

_SCORE_COLUMNS: tuple[str, ...] = (
    "culture_score",
    "nature_score",
    "adventure_score",
    "relaxation_score",
    "gastronomy_score",
    "nightlife_score",
    "beach_score",
    "winter_sports_score",
)

# Copied from user_profiles into user_<column>.
_PROFILE_COLUMNS: tuple[str, ...] = (
    *_SCORE_COLUMNS,
    "travel_pace",
    "climate_preference",
    "comfort_preference",
    "preferred_environment",
    "crowd_tolerance",
    "planning_style",
)

# Copied from destination_features into dest_<column>.
_FEATURE_COLUMNS: tuple[str, ...] = (
    *_SCORE_COLUMNS,
    "crowding_index",
    "indicative_daily_cost_eur",
    "accommodation_economy_eur",
    "accommodation_standard_eur",
    "accommodation_premium_eur",
    "daily_food_eur",
    "daily_local_transport_eur",
)

# Values derived from the catalog and the stored season.
CATALOG_COLUMNS: tuple[str, ...] = (
    "destination_slug",
    "dest_primary_category",
    *(f"dest_{column}" for column in _FEATURE_COLUMNS),
    "dest_year_avg_temp_c",
    "dest_year_avg_rainy_days",
    "season_avg_temp_c",
    "season_avg_rainy_days",
)

# Values derived from the raw response.
LABEL_COLUMNS: tuple[str, ...] = ("label", "sample_weight", "label_source", "label_version")

# id and created_at are assigned by the database.
EXAMPLE_COLUMNS: tuple[str, ...] = (
    "user_id",
    "profile_revision",
    "questionnaire_version",
    *(f"user_{column}" for column in _PROFILE_COLUMNS),
    "destination_id",
    *CATALOG_COLUMNS,
    "answer",
    "stars",
    "season",
    "top_rank",
    *LABEL_COLUMNS,
)

_PROFILE_SQL = text(
    f"select onboarding_completed, profile_revision, questionnaire_version, "
    f"{', '.join(_PROFILE_COLUMNS)} from user_profiles where user_id = :user_id"
)

_RATINGS_SQL = text(
    "select destination_id, answer, stars, season, top_rank from destination_ratings "
    "where user_id = :user_id and destination_id in :destination_ids"
).bindparams(bindparam("destination_ids", expanding=True))

_CATALOG_SQL = text(
    f"select d.id as destination_id, d.slug, d.primary_category, "
    f"{', '.join(f'f.{column}' for column in _FEATURE_COLUMNS)} "
    "from destinations d inner join destination_features f on f.destination_id = d.id "
    "where d.id in :destination_ids"
).bindparams(bindparam("destination_ids", expanding=True))

_CLIMATE_SQL = text(
    "select destination_id, month, avg_temp_c, rainy_days from destination_monthly_climate "
    "where destination_id in :destination_ids"
).bindparams(bindparam("destination_ids", expanding=True))

_INSERT_SQL = text(
    f"insert into ml_destination_examples ({', '.join(EXAMPLE_COLUMNS)}) "
    f"values ({', '.join(f':{column}' for column in EXAMPLE_COLUMNS)})"
)


class MlExampleWriteError(RuntimeError):
    """Raised when the persisted data needed for a training example is missing."""


def _average(values: Iterable[Any]) -> float:
    numbers = [float(value) for value in values]
    return round(sum(numbers) / len(numbers), 4)


def catalog_values(
    catalog: Mapping[str, Any],
    climate_by_month: Mapping[int, Mapping[str, Any]],
    season: str | None,
) -> dict[str, Any]:
    """Build every catalog-derived example column for one destination and optional season."""
    if set(climate_by_month) != set(range(1, 13)):
        raise MlExampleWriteError(
            f"Destination {catalog['slug']} needs climate values for all 12 months."
        )

    values: dict[str, Any] = {
        "destination_slug": catalog["slug"],
        "dest_primary_category": catalog["primary_category"],
        "dest_year_avg_temp_c": _average(m["avg_temp_c"] for m in climate_by_month.values()),
        "dest_year_avg_rainy_days": _average(m["rainy_days"] for m in climate_by_month.values()),
        "season_avg_temp_c": None,
        "season_avg_rainy_days": None,
    }
    for column in _FEATURE_COLUMNS:
        values[f"dest_{column}"] = catalog[column]

    if season is not None:
        months = [climate_by_month[month] for month in SEASON_MONTHS[season]]
        values["season_avg_temp_c"] = _average(m["avg_temp_c"] for m in months)
        values["season_avg_rainy_days"] = _average(m["rainy_days"] for m in months)
    return values


def label_values(answer: str, stars: int | None, top_rank: int | None) -> dict[str, Any]:
    """Build the derived target columns from a raw response."""
    target = compute_destination_label(answer, stars, top_rank)
    return {column: getattr(target, column) for column in LABEL_COLUMNS}


def load_catalog(
    session: Session,
    destination_ids: Iterable[str],
) -> dict[str, tuple[Mapping[str, Any], dict[int, Mapping[str, Any]]]]:
    """Read catalog features and monthly climate, keyed by destination id."""
    params = {"destination_ids": list(destination_ids)}
    climate: dict[str, dict[int, Mapping[str, Any]]] = {}
    for row in session.execute(_CLIMATE_SQL, params).mappings():
        climate.setdefault(str(row["destination_id"]), {})[int(row["month"])] = row
    return {
        str(row["destination_id"]): (row, climate.get(str(row["destination_id"]), {}))
        for row in session.execute(_CATALOG_SQL, params).mappings()
    }


def append_training_examples(
    session: Session,
    user_id: UUID,
    destination_ids: Iterable[UUID],
) -> int:
    """Append one example per destination from persisted state and return the number added.

    Runs inside the caller's transaction and never commits. The caller must hold a lock on the
    user's profile row, so that the snapshot and the order of examples stay consistent.
    """
    ids = list(dict.fromkeys(str(destination_id) for destination_id in destination_ids))
    if not ids:
        return 0

    profile = session.execute(_PROFILE_SQL, {"user_id": str(user_id)}).mappings().first()
    if profile is None or not profile["onboarding_completed"]:
        raise MlExampleWriteError("A completed travel profile is required.")

    ratings = {
        str(row["destination_id"]): row
        for row in session.execute(
            _RATINGS_SQL, {"user_id": str(user_id), "destination_ids": ids}
        ).mappings()
    }
    catalog = load_catalog(session, ids)

    profile_values = {f"user_{column}": profile[column] for column in _PROFILE_COLUMNS}
    rows: list[dict[str, Any]] = []
    for destination_id in ids:
        if destination_id not in ratings:
            raise MlExampleWriteError(f"Destination {destination_id} has no current rating.")
        if destination_id not in catalog:
            raise MlExampleWriteError(f"Destination {destination_id} has no catalog values.")

        rating = ratings[destination_id]
        features, climate_by_month = catalog[destination_id]
        rows.append(
            {
                "user_id": str(user_id),
                "profile_revision": profile["profile_revision"],
                "questionnaire_version": profile["questionnaire_version"],
                **profile_values,
                "destination_id": destination_id,
                **catalog_values(features, climate_by_month, rating["season"]),
                "answer": rating["answer"],
                "stars": rating["stars"],
                "season": rating["season"],
                "top_rank": rating["top_rank"],
                **label_values(rating["answer"], rating["stars"], rating["top_rank"]),
            }
        )

    session.execute(_INSERT_SQL, rows)
    return len(rows)
