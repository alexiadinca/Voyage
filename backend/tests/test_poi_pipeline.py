"""Automated tests for the VOY-18 offline POI import, normalization, and coverage pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.importers.db_loader import (  # noqa: E402
    UPSERT_POI_SQL,
    InMemoryPOIStore,
    _normalize_psycopg_url,
    _poi_to_sql_params,
)
from data.importers.destination_bounds import (  # noqa: E402
    ALL_DESTINATIONS,
    get_destination_bounds,
    list_destination_slugs,
)
from data.importers.overpass_importer import build_overpass_query  # noqa: E402
from data.normalization.poi_normalizer import (  # noqa: E402
    PRIMARY_CATEGORIES,
    NormalizedPOI,
    map_osm_tags,
    normalize_elements,
)
from data.validation.coverage_report import (  # noqa: E402
    MIN_USABLE_POIS_FOR_ELIGIBILITY,
    build_coverage_report,
    evaluate_destination_coverage,
    render_markdown_report,
)


def _sample_bucharest_elements() -> list[dict]:
    return [
        {
            "type": "way",
            "id": 1001,
            "center": {"lat": 44.4396, "lon": 26.0963},
            "tags": {
                "name": "Muzeul National de Arta al Romaniei",
                "name:en": "National Museum of Art of Romania",
                "tourism": "museum",
                "opening_hours": "We-Su 10:00-18:00",
                "website": "mnar.arts.ro",
                "charge": "24 EUR",
            },
        },
        {
            "type": "node",
            "id": 1002,
            "lat": 44.4275,
            "lon": 26.0875,
            "tags": {
                "name": "Palace of the Parliament",
                "historic": "palace",
                "fee": "yes",
            },
        },
        {
            "type": "way",
            "id": 1003,
            "center": {"lat": 44.4712, "lon": 26.0826},
            "tags": {
                "name": "King Mihai I Park",
                "leisure": "park",
                "fee": "no",
            },
        },
        # Exact duplicate of OSM node 1002
        {
            "type": "node",
            "id": 1002,
            "lat": 44.4275,
            "lon": 26.0875,
            "tags": {
                "name": "Palace of the Parliament",
                "historic": "palace",
            },
        },
        # Near-duplicate of National Museum of Art of Romania within ~25 meters
        {
            "type": "node",
            "id": 1099,
            "lat": 44.4397,
            "lon": 26.0964,
            "tags": {
                "name": "National Museum of Art of Romania",
                "tourism": "museum",
            },
        },
        # Missing name: must be rejected
        {
            "type": "node",
            "id": 1004,
            "lat": 44.4300,
            "lon": 26.1000,
            "tags": {"amenity": "cafe"},
        },
        # Out of bounds (Paris coordinates inside Bucharest query): must be rejected
        {
            "type": "node",
            "id": 1005,
            "lat": 48.8566,
            "lon": 2.3522,
            "tags": {"name": "Eiffel Tower", "tourism": "attraction"},
        },
        # Missing coordinates: must be rejected
        {
            "type": "node",
            "id": 1006,
            "tags": {"name": "Ghost Cafe", "amenity": "cafe"},
        },
    ]


def test_confirmed_catalog_has_all_35_destinations_with_valid_bounds() -> None:
    assert len(ALL_DESTINATIONS) == 35
    slugs = list_destination_slugs()
    assert len(set(slugs)) == 35
    assert {
        "bucharest",
        "mamaia",
        "poiana-brasov",
        "ibiza",
        "tenerife",
        "mykonos",
        "miami",
        "punta-cana",
    }.issubset(set(slugs))

    for dest in ALL_DESTINATIONS:
        assert dest.south < dest.north, f"Invalid lat bounds for {dest.slug}"
        assert dest.west < dest.east, f"Invalid lon bounds for {dest.slug}"
        assert dest.contains(dest.center_lat, dest.center_lon, tolerance_deg=0.1)


def test_overpass_query_uses_destination_bbox_and_center_output() -> None:
    bounds = get_destination_bounds("bucharest")
    query = build_overpass_query(bounds, timeout_seconds=45)
    assert "[out:json][timeout:45];" in query
    assert bounds.as_overpass_bbox() in query
    assert "out center tags;" in query


def test_tag_mapping_covers_voyage_categories() -> None:
    cases = [
        ({"tourism": "museum"}, "museum"),
        ({"historic": "castle"}, "landmark"),
        ({"leisure": "park"}, "park"),
        ({"amenity": "restaurant", "cuisine": "romanian"}, "restaurant"),
        ({"amenity": "cafe"}, "cafe"),
        ({"natural": "beach"}, "nature"),
        ({"sport": "skiing"}, "adventure"),
        ({"amenity": "theatre"}, "entertainment"),
        ({"amenity": "nightclub"}, "nightlife"),
        ({"shop": "souvenirs"}, "other"),
    ]
    for tags, expected in cases:
        category, interest_tags = map_osm_tags(tags)
        assert category == expected
        assert category in PRIMARY_CATEGORIES
        assert len(interest_tags) >= 1


def test_normalization_deduplicates_and_separates_provenance_from_estimates() -> None:
    bounds = get_destination_bounds("bucharest")
    result = normalize_elements(bounds, _sample_bucharest_elements())

    assert result.raw_count == 8
    assert len(result.usable_pois) == 3
    assert result.exact_duplicates_removed == 1
    assert result.near_duplicates_removed == 1
    assert result.rejected_counts["missing_name"] == 1
    assert result.rejected_counts["out_of_bounds"] == 1
    assert result.rejected_counts["missing_coordinates"] == 1

    by_key = {poi.source_key: poi for poi in result.usable_pois}

    museum = by_key["way/1001"]
    assert museum.category == "museum"
    assert museum.admission_cost_eur == 24.0
    assert museum.admission_fee_status == "known_amount"
    assert museum.opening_hours == "We-Su 10:00-18:00"
    assert museum.website == "https://mnar.arts.ro"
    assert museum.curated_estimates["visit_duration_minutes"]["basis"] == "category_default"
    assert museum.source == "openstreetmap_overpass"
    assert "OpenStreetMap" in museum.source_attribution

    palace = by_key["node/1002"]
    assert palace.admission_cost_eur is None
    assert palace.admission_fee_status == "paid_unknown_amount"
    assert palace.opening_hours is None

    park = by_key["way/1003"]
    assert park.admission_cost_eur == 0.0
    assert park.admission_fee_status == "free"
    assert park.opening_hours is None


def _sample_google_poi(
    source_id: str = "ChIJcarucubere123",
    name: str = "Caru cu Bere",
    *,
    price_level: int | None = 2,
    rating: float | None = 4.6,
    review_count: int | None = 32400,
) -> NormalizedPOI:
    return NormalizedPOI(
        destination_slug="bucharest",
        osm_type=None,
        osm_id=None,
        source_id=source_id,
        name=name,
        category="restaurant",
        interest_tags=["local_cuisine"],
        latitude=44.4321,
        longitude=26.0981,
        description="Historic Romanian restaurant.",
        admission_cost_eur=None,
        admission_fee_status="unknown",
        opening_hours=None,
        website="https://carucubere.ro",
        visit_duration_minutes=75,
        indoor_outdoor="indoor",
        source="google_maps",
        source_attribution="Food and nightlife listings via Google Maps",
        source_imported_at="2026-12-03T12:00:00+00:00",
        source_tags={
            "google_categories": ["Romanian restaurant"],
            "raw_price": "RON 50-100",
            "search_phrases": ["local_cuisine", "best_restaurants"],
            "fallback_tags": [],
        },
        curated_estimates={"visit_duration_minutes": {"value": 75, "basis": "category_default"}},
        price_level=price_level,
        rating=rating,
        review_count=review_count,
        popularity_score=0.95,
        is_hidden_gem=False,
        google_maps_url="https://maps.google.com/?cid=123456",
    )


def test_reimporting_same_destination_preserves_counts_and_ids() -> None:
    bounds = get_destination_bounds("bucharest")
    first_norm = normalize_elements(bounds, _sample_bucharest_elements())
    second_norm = normalize_elements(bounds, _sample_bucharest_elements())
    google_poi = _sample_google_poi()

    store = InMemoryPOIStore()
    first_stats = store.upsert_destination_pois(
        bounds.slug,
        [*first_norm.usable_pois, google_poi],
    )
    ids_after_first = {
        (row["source"], row["source_id"]): row["id"]
        for row in store.rows_for_destination(bounds.slug)
    }

    second_stats = store.upsert_destination_pois(
        bounds.slug,
        [*second_norm.usable_pois, google_poi],
    )
    ids_after_second = {
        (row["source"], row["source_id"]): row["id"]
        for row in store.rows_for_destination(bounds.slug)
    }

    assert first_stats.inserted == 4
    assert first_stats.updated == 0
    assert first_stats.total_after_upsert == 4
    assert second_stats.inserted == 0
    assert second_stats.updated == 4
    assert second_stats.total_after_upsert == first_stats.total_after_upsert
    assert ids_after_second == ids_after_first

    # Re-importing a subset updates matching rows in place and never deletes omitted rows.
    partial_stats = store.upsert_destination_pois(bounds.slug, [google_poi])
    assert partial_stats.inserted == 0
    assert partial_stats.updated == 1
    assert partial_stats.total_after_upsert == 4


def test_normalized_poi_enforces_source_identity_rules_and_keeps_unknowns_empty() -> None:
    google_poi = _sample_google_poi(price_level=None, rating=None, review_count=None)
    assert google_poi.osm_type is None
    assert google_poi.osm_id is None
    assert google_poi.source_id == "ChIJcarucubere123"

    sql_params = _poi_to_sql_params(google_poi, destination_id="dest-uuid-1")
    assert sql_params["destination_id"] == "dest-uuid-1"
    assert sql_params["source_id"] == "ChIJcarucubere123"
    assert sql_params["osm_type"] is None
    assert sql_params["osm_id"] is None
    assert sql_params["price_level"] is None
    assert sql_params["rating"] is None
    assert sql_params["review_count"] is None
    assert sql_params["opening_hours"] is None
    assert json.loads(sql_params["source_tags"])["google_categories"] == ["Romanian restaurant"]
    assert "on conflict (destination_slug, source, source_id)" in UPSERT_POI_SQL.lower()
    assert (
        _normalize_psycopg_url("postgresql+psycopg://user:pw@host:5432/db")
        == "postgresql://user:pw@host:5432/db"
    )

    with pytest.raises(ValueError, match="OpenStreetMap POIs require both osm_type and osm_id"):
        NormalizedPOI(
            destination_slug="bucharest",
            osm_type=None,
            osm_id=None,
            source_id="way/999",
            name="Broken Sight",
            category="landmark",
            interest_tags=[],
            latitude=44.43,
            longitude=26.10,
            description=None,
            admission_cost_eur=None,
            admission_fee_status="unknown",
            opening_hours=None,
            website=None,
            visit_duration_minutes=45,
            indoor_outdoor="outdoor",
            source="openstreetmap_overpass",
            source_attribution="Data © OpenStreetMap contributors (ODbL)",
            source_imported_at="2026-12-03T12:00:00+00:00",
            source_tags={},
            curated_estimates={},
        )


def test_eligibility_requires_at_least_30_usable_pois() -> None:
    categories = ["museum", "landmark", "park", "restaurant", "cafe"]
    under_threshold = [
        {"name": f"Place {i}", "category": categories[i % len(categories)]}
        for i in range(MIN_USABLE_POIS_FOR_ELIGIBILITY - 1)
    ]
    at_threshold = [
        {"name": f"Place {i}", "category": categories[i % len(categories)]}
        for i in range(MIN_USABLE_POIS_FOR_ELIGIBILITY)
    ]

    ineligible = evaluate_destination_coverage(
        "bled", "Bled", "Slovenia", "nature_adventure", under_threshold
    )
    eligible = evaluate_destination_coverage(
        "bled", "Bled", "Slovenia", "nature_adventure", at_threshold
    )

    assert ineligible["eligible_for_full_planning"] is False
    assert eligible["eligible_for_full_planning"] is True


def test_coverage_report_covers_all_35_destinations_and_demo_checks(tmp_path: Path) -> None:
    report = build_coverage_report(normalized_dir=tmp_path)
    assert report["summary"]["total_destinations"] == 35
    assert report["summary"]["demo_destinations_count"] >= 3

    markdown = render_markdown_report(report)
    assert "Bucharest" in markdown
    assert "Paris" in markdown
    assert "Rome" in markdown
    assert "OpenStreetMap" in markdown


def test_coverage_report_merges_existing_entries_when_normalized_file_missing(
    tmp_path: Path,
) -> None:
    normalized_dir = tmp_path / "normalized"
    normalized_dir.mkdir()
    (normalized_dir / "ibiza.json").write_text(
        json.dumps(
            {
                "destination_slug": "ibiza",
                "raw_count": 35,
                "pois": [
                    {"name": f"Ibiza Spot {i}", "category": ["landmark", "nature", "cafe"][i % 3]}
                    for i in range(32)
                ],
            }
        ),
        encoding="utf-8",
    )

    existing_report = tmp_path / "existing_report.json"
    existing_report.write_text(
        json.dumps(
            {
                "destinations": [
                    {
                        "destination_slug": "paris",
                        "destination_name": "Paris",
                        "country": "France",
                        "primary_category": "city_break_cultural",
                        "raw_count": 100,
                        "usable_poi_count": 90,
                        "distinct_category_count": 5,
                        "eligible_for_full_planning": True,
                        "category_counts": {c: 0 for c in PRIMARY_CATEGORIES},
                        "duplicates_removed": {"exact": 0, "near": 0},
                        "rejected_counts": {},
                        "completeness": {
                            "with_opening_hours": 10,
                            "with_website": 10,
                            "with_description": 5,
                            "with_known_admission_cost": 2,
                        },
                        "sample_pois": ["Louvre"],
                        "manual_verification": {
                            "is_demo_destination": True,
                            "status": "verified",
                            "notes": "Verified",
                        },
                        "last_imported_at": "2026-12-01T00:00:00+00:00",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    report = build_coverage_report(
        normalized_dir=normalized_dir,
        existing_report_path=existing_report,
    )
    by_slug = {row["destination_slug"]: row for row in report["destinations"]}
    assert by_slug["paris"]["usable_poi_count"] == 90
    assert by_slug["ibiza"]["usable_poi_count"] == 32
    assert by_slug["ibiza"]["eligible_for_full_planning"] is True
    assert report["summary"]["imported_destinations"] == 2


def test_published_coverage_report_covers_all_35_eligible_destinations() -> None:
    report_path = REPO_ROOT / "data" / "validation" / "poi_coverage_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["summary"]["total_destinations"] == 35
    assert report["summary"]["imported_destinations"] == 35
    assert report["summary"]["eligible_destinations"] == 35
    assert [row["destination_slug"] for row in report["destinations"]] == list_destination_slugs()
