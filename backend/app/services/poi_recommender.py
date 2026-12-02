"""Deterministic personalized POI scoring and diverse Top-N selection (VOY-21, VOY-73, VOY-74)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import date, timedelta
from uuid import UUID

from app.schemas.destination import MonthlyClimateRecord
from app.schemas.poi import DEFAULT_OSM_ATTRIBUTION, POIItem
from app.schemas.poi_recommendation import (
    POIRecommendationsResponse,
    POIScoreBreakdown,
    RecommendedPOI,
)
from app.schemas.profile import InterestScores

WEIGHT_INTEREST = 0.50
WEIGHT_BUDGET = 0.20
WEIGHT_SEASON = 0.15
WEIGHT_DATA_QUALITY = 0.15

SCORING_WEIGHTS: dict[str, float] = {
    "interest": WEIGHT_INTEREST,
    "budget": WEIGHT_BUDGET,
    "season": WEIGHT_SEASON,
    "data_quality": WEIGHT_DATA_QUALITY,
}

_CATEGORY_INTEREST_KEYS: dict[str, tuple[str, ...]] = {
    "museum": ("culture",),
    "landmark": ("culture", "relaxation"),
    "park": ("nature", "relaxation"),
    "restaurant": ("gastronomy",),
    "cafe": ("gastronomy", "relaxation"),
    "nature": ("nature", "beach"),
    "adventure": ("adventure", "winter_sports", "nature"),
    "entertainment": ("culture", "nightlife"),
    "nightlife": ("nightlife",),
    "other": (),
}

_TAG_INTEREST_MAP: dict[str, str] = {
    "art": "culture",
    "history": "culture",
    "architecture": "culture",
    "culture": "culture",
    "museum": "culture",
    "heritage": "culture",
    "monument": "culture",
    "food": "gastronomy",
    "cuisine": "gastronomy",
    "gastronomy": "gastronomy",
    "restaurant": "gastronomy",
    "cafe": "gastronomy",
    "coffee": "gastronomy",
    "wine": "gastronomy",
    "beach": "beach",
    "sea": "beach",
    "coast": "beach",
    "island": "beach",
    "ski": "winter_sports",
    "skiing": "winter_sports",
    "snow": "winter_sports",
    "winter_sports": "winter_sports",
    "nature": "nature",
    "hiking": "nature",
    "park": "nature",
    "garden": "nature",
    "viewpoint": "nature",
    "lake": "nature",
    "mountain": "nature",
    "adventure": "adventure",
    "sport": "adventure",
    "climbing": "adventure",
    "kayaking": "adventure",
    "surfing": "adventure",
    "scuba_diving": "adventure",
    "paragliding": "adventure",
    "nightlife": "nightlife",
    "bar": "nightlife",
    "club": "nightlife",
    "music": "nightlife",
    "entertainment": "nightlife",
    "theatre": "culture",
    "cinema": "culture",
    "relaxation": "relaxation",
    "spa": "relaxation",
    "wellness": "relaxation",
}

_INTEREST_REASON_LABELS: dict[str, str] = {
    "culture": "Strong match for your culture interest",
    "nature": "Matches your interest in nature",
    "adventure": "Fits your appetite for adventure",
    "relaxation": "Great fit for a relaxing pace",
    "gastronomy": "Matches your food and dining preferences",
    "nightlife": "Aligns with your nightlife preferences",
    "beach": "Matches your interest in coastal and beach spots",
    "winter_sports": "Fits your winter sports interest",
}

_COMFORT_ACTIVITY_THRESHOLDS_EUR: dict[str, float] = {
    "economy": 15.0,
    "standard": 30.0,
    "premium": 60.0,
}

_WINTER_TAGS: frozenset[str] = frozenset({"ski", "skiing", "winter_sports", "snow"})
_BEACH_TAGS: frozenset[str] = frozenset({"beach", "sea", "coast", "water_sports", "sun"})


def _clamp_100(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def _interest_value(interests: InterestScores, key: str) -> float:
    return float(getattr(interests, key))


def _score_interest(poi: POIItem, interests: InterestScores) -> tuple[float, str | None]:
    cat_keys = _CATEGORY_INTEREST_KEYS.get(poi.category, ())
    if cat_keys:
        cat_values = [_interest_value(interests, key) for key in cat_keys]
        category_score = sum(cat_values) / len(cat_values)
        best_key = max(cat_keys, key=lambda key: _interest_value(interests, key))
        best_val = _interest_value(interests, best_key)
    else:
        all_scores = sorted(
            (
                (key, _interest_value(interests, key))
                for key in (
                    "culture",
                    "nature",
                    "adventure",
                    "relaxation",
                    "gastronomy",
                    "nightlife",
                    "beach",
                    "winter_sports",
                )
            ),
            key=lambda pair: pair[1],
            reverse=True,
        )
        top_three = all_scores[:3]
        category_score = sum(val for _, val in top_three) / len(top_three)
        best_key, best_val = top_three[0]

    matched_tag_keys: list[str] = []
    for raw_tag in poi.interest_tags:
        mapped = _TAG_INTEREST_MAP.get(raw_tag.strip().lower())
        if mapped and mapped not in matched_tag_keys:
            matched_tag_keys.append(mapped)

    if matched_tag_keys:
        tag_values = [_interest_value(interests, key) for key in matched_tag_keys]
        tag_score = sum(tag_values) / len(tag_values)
        combined = 0.60 * category_score + 0.40 * tag_score
        top_tag_key = max(matched_tag_keys, key=lambda key: _interest_value(interests, key))
        top_tag_val = _interest_value(interests, top_tag_key)
        if top_tag_val > best_val:
            best_key, best_val = top_tag_key, top_tag_val
    else:
        combined = category_score

    reason = _INTEREST_REASON_LABELS.get(best_key) if best_val >= 0.65 else None
    return _clamp_100(combined * 100.0), reason


def _resolve_activity_budget_threshold(
    *,
    daily_activity_budget_eur: float | None,
    comfort_preference: str | None,
) -> tuple[float, str]:
    comfort = (comfort_preference or "standard").strip().lower()
    if comfort not in _COMFORT_ACTIVITY_THRESHOLDS_EUR:
        comfort = "standard"
    if daily_activity_budget_eur is not None and daily_activity_budget_eur > 0:
        return daily_activity_budget_eur, comfort
    return _COMFORT_ACTIVITY_THRESHOLDS_EUR[comfort], comfort


def _score_budget(
    poi: POIItem,
    *,
    daily_activity_budget_eur: float | None,
    comfort_preference: str | None,
) -> tuple[float, str | None]:
    if poi.admission_fee_status == "free" or poi.admission_cost_eur == 0.0:
        return 100.0, "Free entry"

    threshold, comfort = _resolve_activity_budget_threshold(
        daily_activity_budget_eur=daily_activity_budget_eur,
        comfort_preference=comfort_preference,
    )

    if poi.admission_fee_status == "known_amount" and poi.admission_cost_eur is not None:
        cost = float(poi.admission_cost_eur)
        if cost <= threshold:
            score = 100.0 - 20.0 * (cost / threshold)
            return _clamp_100(score), "Fits your activity budget"
        ratio = (cost - threshold) / (2.0 * threshold)
        score = 80.0 - 65.0 * min(1.0, ratio)
        return _clamp_100(max(10.0, score)), None

    if poi.admission_fee_status == "paid_unknown_amount":
        fallback = {"economy": 40.0, "standard": 55.0, "premium": 70.0}[comfort]
        return fallback, None

    return 65.0, None


def _months_in_range(start_date: date | None, end_date: date | None) -> set[int]:
    if start_date is None and end_date is None:
        return set()
    if start_date is not None and end_date is None:
        return {start_date.month}
    if start_date is None and end_date is not None:
        return {end_date.month}
    assert start_date is not None and end_date is not None
    if end_date < start_date:
        return {start_date.month}
    months: set[int] = set()
    cursor = start_date
    while cursor <= end_date and len(months) < 12:
        months.add(cursor.month)
        cursor += timedelta(days=1)
    return months


def _score_season(
    poi: POIItem,
    *,
    monthly_climate: Sequence[MonthlyClimateRecord] | None,
    start_date: date | None,
    end_date: date | None,
) -> tuple[float, str | None]:
    months = _months_in_range(start_date, end_date)
    matching = [rec for rec in (monthly_climate or ()) if rec.month in months] if months else []

    if not matching:
        neutral = {"mixed": 80.0, "indoor": 75.0, "outdoor": 75.0, "unknown": 70.0}
        return neutral.get(poi.indoor_outdoor, 70.0), None

    avg_temp = sum(rec.avg_temp_c for rec in matching) / len(matching)
    avg_precip = sum(rec.avg_precipitation_mm for rec in matching) / len(matching)
    avg_rainy = sum(rec.rainy_days for rec in matching) / len(matching)

    tags = {tag.strip().lower() for tag in poi.interest_tags}
    is_cold = avg_temp < 8.0
    is_rainy = avg_rainy >= 12.0 or avg_precip >= 90.0
    is_warm_sunny = avg_temp >= 20.0 and avg_rainy <= 8.0

    if tags & _WINTER_TAGS:
        if is_cold:
            return 95.0, "Ideal seasonal fit for winter activities"
        if avg_temp >= 20.0:
            return 25.0, None
        return 60.0, None

    if tags & _BEACH_TAGS:
        if is_warm_sunny:
            return 95.0, "Ideal for warm, sunny travel dates"
        if is_cold:
            return 25.0, None
        return 65.0, None

    if is_rainy:
        rainy_scores = {
            "indoor": (95.0, "Great indoor option for rainy weather"),
            "mixed": (75.0, None),
            "unknown": (60.0, None),
            "outdoor": (40.0, None),
        }
        return rainy_scores.get(poi.indoor_outdoor, (60.0, None))

    if is_cold:
        cold_scores = {
            "indoor": (90.0, "Well suited for cool-weather travel"),
            "mixed": (75.0, None),
            "unknown": (60.0, None),
            "outdoor": (50.0, None),
        }
        return cold_scores.get(poi.indoor_outdoor, (60.0, None))

    if is_warm_sunny:
        sunny_scores = {
            "outdoor": (95.0, "Ideal for sunny travel weather"),
            "mixed": (85.0, None),
            "indoor": (75.0, None),
            "unknown": (75.0, None),
        }
        return sunny_scores.get(poi.indoor_outdoor, (75.0, None))

    mild_scores = {"outdoor": 85.0, "mixed": 85.0, "indoor": 80.0, "unknown": 75.0}
    return mild_scores.get(poi.indoor_outdoor, 75.0), None


def _score_data_quality(poi: POIItem) -> float:
    base_by_status = {
        "manually_verified": 40.0,
        "auto_validated": 25.0,
        "unverified": 10.0,
    }
    score = base_by_status.get(poi.verification_status, 10.0)
    if poi.opening_hours and poi.opening_hours.strip():
        score += 20.0
    if poi.admission_fee_status in {"free", "known_amount"}:
        score += 15.0
    if poi.website and poi.website.strip():
        score += 10.0
    if poi.description and poi.description.strip():
        score += 10.0
    if poi.indoor_outdoor != "unknown":
        score += 5.0
    return _clamp_100(score)


def _sort_key(item: RecommendedPOI) -> tuple[float, float, str, str]:
    return (
        -item.recommendation_score,
        -item.score_breakdown.data_quality_score,
        item.name.lower(),
        item.poi_id,
    )


def select_diverse_top_pois(
    scored: Sequence[RecommendedPOI],
    *,
    top_n: int = 15,
) -> list[RecommendedPOI]:
    """Select up to `top_n` POIs while capping single-category dominance when multiple exist."""
    if not scored or top_n <= 0:
        return []

    ordered = sorted(scored, key=_sort_key)
    distinct_categories = len({item.category for item in ordered})
    target_count = min(top_n, len(ordered))

    if distinct_categories <= 1:
        picked = list(ordered[:target_count])
    else:
        category_cap = max(3, math.ceil(top_n / min(distinct_categories, 4)))
        counts: Counter[str] = Counter()
        picked = []
        picked_ids: set[str] = set()

        for item in ordered:
            if len(picked) >= target_count:
                break
            if counts[item.category] < category_cap:
                picked.append(item)
                picked_ids.add(item.poi_id)
                counts[item.category] += 1

        if len(picked) < target_count:
            for item in ordered:
                if len(picked) >= target_count:
                    break
                if item.poi_id not in picked_ids:
                    picked.append(item)
                    picked_ids.add(item.poi_id)

    picked.sort(key=_sort_key)
    return [
        item.model_copy(update={"is_top_recommendation": True, "top_rank": idx})
        for idx, item in enumerate(picked, start=1)
    ]


def rank_destination_pois(
    pois: Sequence[POIItem],
    *,
    destination_slug: str,
    interests: InterestScores,
    comfort_preference: str | None = None,
    budget_per_person_eur: float | None = None,
    trip_days: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    monthly_climate: Sequence[MonthlyClimateRecord] | None = None,
    top_n: int = 15,
    limit: int = 200,
    trip_id: UUID | None = None,
    source_attribution: str = DEFAULT_OSM_ATTRIBUTION,
) -> POIRecommendationsResponse:
    """Score, normalize (0-100), diversity-select Top-N, and rank destination POIs."""
    resolved_days = trip_days
    if resolved_days is None and start_date is not None and end_date is not None:
        if end_date >= start_date:
            resolved_days = (end_date - start_date).days + 1
    daily_activity_budget: float | None = None
    if budget_per_person_eur is not None and budget_per_person_eur > 0:
        days_for_budget = max(1, resolved_days or 3)
        daily_activity_budget = max(5.0, (budget_per_person_eur / days_for_budget) * 0.25)

    scored_items: list[RecommendedPOI] = []
    for poi in pois:
        interest_score, interest_reason = _score_interest(poi, interests)
        budget_score, budget_reason = _score_budget(
            poi,
            daily_activity_budget_eur=daily_activity_budget,
            comfort_preference=comfort_preference,
        )
        season_score, season_reason = _score_season(
            poi,
            monthly_climate=monthly_climate,
            start_date=start_date,
            end_date=end_date,
        )
        quality_score = _score_data_quality(poi)

        total_score = _clamp_100(
            WEIGHT_INTEREST * interest_score
            + WEIGHT_BUDGET * budget_score
            + WEIGHT_SEASON * season_score
            + WEIGHT_DATA_QUALITY * quality_score
        )

        reasons: list[str] = []
        for candidate_reason in (interest_reason, budget_reason, season_reason):
            if candidate_reason and candidate_reason not in reasons:
                reasons.append(candidate_reason)

        scored_items.append(
            RecommendedPOI(
                poi_id=poi.id,
                name=poi.name,
                category=poi.category,
                latitude=poi.latitude,
                longitude=poi.longitude,
                recommendation_score=total_score,
                estimated_cost_eur=poi.admission_cost_eur,
                admission_fee_status=poi.admission_fee_status,
                estimated_duration_minutes=poi.visit_duration_minutes,
                opening_hours=poi.opening_hours,
                indoor_outdoor=poi.indoor_outdoor,
                website=poi.website,
                is_top_recommendation=False,
                top_rank=None,
                score_breakdown=POIScoreBreakdown(
                    interest_score=interest_score,
                    budget_score=budget_score,
                    season_score=season_score,
                    data_quality_score=quality_score,
                ),
                recommendation_reasons=reasons,
            )
        )

    scored_items.sort(key=_sort_key)
    top_recommendations = select_diverse_top_pois(scored_items, top_n=top_n)
    rank_by_id = {item.poi_id: item.top_rank for item in top_recommendations}

    annotated_items = [
        item.model_copy(
            update={
                "is_top_recommendation": item.poi_id in rank_by_id,
                "top_rank": rank_by_id.get(item.poi_id),
            }
        )
        for item in scored_items[:limit]
    ]

    attribution = pois[0].source_attribution if pois else source_attribution
    return POIRecommendationsResponse(
        destination_slug=destination_slug,
        trip_id=trip_id,
        total_evaluated=len(scored_items),
        top_count=len(top_recommendations),
        weights=dict(SCORING_WEIGHTS),
        top_recommendations=top_recommendations,
        items=annotated_items,
        source_attribution=attribution,
    )
