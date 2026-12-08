"""Backend orchestration for deterministic trip itinerary generation (VOY-23)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import time
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.schemas.itinerary import (
    GeneratedCostEstimate,
    ItineraryCandidate,
    TimeWindowSpec,
    TripItineraryGenerateRequest,
    TripItineraryGenerateResponse,
)
from app.schemas.poi import POIItem
from app.schemas.profile import TravelPace
from app.schemas.shortlist import TripShortlistItem, TripShortlistItemInput
from app.schemas.trip import EffectiveTripPreferences, TripDraftResponse
from app.schemas.trip_save import TripCostBreakdown
from app.services.itinerary_scheduler import (
    DEFAULT_TIME_WINDOWS,
    DEFAULT_TRANSITION_MINUTES,
    RESTAURANT_CATEGORY,
    SIGHTSEEING_CATEGORIES,
    allocate_itinerary,
)
from app.services.poi_recommender import (
    score_pois_batch,
    traveler_input_from_effective_preferences,
)
from app.services.trip_schedule import (
    DestinationCostReference,
    PoiScheduleRecord,
    compute_default_cost_estimate,
)

SCORER_VERSION = "curated_heuristic_v1"
SIGHTSEEING_FILLERS_PER_DAY = 2
RESTAURANT_FILLERS_PER_DAY = 2

_RELAXED_TIME_WINDOWS: tuple[TimeWindowSpec, ...] = (
    TimeWindowSpec(slot="morning", start_time=time(10, 0), end_time=time(12, 0)),
    TimeWindowSpec(slot="afternoon", start_time=time(13, 30), end_time=time(16, 30)),
    TimeWindowSpec(slot="evening", start_time=time(18, 30), end_time=time(20, 30)),
)

_ACTIVE_TIME_WINDOWS: tuple[TimeWindowSpec, ...] = (
    TimeWindowSpec(slot="morning", start_time=time(8, 30), end_time=time(12, 0)),
    TimeWindowSpec(slot="afternoon", start_time=time(13, 0), end_time=time(17, 30)),
    TimeWindowSpec(slot="evening", start_time=time(18, 0), end_time=time(21, 30)),
)


def _category_interest_alignment(
    category: str,
    effective_preferences: EffectiveTripPreferences,
) -> float:
    scores = effective_preferences.interest_scores
    if category in {"museum", "landmark"}:
        return scores.culture
    if category in {"park", "nature"}:
        return scores.nature
    if category in {"restaurant", "cafe"}:
        return scores.gastronomy
    if category == "nightlife":
        return scores.nightlife
    if category == "adventure":
        return scores.adventure
    if category == "entertainment":
        return 0.5 * scores.culture + 0.5 * scores.relaxation
    return 0.5


def score_candidate_pois(
    pois: Sequence[POIItem],
    effective_preferences: EffectiveTripPreferences,
    user_place_tags: Sequence[str] = (),
) -> dict[str, float]:
    """Score destination POIs deterministically in [0, 100] (Model 2 plug-in seam)."""
    user_tag_set = {tag for tag in user_place_tags if tag}
    tag_denom = min(len(user_tag_set), 3) if user_tag_set else 1
    crowd_tolerance = effective_preferences.crowd_tolerance

    scores: dict[str, float] = {}
    for poi in pois:
        interest_component = (
            _category_interest_alignment(poi.category, effective_preferences) * 45.0
        )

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


def select_diverse_fillers(
    pois: Sequence[POIItem],
    scores: dict[str, float],
    limit: int,
    min_sightseeing: int = 0,
    min_restaurants: int = 0,
) -> list[POIItem]:
    """Select top-scoring filler POIs while balancing categories across the day pool.

    The best ``min_sightseeing`` sights (museums, landmarks, parks...) and ``min_restaurants``
    restaurants are always included, so every day can have lunch, dinner and something to
    visit in between, whatever the traveler's interests lean towards.
    """
    if limit <= 0 or not pois:
        return []

    ordered = sorted(
        pois,
        key=lambda poi: (-scores.get(poi.id, 0.0), poi.name.lower(), poi.id),
    )
    per_category_cap = max(2, math.ceil(limit * 0.35))
    category_counts: Counter[str] = Counter()
    selected: list[POIItem] = []
    deferred: list[POIItem] = []

    sights = [poi for poi in ordered if poi.category in SIGHTSEEING_CATEGORIES]
    restaurants = [poi for poi in ordered if poi.category == RESTAURANT_CATEGORY]
    reserved = sights[: max(0, min_sightseeing)] + restaurants[: max(0, min_restaurants)]
    reserved = sorted(
        reserved,
        key=lambda poi: (-scores.get(poi.id, 0.0), poi.name.lower(), poi.id),
    )[:limit]
    reserved_ids = {poi.id for poi in reserved}
    for poi in reserved:
        selected.append(poi)
        category_counts[poi.category] += 1
    ordered = [poi for poi in ordered if poi.id not in reserved_ids]

    for poi in ordered:
        if len(selected) >= limit:
            break
        if category_counts[poi.category] < per_category_cap:
            selected.append(poi)
            category_counts[poi.category] += 1
        else:
            deferred.append(poi)

    for poi in deferred:
        if len(selected) >= limit:
            break
        selected.append(poi)

    return selected


def _candidate_from_poi(
    poi: POIItem,
    *,
    recommendation_score: float,
    pinned: bool,
    selected_by_user: bool,
    allow_repeat: bool,
) -> ItineraryCandidate:
    return ItineraryCandidate(
        poi_id=poi.id,
        name=poi.name,
        category=poi.category,
        latitude=poi.latitude,
        longitude=poi.longitude,
        visit_duration_minutes=poi.visit_duration_minutes,
        recommendation_score=recommendation_score,
        pinned=pinned,
        selected_by_user=selected_by_user,
        opening_hours=poi.opening_hours,
        admission_cost_eur=poi.admission_cost_eur,
        admission_fee_status=poi.admission_fee_status,
        indoor_outdoor=poi.indoor_outdoor,
        interest_tags=list(poi.interest_tags),
        website=poi.website,
        allow_repeat=allow_repeat,
    )


def build_candidates(
    *,
    pois: Sequence[POIItem],
    shortlist: Sequence[TripShortlistItem | TripShortlistItemInput],
    scores: dict[str, float],
    max_candidates: int,
    include_recommended_fillers: bool,
    allow_repeat_poi_ids: set[str],
    min_sightseeing_fillers: int = 0,
    min_restaurant_fillers: int = 0,
) -> list[ItineraryCandidate]:
    """Assemble prioritized scheduler candidates from user shortlist and scored destination POIs."""
    pois_by_id = {poi.id: poi for poi in pois}
    excluded_ids: set[str] = set()
    included_ids: set[str] = set()
    candidates: list[ItineraryCandidate] = []

    for entry in shortlist:
        poi_id = str(entry.poi_id)
        if not entry.selected_by_user:
            excluded_ids.add(poi_id)
            continue

        included_ids.add(poi_id)
        poi = pois_by_id.get(poi_id)
        score = scores.get(poi_id, 50.0)
        allow_repeat = poi_id in allow_repeat_poi_ids

        if poi is not None:
            candidates.append(
                _candidate_from_poi(
                    poi,
                    recommendation_score=score,
                    pinned=entry.pinned,
                    selected_by_user=True,
                    allow_repeat=allow_repeat,
                )
            )
        elif isinstance(entry, TripShortlistItem):
            candidates.append(
                ItineraryCandidate(
                    poi_id=poi_id,
                    name=entry.name,
                    category=entry.category,
                    latitude=entry.latitude,
                    longitude=entry.longitude,
                    visit_duration_minutes=entry.visit_duration_minutes,
                    recommendation_score=score,
                    pinned=entry.pinned,
                    selected_by_user=True,
                    opening_hours=entry.opening_hours,
                    admission_cost_eur=entry.admission_cost_eur,
                    admission_fee_status=entry.admission_fee_status,
                    indoor_outdoor=entry.indoor_outdoor,
                    interest_tags=[],
                    website=entry.website,
                    allow_repeat=allow_repeat,
                )
            )

    if include_recommended_fillers:
        filler_pool = [
            poi for poi in pois if poi.id not in included_ids and poi.id not in excluded_ids
        ]
        fillers = select_diverse_fillers(
            filler_pool,
            scores,
            max_candidates,
            min_sightseeing=min_sightseeing_fillers,
            min_restaurants=min_restaurant_fillers,
        )
        for poi in fillers:
            candidates.append(
                _candidate_from_poi(
                    poi,
                    recommendation_score=scores.get(poi.id, 0.0),
                    pinned=False,
                    selected_by_user=False,
                    allow_repeat=poi.id in allow_repeat_poi_ids,
                )
            )

    return candidates


def scheduling_params_for_pace(
    travel_pace: TravelPace,
) -> tuple[tuple[TimeWindowSpec, ...], int]:
    """Map traveler pace to daily scheduling windows and inter-stop transition buffer."""
    if travel_pace == "relaxed":
        return _RELAXED_TIME_WINDOWS, 30
    if travel_pace == "active":
        return _ACTIVE_TIME_WINDOWS, DEFAULT_TRANSITION_MINUTES
    return DEFAULT_TIME_WINDOWS, DEFAULT_TRANSITION_MINUTES


def generate_trip_itinerary(
    *,
    trip: TripDraftResponse,
    destination_pois: Sequence[POIItem],
    shortlist: Sequence[TripShortlistItem | TripShortlistItemInput],
    user_place_tags: Sequence[str],
    affordability: DestinationCostReference | None,
    request: TripItineraryGenerateRequest,
) -> TripItineraryGenerateResponse:
    """Score curated POIs, run deterministic scheduling, and compute indicative cost preview."""
    if trip.destination_id is None or trip.destination is None:
        raise ValueError("Trip must have an associated destination to generate an itinerary.")

    traveler = traveler_input_from_effective_preferences(
        trip.effective_preferences,
        user_place_tags=user_place_tags,
    )
    scores, scorer_version, _is_fallback = score_pois_batch(traveler, destination_pois)
    allow_repeat_ids = {str(poi_id) for poi_id in request.allow_repeat_poi_ids}
    candidates = build_candidates(
        pois=destination_pois,
        shortlist=shortlist,
        scores=scores,
        max_candidates=request.max_candidates,
        include_recommended_fillers=request.include_recommended_fillers,
        allow_repeat_poi_ids=allow_repeat_ids,
        # Per day: a lunch and a dinner, plus a morning sight and one between the meals.
        min_sightseeing_fillers=SIGHTSEEING_FILLERS_PER_DAY * trip.trip_days,
        min_restaurant_fillers=RESTAURANT_FILLERS_PER_DAY * trip.trip_days,
    )

    windows, transition_minutes = scheduling_params_for_pace(
        trip.effective_preferences.travel_pace,
    )
    generated = allocate_itinerary(
        candidates,
        start_date=trip.start_date,
        end_date=trip.end_date,
        timezone=trip.destination.timezone,
        destination_slug=trip.destination.slug,
        windows=windows,
        transition_minutes=transition_minutes,
    )

    scheduled_pois: list[PoiScheduleRecord] = []
    for day in generated.days:
        for item in day.items:
            scheduled_pois.append(
                PoiScheduleRecord(
                    id=UUID(item.poi_id),
                    destination_id=trip.destination_id,
                    destination_slug=trip.destination.slug,
                    category=item.category,
                    admission_cost_eur=(
                        Decimal(str(item.admission_cost_eur))
                        if item.admission_cost_eur is not None
                        else None
                    ),
                    admission_fee_status=item.admission_fee_status,
                    opening_hours=item.opening_hours,
                )
            )

    cost = compute_default_cost_estimate(
        trip_days=trip.trip_days,
        traveler_count=trip.traveler_count,
        total_budget_eur=trip.total_budget_eur,
        comfort_preference=trip.effective_preferences.comfort_preference,
        affordability=affordability,
        scheduled_pois=scheduled_pois,
    )
    remaining_budget = (trip.total_budget_eur - cost.estimated_total_eur).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    cost_estimate = GeneratedCostEstimate(
        estimated_total_eur=cost.estimated_total_eur,
        user_budget_eur=trip.total_budget_eur,
        remaining_budget_eur=remaining_budget,
        cost_breakdown=TripCostBreakdown.model_validate(cost.cost_breakdown),
        warnings=cost.warnings,
        exclusions=cost.exclusions,
        is_indicative=cost.is_indicative,
    )

    return TripItineraryGenerateResponse(
        trip_id=trip.id,
        destination_slug=generated.destination_slug,
        timezone=generated.timezone,
        start_date=generated.start_date,
        end_date=generated.end_date,
        day_count=generated.day_count,
        days=generated.days,
        infeasible_selections=generated.infeasible_selections,
        warnings=generated.warnings,
        cost_estimate=cost_estimate,
        scorer_version=scorer_version,
    )
