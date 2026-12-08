"""Personalized POI compatibility scoring service using Model 2 (VOY-21, D-06).

Loads and caches the versioned scikit-learn ``HistGradientBoostingRegressor`` artifact
(``ml/artifacts/poi_ranker_v1.joblib``), scores all destination curated POIs in batch using the
shared ``app.ml.poi_features`` pipeline, applies diversity-aware Top-K selection with deterministic
tie-breaking, and falls back with a logged warning to ``curated_heuristic_v1`` when the model
artifact is unavailable or incompatible.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

import joblib
import numpy as np

from app.core.config import BACKEND_DIR, settings
from app.ml.poi_features import (
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    POIFeatureInput,
    POITravelerFeatureInput,
    build_poi_feature_frame_for_inference,
    build_poi_recommendation_reasons,
    poi_feature_input_from_item,
)
from app.schemas.poi import POIItem
from app.schemas.profile import (
    ComfortPreference,
    CrowdTolerance,
    InterestScores,
    TravelPace,
    UserProfileResponse,
)
from app.schemas.trip import EffectiveTripPreferences
from app.services.destination_recommender import RecommenderProfileIncompleteError

logger = logging.getLogger(__name__)

FALLBACK_MODEL_VERSION = "curated_heuristic_v1"
DEFAULT_POI_ARTIFACT_REL = Path("../ml/artifacts/poi_ranker_v1.joblib")
_FOOD_CATEGORIES: frozenset[str] = frozenset({"restaurant", "cafe"})


@dataclass(frozen=True)
class LoadedPOIModel:
    """Validated versioned Model 2 artifact loaded from disk."""

    model_version: str
    selected_algorithm: str
    dataset_version: str
    feature_schema_version: int
    feature_columns: tuple[str, ...]
    pipeline: Any
    artifact_path: Path


@dataclass(frozen=True)
class ScoredPOI:
    """One ranked curated POI with compatibility score, Top-K metadata, and grounded reasons."""

    poi: POIItem
    compatibility_score: float
    is_top_pick: bool
    top_pick_rank: int | None
    recommendation_reasons: tuple[str, ...]


@dataclass(frozen=True)
class POIRankingResult:
    """Complete POI ranking output produced by Model 2 or the logged heuristic fallback."""

    destination_slug: str
    model_version: str
    is_fallback: bool
    ranked_at: datetime
    top_k: int
    total_candidates: int
    has_place_tags: bool
    items: tuple[ScoredPOI, ...]


_POI_MODEL_CACHE_LOCK = Lock()
_POI_MODEL_CACHE: dict[tuple[Path, int], LoadedPOIModel] = {}


def clear_poi_model_cache() -> None:
    """Clear the in-process loaded Model 2 cache (primarily for tests)."""
    with _POI_MODEL_CACHE_LOCK:
        _POI_MODEL_CACHE.clear()


def resolve_poi_model_artifact_path(configured_path: str | Path | None = None) -> Path:
    """Resolve the Model 2 artifact path; relative paths are anchored to ``backend/``."""
    raw = settings.poi_model_artifact_path if configured_path is None else configured_path
    path = Path(raw)
    if not path.is_absolute():
        path = (BACKEND_DIR / path).resolve()
    return path


def load_poi_model(artifact_path: str | Path | None = None) -> LoadedPOIModel | None:
    """Load and validate the versioned Model 2 joblib artifact, or return ``None`` after logging."""
    resolved = resolve_poi_model_artifact_path(artifact_path)
    try:
        stat = resolved.stat()
    except OSError as exc:
        logger.warning(
            "POI ranking model artifact not found at '%s' (%s); falling back to '%s'.",
            resolved,
            exc,
            FALLBACK_MODEL_VERSION,
        )
        return None

    cache_key = (resolved, stat.st_mtime_ns)
    with _POI_MODEL_CACHE_LOCK:
        cached = _POI_MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached

    try:
        payload = joblib.load(resolved)
        if not isinstance(payload, dict):
            raise ValueError("Model 2 artifact payload must be a dict.")

        model_version = str(payload["model_version"])
        selected_algorithm = str(payload.get("selected_algorithm", "unknown"))
        dataset_version = str(payload.get("dataset_version", "unknown"))
        schema_version = int(payload["feature_schema_version"])
        feature_columns = tuple(str(col) for col in payload["feature_columns"])
        pipeline = payload["pipeline"]

        if schema_version != FEATURE_SCHEMA_VERSION:
            raise ValueError(
                f"Incompatible POI feature_schema_version {schema_version} "
                f"(expected {FEATURE_SCHEMA_VERSION})."
            )
        if feature_columns != FEATURE_COLUMNS:
            raise ValueError(
                f"Artifact feature columns {feature_columns} do not match expected "
                f"{FEATURE_COLUMNS}."
            )
        if not hasattr(pipeline, "predict"):
            raise ValueError("Model 2 artifact pipeline does not expose a predict() method.")

        loaded = LoadedPOIModel(
            model_version=model_version,
            selected_algorithm=selected_algorithm,
            dataset_version=dataset_version,
            feature_schema_version=schema_version,
            feature_columns=feature_columns,
            pipeline=pipeline,
            artifact_path=resolved,
        )
    except Exception as exc:  # noqa: BLE001 - any load/unpickle issue must degrade cleanly
        logger.warning(
            "Failed to load POI ranking model artifact '%s' (%s); falling back to '%s'.",
            resolved,
            exc,
            FALLBACK_MODEL_VERSION,
        )
        return None

    with _POI_MODEL_CACHE_LOCK:
        _POI_MODEL_CACHE[cache_key] = loaded
    return loaded


def _category_interest_alignment(category: str, traveler: POITravelerFeatureInput) -> float:
    if category in {"museum", "landmark"}:
        return traveler.culture
    if category in {"park", "nature"}:
        return traveler.nature
    if category in {"restaurant", "cafe"}:
        return traveler.gastronomy
    if category == "nightlife":
        return traveler.nightlife
    if category == "adventure":
        return traveler.adventure
    if category == "entertainment":
        return 0.5 * traveler.culture + 0.5 * traveler.relaxation
    return 0.5


def score_pois_heuristic_baseline(
    traveler: POITravelerFeatureInput,
    pois: Sequence[POIItem],
) -> dict[str, float]:
    """Deterministic ``curated_heuristic_v1`` fallback scorer (0–100)."""
    user_tag_set = {tag for tag in traveler.place_tags if tag}
    tag_denom = min(len(user_tag_set), 3) if user_tag_set else 1
    crowd_tolerance = traveler.crowd_tolerance

    scores: dict[str, float] = {}
    for poi in pois:
        interest_component = _category_interest_alignment(poi.category, traveler) * 45.0

        if user_tag_set:
            matches = len(user_tag_set.intersection(poi.interest_tags))
            tag_component = min(matches / tag_denom, 1.0) * 30.0
        else:
            tag_component = 15.0 if poi.interest_tags else 10.0

        popularity = (
            poi.popularity_score
            if poi.popularity_score is not None
            else (poi.rating / 5.0 if poi.rating is not None else 0.5)
        )
        rating_bonus = ((poi.rating - 3.0) / 2.0 * 3.0) if poi.rating is not None else 0.0
        rating_bonus = max(0.0, min(3.0, rating_bonus))

        if crowd_tolerance == "low":
            gem_bonus = 10.0 if poi.is_hidden_gem else 0.0
            quality_component = gem_bonus + (1.0 - 0.4 * popularity) * 15.0
        elif crowd_tolerance == "high":
            quality_component = popularity * 22.0 + rating_bonus
        else:
            gem_bonus = 5.0 if poi.is_hidden_gem else 0.0
            quality_component = popularity * 16.0 + gem_bonus + rating_bonus

        total = interest_component + tag_component + quality_component
        scores[poi.id] = round(max(0.0, min(100.0, total)), 2)

    return scores


def traveler_input_from_profile(
    profile: UserProfileResponse,
    *,
    effective_preferences: EffectiveTripPreferences | None = None,
    crowd_tolerance_override: CrowdTolerance | None = None,
    comfort_preference_override: ComfortPreference | None = None,
    travel_pace_override: TravelPace | None = None,
) -> POITravelerFeatureInput:
    """Convert an onboarded profile (and optional trip preferences) into Model 2 inputs."""
    if effective_preferences is not None:
        scores: InterestScores = effective_preferences.interest_scores
        crowd = crowd_tolerance_override or effective_preferences.crowd_tolerance
        comfort = comfort_preference_override or effective_preferences.comfort_preference
        pace = travel_pace_override or effective_preferences.travel_pace
    else:
        if (
            not profile.onboarding_completed
            or profile.interest_scores is None
            or profile.travel_preferences is None
        ):
            raise RecommenderProfileIncompleteError(
                "Complete your travel onboarding questionnaire before requesting "
                "personalized place recommendations."
            )
        scores = profile.interest_scores
        crowd = crowd_tolerance_override or profile.travel_preferences.crowd_tolerance
        comfort = comfort_preference_override or profile.travel_preferences.comfort_preference
        pace = travel_pace_override or profile.travel_preferences.travel_pace

    return POITravelerFeatureInput(
        culture=float(scores.culture),
        nature=float(scores.nature),
        adventure=float(scores.adventure),
        relaxation=float(scores.relaxation),
        gastronomy=float(scores.gastronomy),
        nightlife=float(scores.nightlife),
        beach=float(scores.beach),
        winter_sports=float(scores.winter_sports),
        crowd_tolerance=crowd,
        comfort_preference=comfort,
        travel_pace=pace,
        place_tags=tuple(profile.place_tags),
    )


def traveler_input_from_effective_preferences(
    effective_preferences: EffectiveTripPreferences,
    user_place_tags: Sequence[str] = (),
) -> POITravelerFeatureInput:
    """Convert trip ``EffectiveTripPreferences`` + ``place_tags`` into Model 2 inputs."""
    scores = effective_preferences.interest_scores
    return POITravelerFeatureInput(
        culture=float(scores.culture),
        nature=float(scores.nature),
        adventure=float(scores.adventure),
        relaxation=float(scores.relaxation),
        gastronomy=float(scores.gastronomy),
        nightlife=float(scores.nightlife),
        beach=float(scores.beach),
        winter_sports=float(scores.winter_sports),
        crowd_tolerance=effective_preferences.crowd_tolerance,
        comfort_preference=effective_preferences.comfort_preference,
        travel_pace=effective_preferences.travel_pace,
        place_tags=tuple(user_place_tags),
    )


def score_pois_batch(
    traveler: POITravelerFeatureInput,
    pois: Sequence[POIItem],
    *,
    artifact_path: str | Path | None = None,
) -> tuple[dict[str, float], str, bool]:
    """Score a batch of curated POIs with Model 2, falling back to ``curated_heuristic_v1``.

    Returns ``(scores_by_poi_id, model_version, is_fallback)``.
    """
    if not pois:
        loaded = load_poi_model(artifact_path)
        if loaded is not None:
            return {}, loaded.model_version, False
        return {}, FALLBACK_MODEL_VERSION, True

    poi_inputs: list[POIFeatureInput] = [poi_feature_input_from_item(poi) for poi in pois]
    loaded = load_poi_model(artifact_path)
    if loaded is not None:
        try:
            feature_frame = build_poi_feature_frame_for_inference(traveler, poi_inputs)
            raw_preds = np.asarray(loaded.pipeline.predict(feature_frame), dtype=float)
            if raw_preds.shape != (len(pois),) or not np.isfinite(raw_preds).all():
                raise ValueError("Model 2 produced non-finite or shape-mismatched predictions.")
            clipped = np.clip(raw_preds, 0.0, 100.0)
            scores = {
                poi.id: round(float(score), 2) for poi, score in zip(pois, clipped, strict=True)
            }
            return scores, loaded.model_version, False
        except Exception as exc:  # noqa: BLE001 - runtime inference failure degrades cleanly
            logger.warning(
                "Model 2 inference failed for '%s' (%s); falling back to '%s'.",
                loaded.model_version,
                exc,
                FALLBACK_MODEL_VERSION,
            )

    fallback_scores = score_pois_heuristic_baseline(traveler, pois)
    return fallback_scores, FALLBACK_MODEL_VERSION, True


def select_diverse_top_k(
    pois: Sequence[POIItem],
    scores: dict[str, float],
    *,
    top_k: int = 15,
) -> list[POIItem]:
    """Select up to ``top_k`` POIs balancing categories and sights vs. food/drink venues.

    Uses deterministic tie-breaking ``(-score, name.casefold(), id)`` and two passes:
    1. First pass enforces a per-category cap (``max(2, ceil(top_k * 0.35))``) and a combined
       food/cafe cap (``max(3, ceil(top_k * 0.45))``) when non-food POIs exist, so a single
       category cannot monopolize all Top-15 highlights.
    2. Second pass fills any remaining slots by pure score if the destination has few categories.
    """
    if top_k <= 0 or not pois:
        return []

    ordered = sorted(
        pois,
        key=lambda poi: (-scores.get(poi.id, 0.0), poi.name.casefold(), poi.id),
    )
    per_category_cap = max(2, math.ceil(top_k * 0.35))
    has_non_food = any(poi.category not in _FOOD_CATEGORIES for poi in ordered)
    food_group_cap = max(3, math.ceil(top_k * 0.45)) if has_non_food else top_k

    cat_counts: Counter[str] = Counter()
    food_count = 0
    selected: list[POIItem] = []
    deferred: list[POIItem] = []

    for poi in ordered:
        if len(selected) >= top_k:
            break
        is_food = poi.category in _FOOD_CATEGORIES
        if cat_counts[poi.category] >= per_category_cap or (
            is_food and food_count >= food_group_cap
        ):
            deferred.append(poi)
            continue
        selected.append(poi)
        cat_counts[poi.category] += 1
        if is_food:
            food_count += 1

    for poi in deferred:
        if len(selected) >= top_k:
            break
        selected.append(poi)

    return selected


def rank_pois(
    *,
    traveler: POITravelerFeatureInput,
    pois: Sequence[POIItem],
    destination_slug: str,
    top_k: int = 15,
    include_all: bool = False,
    artifact_path: str | Path | None = None,
    ranked_at: datetime | None = None,
) -> POIRankingResult:
    """Rank curated destination POIs with Model 2 + diversity-aware Top-K highlights."""
    timestamp = datetime.now(UTC) if ranked_at is None else ranked_at
    scores, model_version, is_fallback = score_pois_batch(
        traveler,
        pois,
        artifact_path=artifact_path,
    )

    if not pois:
        return POIRankingResult(
            destination_slug=destination_slug,
            model_version=model_version,
            is_fallback=is_fallback,
            ranked_at=timestamp,
            top_k=top_k,
            total_candidates=0,
            has_place_tags=bool(traveler.place_tags),
            items=(),
        )

    top_picks = select_diverse_top_k(pois, scores, top_k=top_k)
    top_rank_by_id = {poi.id: rank for rank, poi in enumerate(top_picks, start=1)}

    if include_all:
        remaining = sorted(
            (poi for poi in pois if poi.id not in top_rank_by_id),
            key=lambda poi: (-scores.get(poi.id, 0.0), poi.name.casefold(), poi.id),
        )
        ordered_output = [*top_picks, *remaining]
    else:
        ordered_output = top_picks

    scored_items: list[ScoredPOI] = []
    for poi in ordered_output:
        poi_input = poi_feature_input_from_item(poi)
        reasons = build_poi_recommendation_reasons(traveler, poi_input, max_reasons=3)
        rank = top_rank_by_id.get(poi.id)
        scored_items.append(
            ScoredPOI(
                poi=poi,
                compatibility_score=scores.get(poi.id, 0.0),
                is_top_pick=rank is not None,
                top_pick_rank=rank,
                recommendation_reasons=tuple(reasons),
            )
        )

    return POIRankingResult(
        destination_slug=destination_slug,
        model_version=model_version,
        is_fallback=is_fallback,
        ranked_at=timestamp,
        top_k=top_k,
        total_candidates=len(pois),
        has_place_tags=bool(traveler.place_tags),
        items=tuple(scored_items),
    )
