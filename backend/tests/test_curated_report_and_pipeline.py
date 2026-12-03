"""Offline tests for VOY-66 curated reporting, catalog cross-checks, and pipeline wiring."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.importers.destination_bounds import get_destination_bounds  # noqa: E402
from data.importers.run_pipeline import process_destination_from_cache  # noqa: E402
from data.validation.coverage_report import (  # noqa: E402
    build_coverage_report,
    evaluate_destination_coverage,
    render_markdown_report,
    write_coverage_reports,
)


def test_evaluate_destination_coverage_reports_buckets_price_tags_and_catalog_warnings() -> None:
    pois: list[dict] = []
    # 20 sights (short of 85), 5 hidden gems
    for i in range(20):
        pois.append(
            {
                "name": f"Sight {i}",
                "category": "museum" if i < 10 else "landmark",
                "interest_tags": ["history", "art_galleries"] if i < 5 else ["history"],
                "is_hidden_gem": i >= 15,
                "image_url": "https://example.org/img.webp" if i < 18 else None,
                "opening_hours": "Mo-Su 09:00-18:00" if i < 12 else None,
            }
        )
    # 10 restaurants (short of 60 -> triggers gastronomy warning when score >= 0.80)
    for i in range(10):
        pois.append(
            {
                "name": f"Rest {i}",
                "category": "restaurant",
                "interest_tags": ["local_cuisine"],
                "price_level": [1, 2, 2, 3, None][i % 5],
                "is_hidden_gem": i < 3,
                "image_url": "https://example.org/r.webp",
                "opening_hours": "Mo-Su 12:00-23:00",
            }
        )
    # 4 nightlife (short of 30 -> triggers nightlife warning when score >= 0.80)
    for i in range(4):
        pois.append(
            {
                "name": f"Bar {i}",
                "category": "nightlife",
                "interest_tags": ["cocktail_bars"],
                "price_level": 2,
                "is_hidden_gem": i == 0,
                "image_url": None,
                "opening_hours": None,
            }
        )

    entry = evaluate_destination_coverage(
        "barcelona",
        "Barcelona",
        "Spain",
        "city_break_cultural",
        pois,
        dropped_counts={"gmaps_low_rating": 14, "gmaps_closed": 3},
        catalog_scores={"gastronomy": 0.88, "nightlife": 0.88},
    )

    # 34 POIs across 4 categories -> still eligible even with short buckets.
    assert entry["usable_poi_count"] == 34
    assert entry["eligible_for_full_planning"] is True
    assert entry["buckets"]["sights"]["count"] == 20
    assert entry["buckets"]["sights"]["short"] is True
    assert entry["buckets"]["sights"]["hidden_gem_share"] == 0.25
    assert entry["buckets"]["restaurant"]["count"] == 10
    assert entry["buckets"]["nightlife"]["count"] == 4
    assert entry["buckets"]["cafe"]["count"] == 0

    # Price mix over 14 Google POIs: 12 priced (2 L1, 8 L2, 2 L3), 2 unpriced.
    assert entry["price_mix"]["priced_count"] == 12
    assert entry["price_mix"]["unpriced_count"] == 2
    assert entry["price_mix"]["level_1_count"] == 2
    assert entry["price_mix"]["level_2_count"] == 8
    assert entry["price_mix"]["level_3_or_4_count"] == 2

    # Tag coverage: history (20), art_galleries (5), local_cuisine (10), cocktail_bars (4) >= 3.
    assert entry["tag_counts"]["history"] == 20
    assert "history" not in entry["short_tags"]
    assert "local_cuisine" not in entry["short_tags"]
    assert "vegan_vegetarian" in entry["short_tags"]

    # Missing fields & dropped reasons
    assert entry["missing_fields"]["without_image"] == 6
    assert entry["missing_fields"]["without_opening_hours"] == 12
    assert entry["dropped_counts"] == {"gmaps_low_rating": 14, "gmaps_closed": 3}

    # Catalog cross-check flags both gastronomy and nightlife (<50% full with score >= 0.80).
    assert len(entry["catalog_warnings"]) == 2
    assert any("nightlife" in w for w in entry["catalog_warnings"])
    assert any("gastronomy" in w for w in entry["catalog_warnings"])


def test_end_to_end_offline_cache_pipeline_and_report_files(tmp_path: Path) -> None:
    osm_dir = tmp_path / "raw" / "osm"
    wd_dir = tmp_path / "raw" / "wikidata"
    gmaps_dir = tmp_path / "raw" / "gmaps"
    out_dir = tmp_path / "output"
    report_dir = tmp_path / "validation"
    osm_dir.mkdir(parents=True)
    wd_dir.mkdir(parents=True)
    gmaps_dir.mkdir(parents=True)

    (osm_dir / "bucharest.json").write_text(
        json.dumps(
            {
                "destination_slug": "bucharest",
                "source": "openstreetmap_overpass",
                "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
                "fetched_at": "2026-12-03T12:00:00+00:00",
                "elements": [
                    {
                        "type": "way",
                        "id": 1001,
                        "center": {"lat": 44.4396, "lon": 26.0963},
                        "tags": {
                            "name:en": "National Museum of Art of Romania",
                            "tourism": "museum",
                            "museum": "art",
                            "wikidata": "Q1260679",
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (wd_dir / "bucharest.json").write_text(
        json.dumps(
            {
                "destination_slug": "bucharest",
                "resolved_wikipedia_qids": {},
                "entities": {
                    "Q1260679": {
                        "sitelinks": {"enwiki": {"title": "MNAR"}, "rowiki": {"title": "MNAR"}},
                        "edition_count": 2,
                        "p31_ids": ["Q207694"],
                        "image_filename": "Royal_Palace.jpg",
                    }
                },
                "p31_labels": {"Q207694": "art museum"},
            }
        ),
        encoding="utf-8",
    )
    (gmaps_dir / "bucharest.jsonl").write_text(
        json.dumps(
            {
                "input_id": "bucharest|local_cuisine",
                "place_id": "ChIJcaru1",
                "title": "Caru cu Bere",
                "category": "Romanian restaurant",
                "categories": ["Romanian restaurant"],
                "latitude": 44.4321,
                "longitude": 26.0981,
                "review_rating": 4.6,
                "review_count": 5000,
                "price_range": "RON 50–100",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    bounds = get_destination_bounds("bucharest")
    selection, out_path, _ = process_destination_from_cache(
        bounds,
        osm_dir=osm_dir,
        wikidata_dir=wd_dir,
        gmaps_dir=gmaps_dir,
        output_dir=out_dir,
        skip_images=True,
    )
    assert out_path.exists()
    assert len(selection.picked_pois) == 2

    by_source = {p.source: p for p in selection.picked_pois}
    assert by_source["openstreetmap_overpass"].interest_tags == ["art_galleries"]
    assert by_source["google_maps"].interest_tags == ["local_cuisine"]

    report = build_coverage_report(normalized_dir=out_dir)
    json_path, md_path = write_coverage_reports(report, report_dir=report_dir)
    assert json_path.exists() and md_path.exists()

    md = render_markdown_report(report)
    assert "Bucket Fill, Price Mix & Completeness" in md
    assert "Catalog Cross-Check Warnings" in md
    assert "Bucharest" in md
