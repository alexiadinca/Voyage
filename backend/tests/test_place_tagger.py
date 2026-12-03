"""Offline unit tests for the VOY-64 29-tag place classifier."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.services.place_tags import load_place_tags  # noqa: E402
from data.importers.google_maps_importer import (  # noqa: E402
    GOOGLE_MAPS_ATTRIBUTION,
    GOOGLE_MAPS_SOURCE,
    GoogleMapsCandidate,
)
from data.importers.wikidata_enricher import SightCandidate  # noqa: E402
from data.normalization.place_tagger import (  # noqa: E402
    apply_tags_to_candidate,
    load_canonical_tag_ids,
    load_tag_rules,
    parse_tag_rules,
    tag_place,
)
from data.normalization.poi_normalizer import NormalizedPOI  # noqa: E402


def _make_google_candidate(
    *,
    slug: str = "bucharest",
    category: str = "restaurant",
    google_categories: list[str] | None = None,
    name: str = "Test Place",
    description: str | None = None,
    attributes: list[str] | None = None,
    price_level: int | None = 2,
    search_phrases: list[str] | None = None,
    source_id: str = "ChIJtest",
) -> GoogleMapsCandidate:
    cats = google_categories if google_categories is not None else []
    phrases = search_phrases if search_phrases is not None else []
    attrs = attributes if attributes is not None else []
    poi = NormalizedPOI(
        destination_slug=slug,
        osm_type=None,
        osm_id=None,
        source_id=source_id,
        name=name,
        category=category,
        interest_tags=[],
        latitude=44.43,
        longitude=26.10,
        description=description,
        admission_cost_eur=None,
        admission_fee_status="unknown",
        opening_hours=None,
        website=None,
        visit_duration_minutes=75,
        indoor_outdoor="indoor",
        source=GOOGLE_MAPS_SOURCE,
        source_attribution=GOOGLE_MAPS_ATTRIBUTION,
        source_imported_at="2026-12-03T12:00:00+00:00",
        source_tags={
            "google_categories": cats,
            "search_phrases": phrases,
            "attributes": attrs,
            "fallback_tags": [],
        },
        curated_estimates={},
        price_level=price_level,
        rating=4.6,
        review_count=200,
    )
    return GoogleMapsCandidate(
        poi=poi,
        bucket=category,
        google_categories=cats,
        raw_price=None,
        search_phrases=phrases,
        thumbnail_url=None,
        attributes=attrs,
    )


def _make_sight_candidate(
    *,
    slug: str = "rome",
    category: str = "landmark",
    raw_osm_tags: dict[str, str] | None = None,
    wikidata_type_labels: list[str] | None = None,
    name: str = "Test Sight",
    osm_id: int = 1001,
) -> SightCandidate:
    osm = raw_osm_tags if raw_osm_tags is not None else {}
    wd = wikidata_type_labels if wikidata_type_labels is not None else []
    poi = NormalizedPOI(
        destination_slug=slug,
        osm_type="way",
        osm_id=osm_id,
        source_id=f"way/{osm_id}",
        name=name,
        category=category,
        interest_tags=[],
        latitude=41.90,
        longitude=12.49,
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
        source_tags={**osm, "wikidata_type_labels": wd},
        curated_estimates={},
        wikidata_id="Q1",
        wikipedia_url="https://en.wikipedia.org/wiki/Test",
    )
    return SightCandidate(
        poi=poi,
        edition_count=20,
        wikidata_type_labels=wd,
        commons_image_filename="Test.jpg",
        raw_osm_tags=osm,
    )


def test_rules_file_matches_canonical_tag_file_and_rejects_unknown_ids() -> None:
    backend_tags = load_place_tags()
    canonical_ids = load_canonical_tag_ids()
    assert len(canonical_ids) == 29
    assert tuple(t.id for t in backend_tags.tags) == canonical_ids

    rules = load_tag_rules()
    assert set(rules.rules) == set(canonical_ids)

    with pytest.raises(ValueError, match="Unknown tag id"):
        parse_tag_rules(
            {"rules": {"not_a_real_tag": {"lane": "google"}}},
            canonical_order=canonical_ids,
        )

    with pytest.raises(ValueError, match="Unknown tag id"):
        parse_tag_rules(
            {
                "rules": {"brunch": {"lane": "google", "implies": ["fake_tag"]}},
            },
            canonical_order=canonical_ids,
        )

    with pytest.raises(ValueError, match="Unknown tag id"):
        parse_tag_rules(
            {
                "rules": {"brunch": {"lane": "google"}},
                "search_phrase_fallback_tags": {"brunch": "bogus"},
            },
            canonical_order=canonical_ids,
        )


def test_all_29_canonical_tags_have_positive_rules_and_no_legacy_tags() -> None:
    canonical_ids = set(load_canonical_tag_ids())
    legacy_tags = {"culture", "art", "food", "sightseeing", "cuisine:italian", "ski", "family"}

    cases: list[tuple[str, GoogleMapsCandidate | SightCandidate]] = [
        # Food (8)
        ("local_cuisine", _make_google_candidate(slug="rome", google_categories=["Trattoria"])),
        ("street_food", _make_google_candidate(google_categories=["Kebab shop"])),
        ("fine_dining", _make_google_candidate(google_categories=["Fine dining restaurant"])),
        ("vegan_vegetarian", _make_google_candidate(google_categories=["Vegan restaurant"])),
        ("seafood", _make_google_candidate(google_categories=["Seafood restaurant"])),
        ("brunch", _make_google_candidate(google_categories=["Brunch restaurant"])),
        (
            "specialty_coffee",
            _make_google_candidate(category="cafe", google_categories=["Coffee roasters"]),
        ),
        (
            "bakery_dessert",
            _make_google_candidate(category="cafe", google_categories=["French patisserie"]),
        ),
        # Drinks and night (7)
        (
            "cocktail_bars",
            _make_google_candidate(category="nightlife", google_categories=["Cocktail bar"]),
        ),
        (
            "wine_bars",
            _make_google_candidate(category="nightlife", google_categories=["Wine bar"]),
        ),
        (
            "craft_beer",
            _make_google_candidate(category="nightlife", google_categories=["Brewpub"]),
        ),
        (
            "live_music",
            _make_google_candidate(category="nightlife", google_categories=["Jazz club"]),
        ),
        (
            "electronic_clubs",
            _make_google_candidate(
                category="nightlife",
                google_categories=["Night club"],
                description="Underground techno and house music until dawn.",
            ),
        ),
        (
            "mainstream_clubs",
            _make_google_candidate(
                category="nightlife",
                google_categories=["Night club"],
                description="Top 40 hits and cocktail tables.",
            ),
        ),
        (
            "rooftop_views",
            _make_google_candidate(
                category="nightlife",
                google_categories=["Bar"],
                name="Sky Bar Terrace",
                description="Panoramic rooftop views over Old Town.",
            ),
        ),
        # Culture (9)
        ("history", _make_sight_candidate(raw_osm_tags={"historic": "monument"})),
        (
            "ancient_archaeology",
            _make_sight_candidate(raw_osm_tags={"historic": "archaeological_site"}),
        ),
        ("castles_palaces", _make_sight_candidate(raw_osm_tags={"historic": "castle"})),
        ("religious_sites", _make_sight_candidate(raw_osm_tags={"amenity": "place_of_worship"})),
        (
            "art_galleries",
            _make_sight_candidate(
                category="museum",
                raw_osm_tags={"tourism": "museum", "museum": "art"},
            ),
        ),
        (
            "modern_art",
            _make_sight_candidate(
                category="museum",
                wikidata_type_labels=["modern art museum"],
            ),
        ),
        (
            "science_nature_museums",
            _make_sight_candidate(
                category="museum",
                wikidata_type_labels=["natural history museum"],
            ),
        ),
        (
            "street_art",
            _make_sight_candidate(
                raw_osm_tags={"tourism": "artwork", "artwork_type": "mural"},
            ),
        ),
        ("markets_shopping", _make_sight_candidate(raw_osm_tags={"amenity": "marketplace"})),
        # Outdoors (5)
        (
            "viewpoints",
            _make_sight_candidate(category="nature", raw_osm_tags={"tourism": "viewpoint"}),
        ),
        ("hiking", _make_sight_candidate(category="nature", raw_osm_tags={"natural": "waterfall"})),
        (
            "water_sports",
            _make_sight_candidate(category="adventure", raw_osm_tags={"sport": "kayaking"}),
        ),
        ("parks_gardens", _make_sight_candidate(category="park", raw_osm_tags={"leisure": "park"})),
        (
            "zoos_theme_parks",
            _make_sight_candidate(category="entertainment", raw_osm_tags={"tourism": "aquarium"}),
        ),
    ]

    tested_tags = {expected_tag for expected_tag, _ in cases}
    assert tested_tags == canonical_ids

    for expected_tag, candidate in cases:
        result = tag_place(candidate)
        assert expected_tag in result.tags, f"Expected {expected_tag} in {result.tags}"
        assert set(result.tags).issubset(canonical_ids)
        assert not (set(result.tags) & legacy_tags)


def test_combined_rules_castle_modern_art_fine_dining_and_clubs() -> None:
    castle = _make_sight_candidate(raw_osm_tags={"historic": "castle"})
    assert tag_place(castle).tags == ["history", "castles_palaces"]

    modern_museum = _make_sight_candidate(
        category="museum",
        wikidata_type_labels=["modern art museum"],
    )
    assert tag_place(modern_museum).tags == ["art_galleries", "modern_art"]

    price_4_restaurant = _make_google_candidate(
        google_categories=["Restaurant"],
        price_level=4,
    )
    assert tag_place(price_4_restaurant).tags == ["fine_dining"]

    electronic = _make_google_candidate(
        category="nightlife",
        google_categories=["Night club"],
        attributes=["Electronic music", "Techno"],
    )
    assert tag_place(electronic).tags == ["electronic_clubs"]

    # "Romanian" should not falsely trigger "Roman" ancient_archaeology.
    romanian_museum = _make_sight_candidate(
        category="museum",
        wikidata_type_labels=["Romanian museum"],
    )
    assert "ancient_archaeology" not in tag_place(romanian_museum).tags


def test_google_fallback_only_runs_when_own_categories_yield_no_tags_and_is_marked() -> None:
    # Plain "Coffee shop" does not match specialty_coffee directly -> uses fallback (max 2).
    plain_coffee = _make_google_candidate(
        category="cafe",
        google_categories=["Coffee shop"],
        search_phrases=["specialty_coffee", "brunch", "bakery"],
    )
    res = apply_tags_to_candidate(plain_coffee)
    assert res.tags == ["brunch", "specialty_coffee"]
    assert res.fallback_tags == ["brunch", "specialty_coffee"]
    assert plain_coffee.poi.interest_tags == ["brunch", "specialty_coffee"]
    assert plain_coffee.poi.source_tags["fallback_tags"] == ["brunch", "specialty_coffee"]
    assert plain_coffee.poi.source_tags["tagged_by_fallback_only"] is True

    # Own category matches -> search phrases do NOT add extra fallback tags.
    vegan_spot = _make_google_candidate(
        category="restaurant",
        google_categories=["Vegan restaurant"],
        search_phrases=["vegan", "local_cuisine", "street_food"],
    )
    res_vegan = apply_tags_to_candidate(vegan_spot)
    assert res_vegan.tags == ["vegan_vegetarian"]
    assert res_vegan.fallback_tags == []
    assert vegan_spot.poi.source_tags["fallback_tags"] == []
    assert vegan_spot.poi.source_tags["tagged_by_fallback_only"] is False
