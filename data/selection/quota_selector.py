"""Pure deterministic quota selector for curated destination places (VOY-138).

Takes tagged sight and Google Maps candidates for one destination and selects at most
200 places across four buckets (85 sights, 60 restaurants, 25 cafes, 30 nightlife),
preserving tag coverage, a 70/30 mainstream/hidden-gem mix, a 25/50/25 price mix over
priced places, and the no-backfill rule. Performs no network or database I/O.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any

from data.importers.google_maps_importer import GoogleMapsCandidate
from data.importers.wikidata_enricher import SightCandidate
from data.normalization.poi_normalizer import NormalizedPOI

DEFAULT_BUCKET_CAPS: dict[str, int] = {
    "sights": 85,
    "restaurant": 60,
    "cafe": 25,
    "nightlife": 30,
}

BUCKET_TAGS: dict[str, tuple[str, ...]] = {
    "sights": (
        "history",
        "ancient_archaeology",
        "castles_palaces",
        "religious_sites",
        "art_galleries",
        "modern_art",
        "science_nature_museums",
        "street_art",
        "markets_shopping",
        "viewpoints",
        "hiking",
        "water_sports",
        "parks_gardens",
        "zoos_theme_parks",
    ),
    "restaurant": (
        "local_cuisine",
        "street_food",
        "fine_dining",
        "vegan_vegetarian",
        "seafood",
        "brunch",
    ),
    "cafe": (
        "specialty_coffee",
        "bakery_dessert",
    ),
    "nightlife": (
        "cocktail_bars",
        "wine_bars",
        "craft_beer",
        "live_music",
        "electronic_clubs",
        "mainstream_clubs",
        "rooftop_views",
    ),
}

MIN_PER_TAG = 3
HIDDEN_GEM_SHARE = 0.30
HIDDEN_GEM_MIN_RATING = 4.5
SIGHTS_TOP_SHARE = 0.70
SIGHTS_MAX_PER_CATEGORY = 35

PRICE_TIER_TARGETS: dict[str, float] = {
    "low": 0.25,
    "mid": 0.50,
    "high": 0.25,
}
PRICE_TOLERANCE = 0.10


@dataclass(slots=True)
class SelectionResult:
    """Selected places for one destination, grouped by bucket and flattened."""

    destination_slug: str
    by_bucket: dict[str, list[NormalizedPOI]]
    picked_pois: list[NormalizedPOI]


def _clone_poi(
    poi: NormalizedPOI,
    *,
    popularity_score: float,
    is_hidden_gem: bool,
) -> NormalizedPOI:
    return replace(
        poi,
        interest_tags=list(poi.interest_tags),
        source_tags=dict(poi.source_tags),
        curated_estimates=dict(poi.curated_estimates),
        popularity_score=popularity_score,
        is_hidden_gem=is_hidden_gem,
    )


def compute_percentiles(values_by_id: dict[str, float]) -> dict[str, float]:
    """Compute average-rank percentiles in [0.0, 1.0] rounded to 4 decimals."""
    count = len(values_by_id)
    if count == 0:
        return {}
    if count == 1:
        only_key = next(iter(values_by_id))
        return {only_key: 1.0}

    all_values = sorted(values_by_id.values())
    percentiles: dict[str, float] = {}
    for key, value in values_by_id.items():
        below = sum(1 for item in all_values if item < value)
        equal = sum(1 for item in all_values if item == value)
        rank = below + 0.5 * (equal - 1)
        percentiles[key] = round(rank / (count - 1), 4)
    return percentiles


def price_tier(price_level: int | None) -> str | None:
    """Map price_level 1..4 into low / mid / high tier, or None when unpriced."""
    if price_level == 1:
        return "low"
    if price_level == 2:
        return "mid"
    if price_level in (3, 4):
        return "high"
    return None


def bayesian_quality(
    review_count: int,
    rating: float,
    median_reviews: float,
    mean_rating: float,
) -> float:
    """Compute shrunk quality score (n*r + m*mean_r) / (n + m)."""
    denom = review_count + median_reviews
    if denom <= 0:
        return rating
    return (review_count * rating + median_reviews * mean_rating) / denom


def _price_guard_allows(
    tier: str | None,
    tier_counts: Counter[str],
    available_tiers: set[str],
) -> bool:
    if tier is None:
        return True
    other_tiers = available_tiers - {tier}
    if not other_tiers:
        return True
    new_total = sum(tier_counts.values()) + 1
    projected_share = (tier_counts[tier] + 1) / new_total
    return projected_share <= PRICE_TIER_TARGETS[tier] + PRICE_TOLERANCE + 1e-9


def _pick_from_pool_with_price_guard(
    pool: list[GoogleMapsCandidate],
    *,
    max_to_add: int,
    cap: int,
    picked: list[GoogleMapsCandidate],
    picked_ids: set[str],
    tier_counts: Counter[str],
) -> int:
    """Greedily add up to max_to_add candidates from pool while honoring the price guard."""
    remaining = [c for c in pool if c.poi.source_id not in picked_ids]
    added = 0

    while added < max_to_add and len(picked) < cap and remaining:
        available_tiers = {
            t for c in remaining if (t := price_tier(c.poi.price_level)) is not None
        }
        chosen_idx: int | None = None

        for idx, candidate in enumerate(remaining):
            tier = price_tier(candidate.poi.price_level)
            if _price_guard_allows(tier, tier_counts, available_tiers):
                chosen_idx = idx
                break

        if chosen_idx is None:
            # Happens only when total_priced is very small (e.g. 0 or 1) or all remaining
            # tiers exceed target+tolerance. Pick the tier with the largest deficit to target.
            total_priced = sum(tier_counts.values())
            best_deficit = float("-inf")
            for idx, candidate in enumerate(remaining):
                tier = price_tier(candidate.poi.price_level)
                if tier is None:
                    chosen_idx = idx
                    break
                current_share = tier_counts[tier] / total_priced if total_priced > 0 else 0.0
                deficit = PRICE_TIER_TARGETS[tier] - current_share
                if deficit > best_deficit:
                    best_deficit = deficit
                    chosen_idx = idx

        assert chosen_idx is not None
        chosen = remaining.pop(chosen_idx)
        picked.append(chosen)
        picked_ids.add(chosen.poi.source_id)
        chosen_tier = price_tier(chosen.poi.price_level)
        if chosen_tier is not None:
            tier_counts[chosen_tier] += 1
        added += 1

    return added


def pick_google_bucket(
    candidates: list[GoogleMapsCandidate],
    *,
    cap: int,
    bucket_tags: tuple[str, ...],
) -> list[NormalizedPOI]:
    """Select up to cap places for one Google Maps bucket (restaurant, cafe, or nightlife)."""
    if cap <= 0 or not candidates:
        return []

    reviews = [int(c.poi.review_count or 0) for c in candidates]
    ratings = [float(c.poi.rating or 0.0) for c in candidates]
    median_reviews = float(statistics.median(reviews))
    mean_rating = float(statistics.mean(ratings))

    percentiles = compute_percentiles(
        {c.poi.source_id: float(c.poi.review_count or 0) for c in candidates}
    )
    qualities: dict[str, float] = {
        c.poi.source_id: bayesian_quality(
            int(c.poi.review_count or 0),
            float(c.poi.rating or 0.0),
            median_reviews,
            mean_rating,
        )
        for c in candidates
    }
    hidden_flags: dict[str, bool] = {
        c.poi.source_id: (
            float(c.poi.rating or 0.0) >= HIDDEN_GEM_MIN_RATING
            and int(c.poi.review_count or 0) < median_reviews
        )
        for c in candidates
    }

    by_quality = sorted(
        candidates,
        key=lambda c: (-qualities[c.poi.source_id], -(c.poi.review_count or 0), c.poi.source_id),
    )
    by_reviews = sorted(
        candidates,
        key=lambda c: (-(c.poi.review_count or 0), -qualities[c.poi.source_id], c.poi.source_id),
    )

    picked: list[GoogleMapsCandidate] = []
    picked_ids: set[str] = set()
    tier_counts: Counter[str] = Counter()

    def add_candidate(candidate: GoogleMapsCandidate) -> None:
        picked.append(candidate)
        picked_ids.add(candidate.poi.source_id)
        tier = price_tier(candidate.poi.price_level)
        if tier is not None:
            tier_counts[tier] += 1

    # 1. Tag coverage: at least 3 highest-quality places per bucket tag where available.
    for tag in bucket_tags:
        if len(picked) >= cap:
            break
        existing = sum(1 for item in picked if tag in item.poi.interest_tags)
        needed = max(0, MIN_PER_TAG - existing)
        if needed == 0:
            continue
        for candidate in by_quality:
            if needed <= 0 or len(picked) >= cap:
                break
            if candidate.poi.source_id in picked_ids:
                continue
            if tag in candidate.poi.interest_tags:
                add_candidate(candidate)
                needed -= 1

    # 2. Hidden gems: fill up to 30% of cap by quality, respecting price guard.
    hidden_target = math.floor(HIDDEN_GEM_SHARE * cap + 0.5 + 1e-9)
    current_hidden = sum(1 for item in picked if hidden_flags[item.poi.source_id])
    hidden_needed = max(0, hidden_target - current_hidden)
    if hidden_needed > 0 and len(picked) < cap:
        hidden_pool = [c for c in by_quality if hidden_flags[c.poi.source_id]]
        _pick_from_pool_with_price_guard(
            hidden_pool,
            max_to_add=hidden_needed,
            cap=cap,
            picked=picked,
            picked_ids=picked_ids,
            tier_counts=tier_counts,
        )

    # 3. Mainstream: fill remaining slots by review count (non-hidden first to hold 70/30).
    if len(picked) < cap:
        mainstream_pool = [c for c in by_reviews if not hidden_flags[c.poi.source_id]]
        _pick_from_pool_with_price_guard(
            mainstream_pool,
            max_to_add=cap - len(picked),
            cap=cap,
            picked=picked,
            picked_ids=picked_ids,
            tier_counts=tier_counts,
        )

    # If mainstream pool ran out before cap, fill from any remaining hidden gems.
    if len(picked) < cap:
        leftover_pool = [c for c in by_reviews if c.poi.source_id not in picked_ids]
        _pick_from_pool_with_price_guard(
            leftover_pool,
            max_to_add=cap - len(picked),
            cap=cap,
            picked=picked,
            picked_ids=picked_ids,
            tier_counts=tier_counts,
        )

    return [
        _clone_poi(
            item.poi,
            popularity_score=percentiles[item.poi.source_id],
            is_hidden_gem=hidden_flags[item.poi.source_id],
        )
        for item in picked
    ]


def pick_sights_bucket(
    candidates: list[SightCandidate],
    *,
    cap: int = DEFAULT_BUCKET_CAPS["sights"],
    max_per_category: int = SIGHTS_MAX_PER_CATEGORY,
    bucket_tags: tuple[str, ...] = BUCKET_TAGS["sights"],
) -> list[NormalizedPOI]:
    """Select up to cap sights: 70% top editions + 30% less-known with image, max 35/category."""
    if cap <= 0 or not candidates:
        return []

    percentiles = compute_percentiles(
        {c.poi.source_id: float(c.edition_count) for c in candidates}
    )
    ordered = sorted(candidates, key=lambda c: (-c.edition_count, c.poi.source_id))

    top_target = math.floor(SIGHTS_TOP_SHARE * cap + 0.5 + 1e-9)
    picked_pairs: list[tuple[SightCandidate, bool]] = []
    picked_ids: set[str] = set()
    category_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()

    def can_add(candidate: SightCandidate) -> bool:
        return (
            candidate.poi.source_id not in picked_ids
            and category_counts[candidate.poi.category] < max_per_category
        )

    def add_sight(candidate: SightCandidate, *, is_hidden: bool) -> None:
        picked_pairs.append((candidate, is_hidden))
        picked_ids.add(candidate.poi.source_id)
        category_counts[candidate.poi.category] += 1
        for tag in candidate.poi.interest_tags:
            tag_counts[tag] += 1

    # 1. Top 60 (70% of 85) by Wikipedia editions, respecting max 35 per category.
    for candidate in ordered:
        if len(picked_pairs) >= top_target:
            break
        if can_add(candidate):
            add_sight(candidate, is_hidden=False)

    # 2. Up to 25 less-known sights with >= 1 edition and an image, covering under-represented tags.
    less_known_pool = [
        c
        for c in ordered
        if c.poi.source_id not in picked_ids
        and c.edition_count >= 1
        and c.commons_image_filename is not None
    ]

    while len(picked_pairs) < cap:
        eligible = [c for c in less_known_pool if can_add(c)]
        if not eligible:
            break
        under_tags = {tag for tag in bucket_tags if tag_counts[tag] < MIN_PER_TAG}
        if under_tags:
            tagged_eligible = [
                c for c in eligible if any(tag in under_tags for tag in c.poi.interest_tags)
            ]
            if tagged_eligible:
                # Pick candidate covering the most under-represented tags.
                best = max(
                    tagged_eligible,
                    key=lambda c: (
                        sum(1 for tag in c.poi.interest_tags if tag in under_tags),
                        c.edition_count,
                        # Invert source_id tie-break via separate sort below.
                    ),
                )
                best_gain = sum(1 for tag in best.poi.interest_tags if tag in under_tags)
                top_gain = [
                    c
                    for c in tagged_eligible
                    if sum(1 for tag in c.poi.interest_tags if tag in under_tags) == best_gain
                ]
                top_gain.sort(key=lambda c: (-c.edition_count, c.poi.source_id))
                add_sight(top_gain[0], is_hidden=True)
                continue

        # No eligible candidate fills an under-represented tag: take next by editions, source_id.
        eligible.sort(key=lambda c: (-c.edition_count, c.poi.source_id))
        add_sight(eligible[0], is_hidden=True)

    return [
        _clone_poi(
            item.poi,
            popularity_score=percentiles[item.poi.source_id],
            is_hidden_gem=is_hidden,
        )
        for item, is_hidden in picked_pairs
    ]


def select_destination_places(
    destination_slug: str,
    sight_candidates: list[SightCandidate],
    gmaps_candidates: list[GoogleMapsCandidate],
    *,
    bucket_caps: dict[str, int] | None = None,
) -> SelectionResult:
    """Select curated places across all four buckets for one destination."""
    caps = {**DEFAULT_BUCKET_CAPS, **(bucket_caps or {})}

    sights = pick_sights_bucket(
        sight_candidates,
        cap=caps["sights"],
        bucket_tags=BUCKET_TAGS["sights"],
    )

    by_google_bucket: dict[str, list[GoogleMapsCandidate]] = {
        "restaurant": [],
        "cafe": [],
        "nightlife": [],
    }
    for candidate in gmaps_candidates:
        if candidate.bucket in by_google_bucket:
            by_google_bucket[candidate.bucket].append(candidate)

    restaurants = pick_google_bucket(
        by_google_bucket["restaurant"],
        cap=caps["restaurant"],
        bucket_tags=BUCKET_TAGS["restaurant"],
    )
    cafes = pick_google_bucket(
        by_google_bucket["cafe"],
        cap=caps["cafe"],
        bucket_tags=BUCKET_TAGS["cafe"],
    )
    nightlife = pick_google_bucket(
        by_google_bucket["nightlife"],
        cap=caps["nightlife"],
        bucket_tags=BUCKET_TAGS["nightlife"],
    )

    by_bucket: dict[str, list[NormalizedPOI]] = {
        "sights": sights,
        "restaurant": restaurants,
        "cafe": cafes,
        "nightlife": nightlife,
    }
    picked_pois = [*sights, *restaurants, *cafes, *nightlife]
    return SelectionResult(
        destination_slug=destination_slug,
        by_bucket=by_bucket,
        picked_pois=picked_pois,
    )


def summarize_bucket_mix(pois: list[NormalizedPOI]) -> dict[str, Any]:
    """Compute hidden-gem share and priced-tier shares for verification and reporting."""
    total = len(pois)
    hidden = sum(1 for p in pois if p.is_hidden_gem)
    priced = [t for p in pois if (t := price_tier(p.price_level)) is not None]
    priced_counts = Counter(priced)
    priced_total = len(priced)
    return {
        "count": total,
        "hidden_gem_count": hidden,
        "hidden_gem_share": round(hidden / total, 4) if total else 0.0,
        "priced_count": priced_total,
        "unpriced_count": total - priced_total,
        "price_shares": {
            tier: round(priced_counts[tier] / priced_total, 4) if priced_total else 0.0
            for tier in ("low", "mid", "high")
        },
    }
