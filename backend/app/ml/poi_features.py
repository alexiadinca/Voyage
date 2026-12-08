"""Shared feature engineering for Model 2 (personalized POI compatibility ranking).

Both offline training (``ml/training/``) and online FastAPI inference import from this module so
training and serving compute identical features with zero train/serve skew and zero POI/city-ID
shortcuts.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.ml.destination_features import INTEREST_KEYS, INTEREST_LABELS
from app.schemas.poi import POIItem
from app.services.place_tags import load_place_tags

FEATURE_SCHEMA_VERSION = 1

FEATURE_COLUMNS: tuple[str, ...] = (
    "tag_exact_hit",
    "tag_poi_precision",
    "tag_multi_match",
    "tag_group_match",
    "tag_group_mismatch",
    "interest_primary_align",
    "interest_max_align",
    "interest_cosine",
    "popularity_score",
    "crowd_popularity_fit",
    "hidden_gem_crowd_align",
    "comfort_style_fit",
    "quality_rating_norm",
    "metadata_completeness",
)

# Target within-destination popularity percentile per crowd_tolerance level.
CROWD_TARGET_POPULARITY: Mapping[str, float] = {
    "low": 0.35,
    "medium": 0.65,
    "high": 0.90,
}

# Fallback group mapping when a POI has no canonical interest_tags populated.
CATEGORY_TO_TAG_GROUP: Mapping[str, str] = {
    "restaurant": "food",
    "cafe": "food",
    "nightlife": "drinks_night",
    "museum": "culture",
    "landmark": "culture",
    "entertainment": "culture",
    "park": "outdoors",
    "nature": "outdoors",
    "adventure": "outdoors",
}

# Baseline 8-interest weights per Voyage POI category (aligned with VALID_POI_CATEGORIES).
CATEGORY_INTEREST_WEIGHTS: Mapping[str, Mapping[str, float]] = {
    "museum": {"culture": 1.0},
    "landmark": {"culture": 0.85, "relaxation": 0.15},
    "park": {"nature": 0.65, "relaxation": 0.35},
    "restaurant": {"gastronomy": 1.0},
    "cafe": {"gastronomy": 0.65, "relaxation": 0.35},
    "nature": {"nature": 0.75, "adventure": 0.25},
    "adventure": {"adventure": 0.75, "nature": 0.25},
    "entertainment": {"culture": 0.45, "relaxation": 0.35, "nightlife": 0.20},
    "nightlife": {"nightlife": 1.0},
    "other": {"culture": 0.35, "relaxation": 0.35, "nature": 0.30},
}

# Explicit 8-interest weights for every canonical tag in place_tags_v1.json (all 29 tags).
TAG_INTEREST_WEIGHTS: Mapping[str, Mapping[str, float]] = {
    # Food (8)
    "local_cuisine": {"gastronomy": 0.80, "culture": 0.20},
    "street_food": {"gastronomy": 0.85, "culture": 0.15},
    "fine_dining": {"gastronomy": 0.80, "relaxation": 0.20},
    "vegan_vegetarian": {"gastronomy": 0.85, "relaxation": 0.15},
    "seafood": {"gastronomy": 0.80, "beach": 0.20},
    "brunch": {"gastronomy": 0.65, "relaxation": 0.35},
    "specialty_coffee": {"gastronomy": 0.60, "relaxation": 0.40},
    "bakery_dessert": {"gastronomy": 0.80, "relaxation": 0.20},
    # Drinks and night (7)
    "cocktail_bars": {"nightlife": 0.75, "gastronomy": 0.25},
    "wine_bars": {"nightlife": 0.55, "gastronomy": 0.45},
    "craft_beer": {"nightlife": 0.70, "gastronomy": 0.30},
    "live_music": {"nightlife": 0.65, "culture": 0.35},
    "electronic_clubs": {"nightlife": 1.0},
    "mainstream_clubs": {"nightlife": 1.0},
    "rooftop_views": {"nightlife": 0.55, "relaxation": 0.45},
    # Culture (9)
    "history": {"culture": 1.0},
    "ancient_archaeology": {"culture": 1.0},
    "castles_palaces": {"culture": 0.90, "relaxation": 0.10},
    "religious_sites": {"culture": 0.90, "relaxation": 0.10},
    "art_galleries": {"culture": 1.0},
    "modern_art": {"culture": 1.0},
    "science_nature_museums": {"culture": 0.70, "nature": 0.30},
    "street_art": {"culture": 0.85, "adventure": 0.15},
    "markets_shopping": {"culture": 0.50, "gastronomy": 0.30, "relaxation": 0.20},
    # Outdoors (5)
    "viewpoints": {"nature": 0.60, "relaxation": 0.40},
    "hiking": {"adventure": 0.55, "nature": 0.45},
    "water_sports": {"beach": 0.55, "adventure": 0.45},
    "parks_gardens": {"nature": 0.60, "relaxation": 0.40},
    "zoos_theme_parks": {"adventure": 0.45, "relaxation": 0.35, "nature": 0.20},
}

# Canonical tags that signal upscale or budget-friendly spending style.
UPSCALE_PLACE_TAGS: frozenset[str] = frozenset(
    {"fine_dining", "wine_bars", "cocktail_bars", "rooftop_views"}
)
BUDGET_PLACE_TAGS: frozenset[str] = frozenset(
    {"street_food", "parks_gardens", "viewpoints", "hiking", "street_art"}
)

# Bayesian rating smoothing prior centered on the curated Google Maps mean (~4.65★) so
# an average rated venue maps to 0.50 — strictly neutral vs unrated OSM/Wikidata sights.
BAYESIAN_RATING_PRIOR_MEAN = 4.65
BAYESIAN_RATING_PRIOR_WEIGHT = 50.0
RATING_NORM_LOW = 4.30
RATING_NORM_HIGH = 5.00
NEUTRAL_QUALITY_SCORE = 0.5

REQUIRED_POI_EXAMPLE_COLUMNS: tuple[str, ...] = (
    *(f"user_{key}_score" for key in INTEREST_KEYS),
    "user_crowd_tolerance",
    "user_comfort_preference",
    "user_place_tags",
    "poi_category",
    "poi_interest_tags",
    "poi_popularity_score",
    "poi_is_hidden_gem",
    "poi_rating",
    "poi_review_count",
    "poi_admission_fee_status",
    "poi_admission_cost_eur",
    "poi_has_opening_hours",
    "poi_has_image",
)


@dataclass(frozen=True)
class POITravelerFeatureInput:
    """Normalized traveler profile attributes consumed by Model 2."""

    culture: float
    nature: float
    adventure: float
    relaxation: float
    gastronomy: float
    nightlife: float
    beach: float
    winter_sports: float
    crowd_tolerance: str
    comfort_preference: str
    travel_pace: str = "balanced"
    place_tags: tuple[str, ...] = ()

    def interest_vector(self) -> tuple[float, ...]:
        return tuple(float(getattr(self, key)) for key in INTEREST_KEYS)


@dataclass(frozen=True)
class POIFeatureInput:
    """Curated POI attributes consumed by Model 2 (no destination-slug or POI-ID shortcuts)."""

    poi_id: str
    name: str
    category: str
    interest_tags: tuple[str, ...] = ()
    popularity_score: float | None = None
    is_hidden_gem: bool = False
    rating: float | None = None
    review_count: int | None = None
    admission_fee_status: str = "unknown"
    admission_cost_eur: float | None = None
    has_opening_hours: bool = False
    has_image: bool = False


def poi_feature_input_from_item(poi: POIItem) -> POIFeatureInput:
    """Convert a stored API ``POIItem`` into a ``POIFeatureInput``."""
    return POIFeatureInput(
        poi_id=poi.id,
        name=poi.name,
        category=poi.category,
        interest_tags=tuple(poi.interest_tags),
        popularity_score=poi.popularity_score,
        is_hidden_gem=bool(poi.is_hidden_gem),
        rating=poi.rating,
        review_count=poi.review_count,
        admission_fee_status=poi.admission_fee_status,
        admission_cost_eur=poi.admission_cost_eur,
        has_opening_hours=bool(poi.opening_hours and poi.opening_hours.strip()),
        has_image=bool(poi.image_url and poi.image_url.strip()),
    )


def parse_tag_collection(raw: Any) -> tuple[str, ...]:
    """Normalize a tag sequence, JSON array string, or pipe/comma-separated string."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return ()
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped or stripped in {"[]", "{}"}:
            return ()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            items = parsed if isinstance(parsed, list) else []
        elif "|" in stripped:
            items = stripped.split("|")
        else:
            items = stripped.split(",")
    elif isinstance(raw, (list, tuple, set, frozenset, np.ndarray)):
        items = list(raw)
    else:
        return ()

    seen: set[str] = set()
    normalized: list[str] = []
    for item in items:
        token = str(item).strip()
        if token and token not in seen:
            seen.add(token)
            normalized.append(token)
    return tuple(normalized)


def _canonical_tag_group_map() -> dict[str, str]:
    definition = load_place_tags()
    return {tag.id: tag.group for tag in definition.tags}


def _canonical_tag_label_map() -> dict[str, str]:
    definition = load_place_tags()
    return {tag.id: tag.label for tag in definition.tags}


def poi_interest_profile(category: str, poi_tags: Sequence[str]) -> np.ndarray:
    """Build a normalized 8-dimensional interest weight vector for one POI.

    Blends the POI's category baseline with its canonical ``interest_tags`` (weighting specific
    canonical tags higher when present) and L1-normalizes the vector so every POI sums to 1.0.
    """
    vec = np.zeros(len(INTEREST_KEYS), dtype=float)
    key_index = {key: idx for idx, key in enumerate(INTEREST_KEYS)}

    cat_weights = CATEGORY_INTEREST_WEIGHTS.get(category, CATEGORY_INTEREST_WEIGHTS["other"])
    tag_vecs = [TAG_INTEREST_WEIGHTS[tag] for tag in poi_tags if tag in TAG_INTEREST_WEIGHTS]

    if tag_vecs:
        cat_scale = 0.35
        tag_scale = 0.65 / len(tag_vecs)
        for key, weight in cat_weights.items():
            vec[key_index[key]] += cat_scale * weight
        for tag_weight_map in tag_vecs:
            for key, weight in tag_weight_map.items():
                vec[key_index[key]] += tag_scale * weight
    else:
        for key, weight in cat_weights.items():
            vec[key_index[key]] += weight

    total = float(vec.sum())
    if total > 0.0:
        vec /= total
    return vec


def compute_bayesian_quality_score(
    rating: float | None,
    review_count: int | None,
) -> float:
    """Compute a source-neutral ``[0, 1]`` quality score.

    Returns ``0.5`` (neutral) when ``rating`` is missing (e.g., OSM/Wikidata sights) so places
    without commercial review ratings are never systematically penalized against Google Maps
    restaurants and nightlife venues.
    """
    if rating is None or (isinstance(rating, float) and math.isnan(rating)):
        return NEUTRAL_QUALITY_SCORE

    r = max(0.0, min(5.0, float(rating)))
    if review_count is None or (isinstance(review_count, float) and math.isnan(review_count)):
        v = 0.0
    else:
        v = max(0.0, float(review_count))

    bayesian = (v * r + BAYESIAN_RATING_PRIOR_WEIGHT * BAYESIAN_RATING_PRIOR_MEAN) / (
        v + BAYESIAN_RATING_PRIOR_WEIGHT
    )
    normalized = (bayesian - RATING_NORM_LOW) / (RATING_NORM_HIGH - RATING_NORM_LOW)
    return max(0.0, min(1.0, normalized))


def compute_comfort_style_fit(
    comfort_preference: str,
    *,
    poi_tags: Sequence[str],
    admission_fee_status: str,
    admission_cost_eur: float | None,
) -> float:
    """Compute ``[0, 1]`` alignment between traveler comfort preference and POI spending style."""
    tag_set = set(poi_tags)
    cost = (
        None
        if admission_cost_eur is None
        or (isinstance(admission_cost_eur, float) and math.isnan(admission_cost_eur))
        else float(admission_cost_eur)
    )

    is_upscale = bool(tag_set & UPSCALE_PLACE_TAGS) or (cost is not None and cost >= 25.0)
    is_budget = (
        admission_fee_status == "free"
        or (cost is not None and cost == 0.0)
        or (bool(tag_set & BUDGET_PLACE_TAGS) and not is_upscale)
    )

    if is_upscale:
        poi_tier = "premium"
    elif is_budget:
        poi_tier = "economy"
    else:
        poi_tier = "standard"

    fit_matrix: Mapping[tuple[str, str], float] = {
        ("economy", "economy"): 1.0,
        ("economy", "standard"): 0.70,
        ("economy", "premium"): 0.25,
        ("standard", "economy"): 0.80,
        ("standard", "standard"): 0.85,
        ("standard", "premium"): 0.65,
        ("premium", "economy"): 0.55,
        ("premium", "standard"): 0.80,
        ("premium", "premium"): 1.0,
    }
    return fit_matrix.get((comfort_preference, poi_tier), 0.75)


def compute_single_pair_features(
    *,
    user_interests: np.ndarray,
    user_crowd_tolerance: str,
    user_comfort_preference: str,
    user_place_tags: Sequence[str],
    poi_category: str,
    poi_tags: Sequence[str],
    poi_popularity_score: float | None,
    poi_is_hidden_gem: bool,
    poi_rating: float | None,
    poi_review_count: int | None,
    poi_admission_fee_status: str,
    poi_admission_cost_eur: float | None,
    poi_has_opening_hours: bool,
    poi_has_image: bool,
    tag_group_map: Mapping[str, str],
    max_per_group: int,
) -> dict[str, float]:
    """Compute the canonical ``FEATURE_COLUMNS`` dict for one traveler–POI pair."""
    u_tags = {tag for tag in user_place_tags if tag in tag_group_map}
    p_tags = {tag for tag in poi_tags if tag in tag_group_map}

    if u_tags and p_tags:
        exact_matches = len(u_tags & p_tags)
        tag_exact_hit = 1.0 if exact_matches > 0 else 0.0
        tag_poi_precision = exact_matches / len(p_tags)
        tag_multi_match = min(exact_matches, 3) / 3.0
    else:
        exact_matches = 0
        tag_exact_hit = 0.0
        tag_poi_precision = 0.0
        tag_multi_match = 0.0

    if u_tags:
        user_group_counts: dict[str, int] = {}
        for tag in u_tags:
            grp = tag_group_map[tag]
            user_group_counts[grp] = user_group_counts.get(grp, 0) + 1

        poi_groups = {tag_group_map[tag] for tag in p_tags}
        if not poi_groups:
            fallback_group = CATEGORY_TO_TAG_GROUP.get(poi_category)
            if fallback_group is not None:
                poi_groups = {fallback_group}

        if poi_groups:
            group_strengths = [
                min(user_group_counts.get(grp, 0) / max(1, max_per_group), 1.0)
                for grp in poi_groups
            ]
            tag_group_match = float(sum(group_strengths) / len(group_strengths))
            any_group_overlap = any(user_group_counts.get(grp, 0) > 0 for grp in poi_groups)
            tag_group_mismatch = 1.0 if (exact_matches == 0 and not any_group_overlap) else 0.0
        else:
            tag_group_match = 0.5
            tag_group_mismatch = 0.0
    else:
        tag_group_match = 0.5
        tag_group_mismatch = 0.0

    poi_vec = poi_interest_profile(poi_category, tuple(p_tags))
    interest_primary_align = float(np.dot(user_interests, poi_vec))
    interest_max_align = float(np.max(user_interests * poi_vec))
    u_norm = float(np.linalg.norm(user_interests))
    p_norm = float(np.linalg.norm(poi_vec))
    interest_cosine = (
        float(np.dot(user_interests, poi_vec) / (u_norm * p_norm))
        if u_norm > 0.0 and p_norm > 0.0
        else 0.0
    )

    if poi_popularity_score is None or (
        isinstance(poi_popularity_score, float) and math.isnan(poi_popularity_score)
    ):
        popularity = 0.5
    else:
        popularity = max(0.0, min(1.0, float(poi_popularity_score)))

    crowd_target = CROWD_TARGET_POPULARITY.get(
        user_crowd_tolerance,
        CROWD_TARGET_POPULARITY["medium"],
    )
    crowd_popularity_fit = max(0.0, 1.0 - abs(popularity - crowd_target))

    if poi_is_hidden_gem:
        if user_crowd_tolerance == "low":
            hidden_gem_crowd_align = 1.0
        elif user_crowd_tolerance == "high":
            hidden_gem_crowd_align = 0.0
        else:
            hidden_gem_crowd_align = 0.5
    else:
        hidden_gem_crowd_align = 0.0

    comfort_style_fit = compute_comfort_style_fit(
        user_comfort_preference,
        poi_tags=tuple(p_tags),
        admission_fee_status=poi_admission_fee_status,
        admission_cost_eur=poi_admission_cost_eur,
    )
    quality_rating_norm = compute_bayesian_quality_score(poi_rating, poi_review_count)
    metadata_completeness = (
        (0.5 if poi_has_opening_hours else 0.0)
        + (0.3 if poi_has_image else 0.0)
        + (0.2 if p_tags else 0.0)
    )

    return {
        "tag_exact_hit": tag_exact_hit,
        "tag_poi_precision": tag_poi_precision,
        "tag_multi_match": tag_multi_match,
        "tag_group_match": tag_group_match,
        "tag_group_mismatch": tag_group_mismatch,
        "interest_primary_align": interest_primary_align,
        "interest_max_align": interest_max_align,
        "interest_cosine": interest_cosine,
        "popularity_score": popularity,
        "crowd_popularity_fit": crowd_popularity_fit,
        "hidden_gem_crowd_align": hidden_gem_crowd_align,
        "comfort_style_fit": comfort_style_fit,
        "quality_rating_norm": quality_rating_norm,
        "metadata_completeness": metadata_completeness,
    }


def _to_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(numeric) else numeric


def _to_optional_int(value: Any) -> int | None:
    numeric = _to_optional_float(value)
    return None if numeric is None else int(round(numeric))


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, np.integer, np.floating)):
        if isinstance(value, float) and math.isnan(value):
            return False
        return bool(int(value))
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return False


def build_poi_feature_frame_from_examples(frame: pd.DataFrame) -> pd.DataFrame:
    """Transform a raw POI training/evaluation DataFrame into canonical ``FEATURE_COLUMNS``."""
    missing = [col for col in REQUIRED_POI_EXAMPLE_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns for POI features: {missing}")

    if frame.empty:
        return pd.DataFrame(columns=list(FEATURE_COLUMNS), dtype=float)

    definition = load_place_tags()
    tag_group_map = {tag.id: tag.group for tag in definition.tags}
    max_per_group = definition.max_per_group

    u_cols = [f"user_{key}_score" for key in INTEREST_KEYS]
    u_mat = frame[u_cols].apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)

    computed_rows: list[dict[str, float]] = []
    for row_idx, (_, record) in enumerate(frame.iterrows()):
        computed_rows.append(
            compute_single_pair_features(
                user_interests=u_mat[row_idx],
                user_crowd_tolerance=str(record["user_crowd_tolerance"]),
                user_comfort_preference=str(record["user_comfort_preference"]),
                user_place_tags=parse_tag_collection(record["user_place_tags"]),
                poi_category=str(record["poi_category"]).strip().lower(),
                poi_tags=parse_tag_collection(record["poi_interest_tags"]),
                poi_popularity_score=_to_optional_float(record["poi_popularity_score"]),
                poi_is_hidden_gem=_to_bool(record["poi_is_hidden_gem"]),
                poi_rating=_to_optional_float(record["poi_rating"]),
                poi_review_count=_to_optional_int(record["poi_review_count"]),
                poi_admission_fee_status=str(record["poi_admission_fee_status"]).strip().lower(),
                poi_admission_cost_eur=_to_optional_float(record["poi_admission_cost_eur"]),
                poi_has_opening_hours=_to_bool(record["poi_has_opening_hours"]),
                poi_has_image=_to_bool(record["poi_has_image"]),
                tag_group_map=tag_group_map,
                max_per_group=max_per_group,
            )
        )

    return pd.DataFrame(
        computed_rows, index=frame.index, columns=list(FEATURE_COLUMNS), dtype=float
    )


def build_poi_feature_frame_for_inference(
    traveler: POITravelerFeatureInput,
    pois: Sequence[POIFeatureInput],
) -> pd.DataFrame:
    """Build the exact same ``FEATURE_COLUMNS`` matrix for runtime batch POI scoring."""
    if not pois:
        return pd.DataFrame(columns=list(FEATURE_COLUMNS), dtype=float)

    rows: list[dict[str, Any]] = []
    for poi in pois:
        row: dict[str, Any] = {
            "user_crowd_tolerance": traveler.crowd_tolerance,
            "user_comfort_preference": traveler.comfort_preference,
            "user_place_tags": list(traveler.place_tags),
            "poi_category": poi.category,
            "poi_interest_tags": list(poi.interest_tags),
            "poi_popularity_score": poi.popularity_score,
            "poi_is_hidden_gem": poi.is_hidden_gem,
            "poi_rating": poi.rating,
            "poi_review_count": poi.review_count,
            "poi_admission_fee_status": poi.admission_fee_status,
            "poi_admission_cost_eur": poi.admission_cost_eur,
            "poi_has_opening_hours": poi.has_opening_hours,
            "poi_has_image": poi.has_image,
        }
        for key in INTEREST_KEYS:
            row[f"user_{key}_score"] = getattr(traveler, key)
        rows.append(row)

    return build_poi_feature_frame_from_examples(pd.DataFrame(rows))


def build_poi_recommendation_reasons(
    traveler: POITravelerFeatureInput,
    poi: POIFeatureInput,
    *,
    max_reasons: int = 3,
) -> list[str]:
    """Generate concise, grounded explanation strings for one traveler–POI pair."""
    reasons: list[str] = []
    tag_labels = _canonical_tag_label_map()
    tag_groups = _canonical_tag_group_map()

    # 1. Exact canonical place-tag matches (highest clarity for the traveler).
    matched_tags = [
        tag for tag in poi.interest_tags if tag in traveler.place_tags and tag in tag_labels
    ]
    if len(matched_tags) >= 2:
        first_label = tag_labels[matched_tags[0]]
        second_label = tag_labels[matched_tags[1]]
        reasons.append(f"Matches your {first_label} and {second_label} tags")
    elif len(matched_tags) == 1:
        reasons.append(f"Matches your {tag_labels[matched_tags[0]]} tag")

    # 2. Strong interest-score alignment from the onboarding profile.
    poi_vec = poi_interest_profile(poi.category, poi.interest_tags)
    aligned_interests = sorted(
        (
            (getattr(traveler, key) * float(poi_vec[idx]), key)
            for idx, key in enumerate(INTEREST_KEYS)
            if getattr(traveler, key) >= 0.55 and float(poi_vec[idx]) >= 0.35
        ),
        reverse=True,
    )
    if aligned_interests and len(reasons) < max_reasons:
        top_key = aligned_interests[0][1]
        reasons.append(f"Fits your {INTEREST_LABELS[top_key]} interest")

    # 3. Crowd / hidden-gem or standout quality fit.
    if len(reasons) < max_reasons:
        if poi.is_hidden_gem and traveler.crowd_tolerance in {"low", "medium"}:
            reasons.append("Hidden gem suited to your crowd preference")
        elif (
            poi.popularity_score is not None
            and poi.popularity_score >= 0.85
            and traveler.crowd_tolerance != "low"
        ):
            reasons.append("Highly popular local highlight")
        elif poi.rating is not None and poi.rating >= 4.5 and (poi.review_count or 0) >= 100:
            reasons.append(f"Highly rated ({poi.rating:.1f}★)")

    # 4. Group-level tag fallback when no exact tag matched but the group matches.
    if not reasons and traveler.place_tags:
        user_groups = {tag_groups[t] for t in traveler.place_tags if t in tag_groups}
        poi_groups = {tag_groups[t] for t in poi.interest_tags if t in tag_groups}
        if not poi_groups:
            fallback_group = CATEGORY_TO_TAG_GROUP.get(poi.category)
            if fallback_group is not None:
                poi_groups = {fallback_group}
        if user_groups & poi_groups:
            reasons.append("Aligned with your preferred place styles")

    if not reasons:
        reasons.append("Well-rounded stop for your trip profile")

    return reasons[:max_reasons]
