"""Destination compatibility scoring service using the versioned ML pipeline (VOY-98).

Loads the versioned scikit-learn ``RidgeCV`` artifact, scores all active eligible destinations
for a traveler profile and trip dates with consistent deterministic tie-breaking, computes
separate indicative trip affordability, and falls back with a logged warning to a deterministic
weighted baseline when the model artifact is unavailable.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from threading import Lock
from typing import Any, Literal

import joblib
import numpy as np
import pandas as pd

from app.core.config import BACKEND_DIR, settings
from app.ml.destination_features import (
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    DestinationFeatureInput,
    TravelerFeatureInput,
    TripClimateSummary,
    build_feature_frame_for_inference,
    build_recommendation_reasons,
    compute_trip_climate,
)
from app.schemas.destination import DestinationDetail, DestinationPrimaryCategory
from app.schemas.profile import (
    ClimatePreference,
    ComfortPreference,
    CrowdTolerance,
    TravelPace,
    UserProfileResponse,
)

logger = logging.getLogger(__name__)

FALLBACK_MODEL_VERSION = "weighted_baseline_fallback_v1"
SEASONAL_SOURCE_MONTHLY = "historical_monthly_climate"
SEASONAL_SOURCE_ANNUAL = "annual_climate_average"
DEFAULT_VERSIONED_ARTIFACT_REL = Path("../ml/artifacts/destination_ranker_v1.joblib")
_LEGACY_PLACEHOLDER_NAME = "destination_ranker.joblib"

BudgetFit = Literal["within", "above"]
SeasonalSource = Literal["historical_monthly_climate", "annual_climate_average"]


class RecommenderProfileIncompleteError(RuntimeError):
    """Raised when destination ranking is requested before onboarding is complete."""


@dataclass(frozen=True)
class LoadedDestinationModel:
    """Validated versioned model artifact loaded from disk."""

    model_version: str
    dataset_version: str
    feature_schema_version: int
    feature_columns: tuple[str, ...]
    pipeline: Any
    artifact_path: Path


@dataclass(frozen=True)
class ScoredDestination:
    """One ranked eligible destination with ML score, reasons, climate, and separate budget fit."""

    destination_id: str
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    compatibility_score: float
    estimated_cost_eur: Decimal
    indicative_daily_cost_eur: Decimal
    budget_fit: BudgetFit
    climate: TripClimateSummary | None
    recommendation_reasons: tuple[str, ...]


@dataclass(frozen=True)
class DestinationRankingResult:
    """Complete destination ranking output produced by the ML model or logged fallback."""

    model_version: str
    is_fallback: bool
    ranked_at: datetime
    seasonal_source: SeasonalSource
    items: tuple[ScoredDestination, ...]


_MODEL_CACHE_LOCK = Lock()
_MODEL_CACHE: dict[tuple[Path, int], LoadedDestinationModel] = {}


def clear_model_cache() -> None:
    """Clear the in-process loaded model cache (primarily for tests)."""
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def resolve_model_artifact_path(configured_path: str | Path | None = None) -> Path:
    """Resolve the model artifact path; relative paths are anchored to ``backend/``.

    If ``configured_path`` is omitted and ``settings.model_artifact_path`` still carries the
    legacy unversioned placeholder ``destination_ranker.joblib`` from an earlier ``.env`` copy,
    automatically point to the versioned ``destination_ranker_v1.joblib`` when present.
    """
    raw = settings.model_artifact_path if configured_path is None else configured_path
    path = Path(raw)
    if not path.is_absolute():
        path = (BACKEND_DIR / path).resolve()

    if configured_path is None and not path.exists() and path.name == _LEGACY_PLACEHOLDER_NAME:
        versioned = (BACKEND_DIR / DEFAULT_VERSIONED_ARTIFACT_REL).resolve()
        if versioned.is_file():
            return versioned
    return path


def load_destination_model(
    artifact_path: str | Path | None = None,
) -> LoadedDestinationModel | None:
    """Load and validate the versioned joblib artifact, or return ``None`` after logging."""
    resolved = resolve_model_artifact_path(artifact_path)
    try:
        stat = resolved.stat()
    except OSError as exc:
        logger.warning(
            "Destination ranking model artifact not found at '%s' (%s); "
            "falling back to '%s'.",
            resolved,
            exc,
            FALLBACK_MODEL_VERSION,
        )
        return None

    cache_key = (resolved, stat.st_mtime_ns)
    with _MODEL_CACHE_LOCK:
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached

    try:
        payload = joblib.load(resolved)
        if not isinstance(payload, dict):
            raise ValueError("Model artifact payload must be a dict.")

        model_version = str(payload["model_version"])
        dataset_version = str(payload.get("dataset_version", "unknown"))
        schema_version = int(payload["feature_schema_version"])
        feature_columns = tuple(str(col) for col in payload["feature_columns"])
        pipeline = payload["pipeline"]

        if schema_version != FEATURE_SCHEMA_VERSION:
            raise ValueError(
                f"Incompatible feature_schema_version {schema_version} "
                f"(expected {FEATURE_SCHEMA_VERSION})."
            )
        if feature_columns != FEATURE_COLUMNS:
            raise ValueError(
                f"Artifact feature columns {feature_columns} do not match expected "
                f"{FEATURE_COLUMNS}."
            )
        if not hasattr(pipeline, "predict"):
            raise ValueError("Artifact pipeline does not expose a predict() method.")

        loaded = LoadedDestinationModel(
            model_version=model_version,
            dataset_version=dataset_version,
            feature_schema_version=schema_version,
            feature_columns=feature_columns,
            pipeline=pipeline,
            artifact_path=resolved,
        )
    except Exception as exc:  # noqa: BLE001 - any load/unpickle issue must degrade cleanly
        logger.warning(
            "Failed to load destination ranking model artifact '%s' (%s); "
            "falling back to '%s'.",
            resolved,
            exc,
            FALLBACK_MODEL_VERSION,
        )
        return None

    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE[cache_key] = loaded
    return loaded


def score_weighted_baseline(feature_frame: pd.DataFrame) -> np.ndarray:
    """Deterministic 0-100 weighted baseline used when the ML artifact is unavailable.

    Combines interest cosine alignment (65%), seasonal climate fit (20%), and crowd/comfort
    alignment (15%) using the exact same shared ``FEATURE_COLUMNS`` matrix.
    """
    if feature_frame.empty:
        return np.array([], dtype=float)

    interest_term = np.clip(feature_frame["interest_cosine"].to_numpy(dtype=float), 0.0, 1.0)
    climate_term = np.clip(
        1.0 - feature_frame["climate_mismatch"].to_numpy(dtype=float), 0.0, 1.0
    )
    crowd_term = np.clip(1.0 - feature_frame["crowd_abs_diff"].to_numpy(dtype=float), 0.0, 1.0)
    comfort_term = np.clip(
        1.0 - feature_frame["cost_over_comfort"].to_numpy(dtype=float), 0.0, 1.0
    )

    scores = 100.0 * (
        0.65 * interest_term + 0.20 * climate_term + 0.075 * crowd_term + 0.075 * comfort_term
    )
    return np.clip(scores, 0.0, 100.0)


def _round_eur(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def estimate_destination_trip_cost_eur(
    destination: DestinationDetail,
    *,
    trip_days: int,
    traveler_count: int,
    comfort_preference: ComfortPreference,
) -> Decimal:
    """Estimate indicative EUR trip cost matching ``trip_schedule.compute_default_cost_estimate``.

    Uses ``nights = max(trip_days - 1, 0)`` for comfort-tier accommodation plus daily food and
    local transport allowances across all travelers. Flights and paid attractions are excluded.
    """
    nights = max(trip_days - 1, 0)
    aff = destination.affordability
    if comfort_preference == "economy":
        nightly_rate = Decimal(str(aff.accommodation_economy_eur))
    elif comfort_preference == "premium":
        nightly_rate = Decimal(str(aff.accommodation_premium_eur))
    else:
        nightly_rate = Decimal(str(aff.accommodation_standard_eur))

    daily_food = Decimal(str(aff.daily_food_eur))
    daily_transport = Decimal(str(aff.daily_local_transport_eur))
    travelers = Decimal(traveler_count)
    days = Decimal(trip_days)

    total = (
        nightly_rate * Decimal(nights) * travelers
        + daily_food * days * travelers
        + daily_transport * days * travelers
    )
    return _round_eur(total)


def traveler_input_from_profile(
    profile: UserProfileResponse,
    *,
    climate_preference_override: ClimatePreference | None = None,
    comfort_preference_override: ComfortPreference | None = None,
    crowd_tolerance_override: CrowdTolerance | None = None,
    travel_pace_override: TravelPace | None = None,
) -> TravelerFeatureInput:
    """Build a ``TravelerFeatureInput`` from a completed profile plus optional trip overrides."""
    if (
        not profile.onboarding_completed
        or profile.interest_scores is None
        or profile.travel_preferences is None
    ):
        raise RecommenderProfileIncompleteError(
            "Complete the travel preference questionnaire before requesting destination rankings."
        )

    scores = profile.interest_scores
    prefs = profile.travel_preferences
    return TravelerFeatureInput(
        culture=scores.culture,
        nature=scores.nature,
        adventure=scores.adventure,
        relaxation=scores.relaxation,
        gastronomy=scores.gastronomy,
        nightlife=scores.nightlife,
        beach=scores.beach,
        winter_sports=scores.winter_sports,
        climate_preference=climate_preference_override or prefs.climate_preference,
        comfort_preference=comfort_preference_override or prefs.comfort_preference,
        crowd_tolerance=crowd_tolerance_override or prefs.crowd_tolerance,
        travel_pace=travel_pace_override or prefs.travel_pace,
    )


def _destination_feature_input(
    destination: DestinationDetail,
    start_date: date,
    end_date: date,
) -> tuple[DestinationFeatureInput, TripClimateSummary | None]:
    climate_map = {
        record.month: (record.avg_temp_c, record.rainy_days)
        for record in destination.monthly_climate
    }
    if climate_map:
        year_avg_temp = float(np.mean([vals[0] for vals in climate_map.values()]))
        trip_climate = compute_trip_climate(climate_map, start_date, end_date)
    else:
        # Defensive fallback when climate rows are missing in minimal test fixtures.
        year_avg_temp = 15.0
        trip_climate = None

    scores = destination.interest_scores
    aff = destination.affordability
    feature_input = DestinationFeatureInput(
        destination_id=str(destination.id),
        slug=destination.slug,
        culture=scores.culture,
        nature=scores.nature,
        adventure=scores.adventure,
        relaxation=scores.relaxation,
        gastronomy=scores.gastronomy,
        nightlife=scores.nightlife,
        beach=scores.beach,
        winter_sports=scores.winter_sports,
        crowding_index=aff.crowding_index,
        indicative_daily_cost_eur=aff.indicative_daily_cost_eur,
        year_avg_temp_c=year_avg_temp,
        trip_avg_temp_c=trip_climate.avg_temp_c if trip_climate is not None else None,
        trip_avg_rainy_days=trip_climate.rainy_days if trip_climate is not None else None,
    )
    return feature_input, trip_climate


def _score_feature_frame(
    feature_frame: pd.DataFrame,
    loaded_model: LoadedDestinationModel | None,
) -> tuple[np.ndarray, str, bool]:
    if loaded_model is None:
        return score_weighted_baseline(feature_frame), FALLBACK_MODEL_VERSION, True

    try:
        raw_preds = np.asarray(loaded_model.pipeline.predict(feature_frame), dtype=float)
        if raw_preds.shape != (len(feature_frame),) or not np.isfinite(raw_preds).all():
            raise ValueError("Model returned non-finite or mismatched prediction shape.")
        return np.clip(raw_preds, 0.0, 100.0), loaded_model.model_version, False
    except Exception as exc:  # noqa: BLE001 - degrade safely to logged baseline
        logger.warning(
            "Destination ranking model '%s' failed during predict() (%s); "
            "falling back to '%s'.",
            loaded_model.model_version,
            exc,
            FALLBACK_MODEL_VERSION,
        )
        return score_weighted_baseline(feature_frame), FALLBACK_MODEL_VERSION, True


def rank_destinations(
    *,
    traveler: TravelerFeatureInput,
    destinations: Sequence[DestinationDetail],
    start_date: date,
    end_date: date,
    budget_eur: Decimal,
    traveler_count: int,
    artifact_path: str | Path | None = None,
    require_eligible: bool = True,
) -> DestinationRankingResult:
    """Score eligible destinations with the fitted ML pipeline and deterministic tie-breaking.

    Ties on rounded ``compatibility_score`` are always broken by ``(city.casefold(), slug)``.
    Affordability (``estimated_cost_eur``, ``budget_fit``) is computed separately and never
    modifies the ML compatibility score (Spec §5.6).
    """
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")
    if traveler_count < 1:
        raise ValueError("traveler_count must be at least 1.")
    if budget_eur <= 0:
        raise ValueError("budget_eur must be positive.")

    ranked_at = datetime.now(UTC)
    loaded_model = load_destination_model(artifact_path)

    eligible_destinations = [
        dest
        for dest in destinations
        if dest.active
        and (not require_eligible or dest.planning_eligibility.eligible_for_full_planning)
    ]
    if not eligible_destinations:
        model_version = loaded_model.model_version if loaded_model else FALLBACK_MODEL_VERSION
        return DestinationRankingResult(
            model_version=model_version,
            is_fallback=loaded_model is None,
            ranked_at=ranked_at,
            seasonal_source=SEASONAL_SOURCE_MONTHLY,
            items=(),
        )

    pairs = [
        _destination_feature_input(dest, start_date, end_date) for dest in eligible_destinations
    ]
    dest_inputs = [pair[0] for pair in pairs]
    trip_climates = [pair[1] for pair in pairs]

    feature_frame = build_feature_frame_for_inference(traveler, dest_inputs)
    raw_scores, model_version, is_fallback = _score_feature_frame(feature_frame, loaded_model)

    trip_days = (end_date - start_date).days + 1
    comfort_pref: ComfortPreference = (
        traveler.comfort_preference
        if traveler.comfort_preference in ("economy", "standard", "premium")
        else "standard"
    )

    scored: list[ScoredDestination] = []
    for dest, dest_input, trip_climate, raw_score in zip(
        eligible_destinations, dest_inputs, trip_climates, raw_scores, strict=True
    ):
        compatibility_score = round(float(np.clip(raw_score, 0.0, 100.0)), 1)
        estimated_cost = estimate_destination_trip_cost_eur(
            dest,
            trip_days=trip_days,
            traveler_count=traveler_count,
            comfort_preference=comfort_pref,
        )
        budget_fit: BudgetFit = "within" if estimated_cost <= budget_eur else "above"
        reasons = tuple(
            build_recommendation_reasons(traveler, dest_input, budget_fit=budget_fit)
        )
        scored.append(
            ScoredDestination(
                destination_id=str(dest.id),
                slug=dest.slug,
                city=dest.city,
                country=dest.country,
                primary_category=dest.primary_category,
                compatibility_score=compatibility_score,
                estimated_cost_eur=estimated_cost,
                indicative_daily_cost_eur=_round_eur(
                    Decimal(str(dest.affordability.indicative_daily_cost_eur))
                ),
                budget_fit=budget_fit,
                climate=trip_climate,
                recommendation_reasons=reasons,
            )
        )

    # Consistent deterministic tie-breaking (VOY-98): higher score first, then city, then slug.
    scored.sort(key=lambda item: (-item.compatibility_score, item.city.casefold(), item.slug))

    seasonal_source: SeasonalSource = (
        SEASONAL_SOURCE_MONTHLY
        if any(climate is not None for climate in trip_climates)
        else SEASONAL_SOURCE_ANNUAL
    )
    return DestinationRankingResult(
        model_version=model_version,
        is_fallback=is_fallback,
        ranked_at=ranked_at,
        seasonal_source=seasonal_source,
        items=tuple(scored),
    )
