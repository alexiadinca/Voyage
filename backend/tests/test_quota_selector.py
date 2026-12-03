"""Offline unit tests for the VOY-138 pure quota selector."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.importers.google_maps_importer import (  # noqa: E402
    GOOGLE_MAPS_ATTRIBUTION,
    GOOGLE_MAPS_SOURCE,
    GoogleMapsCandidate,
)
from data.importers.wikidata_enricher import SightCandidate  # noqa: E402
from data.normalization.poi_normalizer import NormalizedPOI  # noqa: E402
from data.selection.quota_selector import (  # noqa: E402
    BUCKET_TAGS,
    bayesian_quality,
    pick_google_bucket,
    pick_sights_bucket,
    select_destination_places,
    summarize_bucket_mix,
)


def _google_cand(
    idx: int,
    *,
    bucket: str = "restaurant",
    rating: float = 4.6,
    reviews: int = 300,
    price_level: int | None = 2,
    tags: list[str] | None = None,
) -> GoogleMapsCandidate:
    sid = f"gm-{bucket}-{idx:04d}"
    poi = NormalizedPOI(
        destination_slug="bucharest",
        osm_type=None,
        osm_id=None,
        source_id=sid,
        name=f"{bucket.title()} {idx}",
        category=bucket,
        interest_tags=list(tags or []),
        latitude=44.43,
        longitude=26.10,
        description=None,
        admission_cost_eur=None,
        admission_fee_status="unknown",
        opening_hours=None,
        website=None,
        visit_duration_minutes=75,
        indoor_outdoor="indoor",
        source=GOOGLE_MAPS_SOURCE,
        source_attribution=GOOGLE_MAPS_ATTRIBUTION,
        source_imported_at="2026-12-03T12:00:00+00:00",
        source_tags={},
        curated_estimates={},
        price_level=price_level,
        rating=rating,
        review_count=reviews,
    )
    return GoogleMapsCandidate(
        poi=poi,
        bucket=bucket,
        google_categories=[],
        raw_price=None,
        search_phrases=[],
        thumbnail_url=None,
        attributes=[],
    )


def _sight_cand(
    idx: int,
    *,
    category: str = "landmark",
    editions: int = 20,
    tags: list[str] | None = None,
    has_image: bool = True,
) -> SightCandidate:
    poi = NormalizedPOI(
        destination_slug="bucharest",
        osm_type="way",
        osm_id=1000 + idx,
        source_id=f"way/{1000 + idx}",
        name=f"Sight {idx}",
        category=category,
        interest_tags=list(tags or []),
        latitude=44.43,
        longitude=26.10,
        description=None,
        admission_cost_eur=None,
        admission_fee_status="unknown",
        opening_hours=None,
        website=None,
        visit_duration_minutes=60,
        indoor_outdoor="outdoor",
        source="openstreetmap_overpass",
        source_attribution="Data © OpenStreetMap contributors (ODbL)",
        source_imported_at="2026-12-03T12:00:00+00:00",
        source_tags={},
        curated_estimates={},
        wikidata_id=f"Q{1000 + idx}",
        wikipedia_url=f"https://en.wikipedia.org/wiki/Sight_{idx}",
    )
    return SightCandidate(
        poi=poi,
        edition_count=editions,
        wikidata_type_labels=[],
        commons_image_filename=f"Sight_{idx}.jpg" if has_image else None,
        raw_osm_tags={},
    )


def test_bayesian_quality_prefers_high_volume_over_small_sample_perfect_rating() -> None:
    small_5 = bayesian_quality(50, 5.0, median_reviews=300, mean_rating=4.4)
    big_47 = bayesian_quality(4000, 4.7, median_reviews=300, mean_rating=4.4)
    assert big_47 > small_5


def test_google_bucket_holds_cap_tag_coverage_hidden_gem_split_and_price_mix() -> None:
    tags = BUCKET_TAGS["restaurant"]
    candidates: list[GoogleMapsCandidate] = []
    idx = 0

    # 60 mainstream candidates (reviews 500..2000) across price levels 1, 2, 3, 4
    for i in range(60):
        price = [1, 2, 2, 3, 4][i % 5]
        tag = [tags[i % len(tags)]]
        candidates.append(
            _google_cand(
                idx,
                bucket="restaurant",
                rating=4.3 + (i % 5) * 0.1,
                reviews=600 + i * 25,
                price_level=price,
                tags=tag,
            )
        )
        idx += 1

    # 60 hidden-gem candidates (rating >= 4.5, reviews 60..250 < median) across price levels
    for i in range(60):
        price = [1, 2, 2, 3][i % 4]
        tag = [tags[i % len(tags)]]
        candidates.append(
            _google_cand(
                idx,
                bucket="restaurant",
                rating=4.6 + (i % 4) * 0.1,
                reviews=60 + i * 3,
                price_level=price,
                tags=tag,
            )
        )
        idx += 1

    picked = pick_google_bucket(candidates, cap=60, bucket_tags=tags)
    assert len(picked) == 60

    summary = summarize_bucket_mix(picked)
    assert summary["hidden_gem_count"] == 18
    assert summary["hidden_gem_share"] == 0.30

    shares = summary["price_shares"]
    assert 0.15 <= shares["low"] <= 0.35
    assert 0.40 <= shares["mid"] <= 0.60
    assert 0.15 <= shares["high"] <= 0.35

    for tag in tags:
        assert sum(1 for p in picked if tag in p.interest_tags) >= 3

    for p in picked:
        assert p.popularity_score is not None
        assert 0.0 <= p.popularity_score <= 1.0


def test_google_bucket_keeps_unpriced_places_without_distorting_price_mix() -> None:
    candidates: list[GoogleMapsCandidate] = []
    for i in range(20):
        candidates.append(
            _google_cand(
                i,
                bucket="cafe",
                rating=4.7,
                reviews=100 + i * 20,
                price_level=None,
                tags=["specialty_coffee"],
            )
        )
    for i in range(20, 50):
        candidates.append(
            _google_cand(
                i,
                bucket="cafe",
                rating=4.5,
                reviews=200 + i * 10,
                price_level=[1, 2, 2, 3][i % 4],
                tags=["bakery_dessert"],
            )
        )

    picked = pick_google_bucket(candidates, cap=25, bucket_tags=BUCKET_TAGS["cafe"])
    assert len(picked) == 25
    summary = summarize_bucket_mix(picked)
    assert summary["unpriced_count"] > 0
    assert summary["priced_count"] > 0
    assert 0.15 <= summary["price_shares"]["low"] <= 0.35
    assert 0.40 <= summary["price_shares"]["mid"] <= 0.60
    assert 0.15 <= summary["price_shares"]["high"] <= 0.35


def test_short_bucket_stays_short_with_no_backfill() -> None:
    candidates = [_google_cand(i, bucket="nightlife", reviews=80 + i * 10) for i in range(7)]
    picked = pick_google_bucket(candidates, cap=30, bucket_tags=BUCKET_TAGS["nightlife"])
    assert len(picked) == 7


def test_sights_bucket_enforces_cap_35_per_category_and_hidden_gem_image_rule() -> None:
    candidates: list[SightCandidate] = []
    idx = 0
    # 70 landmarks with high editions (to test the 35-per-category limit)
    for i in range(70):
        candidates.append(
            _sight_cand(idx, category="landmark", editions=200 - i, tags=["history"])
        )
        idx += 1
    # 35 museums with medium editions
    for i in range(35):
        candidates.append(
            _sight_cand(idx, category="museum", editions=100 - i, tags=["art_galleries"])
        )
        idx += 1
    # 25 parks with lower editions, including some without image or with 0 editions
    for i in range(25):
        candidates.append(
            _sight_cand(
                idx,
                category="park",
                editions=0 if i < 3 else 15 - (i % 10),
                tags=["parks_gardens"],
                has_image=(i >= 5),
            )
        )
        idx += 1
    # 5 nature viewpoints with images (under-represented tag)
    for i in range(5):
        candidates.append(
            _sight_cand(
                idx,
                category="nature",
                editions=4 + i,
                tags=["viewpoints"],
                has_image=True,
            )
        )
        idx += 1

    picked = pick_sights_bucket(candidates, cap=85)
    assert len(picked) == 85

    cat_counts = Counter(p.category for p in picked)
    assert max(cat_counts.values()) <= 35
    assert cat_counts["landmark"] == 35

    mainstream = [p for p in picked if not p.is_hidden_gem]
    hidden = [p for p in picked if p.is_hidden_gem]
    assert len(mainstream) == 60
    assert len(hidden) == 25

    # Every hidden gem sight had >= 1 edition and an image; viewpoints got tag coverage.
    by_id = {c.poi.source_id: c for c in candidates}
    for p in hidden:
        orig = by_id[p.source_id]
        assert orig.edition_count >= 1
        assert orig.commons_image_filename is not None

    assert sum(1 for p in picked if "viewpoints" in p.interest_tags) >= 3
    for p in picked:
        assert p.popularity_score is not None
        assert 0.0 <= p.popularity_score <= 1.0


def test_selection_is_deterministic_and_pure_across_input_orderings() -> None:
    sights = [
        _sight_cand(i, category=["landmark", "museum", "park"][i % 3], editions=10 + (i % 5))
        for i in range(30)
    ]
    gmaps = [
        _google_cand(i, bucket="restaurant", rating=4.6, reviews=100 + (i % 4) * 50)
        for i in range(20)
    ]

    first = select_destination_places("bucharest", sights, gmaps)
    second = select_destination_places("bucharest", list(reversed(sights)), list(reversed(gmaps)))

    first_sig = [
        (p.source, p.source_id, p.popularity_score, p.is_hidden_gem) for p in first.picked_pois
    ]
    second_sig = [
        (p.source, p.source_id, p.popularity_score, p.is_hidden_gem) for p in second.picked_pois
    ]
    assert first_sig == second_sig
    # Pure function: original candidate POIs were not mutated.
    assert all(c.poi.popularity_score is None for c in sights)
    assert all(c.poi.popularity_score is None for c in gmaps)
