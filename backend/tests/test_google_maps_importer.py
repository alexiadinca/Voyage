"""Offline unit tests for the VOY-137 Google Maps food and nightlife importer."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.services.itinerary_scheduler import evaluate_opening_hours_for_date  # noqa: E402
from data.importers.destination_bounds import ALL_DESTINATIONS, get_destination_bounds  # noqa: E402
from data.importers.google_maps_importer import (  # noqa: E402
    build_docker_command,
    classify_google_bucket,
    convert_google_open_hours_to_osm,
    generate_query_lines,
    load_daily_food_eur_map,
    parse_google_maps_file,
    parse_google_maps_records,
    parse_price_level,
    write_query_file,
)


def test_query_generation_covers_all_35_destinations_with_18_lines(tmp_path: Path) -> None:
    daily_food = load_daily_food_eur_map()
    assert len(ALL_DESTINATIONS) == 35

    for bounds in ALL_DESTINATIONS:
        assert bounds.slug in daily_food and daily_food[bounds.slug] > 0
        lines = generate_query_lines(bounds)
        assert len(lines) == 18
        for line in lines:
            assert f"{bounds.name}, {bounds.country}" in line
            assert f"#!#{bounds.slug}|" in line

    lisbon = get_destination_bounds("lisbon")
    query_path = write_query_file(lisbon, output_dir=tmp_path)
    written_lines = query_path.read_text(encoding="utf-8").splitlines()
    assert len(written_lines) == 18
    assert written_lines[0] == "traditional restaurants in Lisbon, Portugal #!#lisbon|local_cuisine"

    cmd = build_docker_command(lisbon, queries_dir=tmp_path, raw_dir=tmp_path / "raw")
    assert "gosom/google-maps-scraper" in cmd
    assert "-json" in cmd
    assert "-lang" in cmd and cmd[cmd.index("-lang") + 1] == "en"
    assert "-geo" in cmd
    assert cmd[cmd.index("-geo") + 1] == f"{lisbon.center_lat},{lisbon.center_lon}"


@pytest.mark.parametrize(
    ("primary", "others", "expected"),
    [
        ("Wine bar", [], "nightlife"),
        ("Bar & grill", [], "restaurant"),
        ("Coffee shop", [], "cafe"),
        ("Hotel", [], None),
        ("Barber shop", [], None),
        ("Wine bar", ["Tapas restaurant"], "nightlife"),
        ("Event venue", ["Live music bar"], "nightlife"),
        ("Artisan bakery", ["Cafe"], "cafe"),
        ("Romanian restaurant", ["Bar"], "restaurant"),
        ("Café", [], "cafe"),
    ],
)
def test_bucket_classification_uses_whole_words_and_primary_category_first(
    primary: str,
    others: list[str],
    expected: str | None,
) -> None:
    assert classify_google_bucket(primary, others) == expected


@pytest.mark.parametrize(
    ("raw_price", "daily_food_eur", "country", "expected"),
    [
        # Paris daily_food_eur = 58.0 -> meal_ref = 23.2
        ("€10–20", 58.0, "France", 1),
        ("€20–30", 58.0, "France", 2),
        ("€40–60", 58.0, "France", 3),
        ("€70–100", 58.0, "France", 4),
        # Bucharest daily_food_eur = 28.0 -> meal_ref = 11.2
        ("RON 50–100", 28.0, "Romania", 2),
        ("€15", 28.0, "Romania", 2),
        # Currency symbols
        ("$", 58.0, "France", 1),
        ("$$", 58.0, "France", 2),
        ("€€€", 58.0, "France", 3),
        ("$$$$$", 58.0, "France", 4),
        # Japanese yen with comma separator (Tokyo daily_food_eur = 38.0 -> meal_ref = 15.2)
        ("¥1,000–2,000", 38.0, "Japan", 1),
        # Missing or empty stays None
        (None, 58.0, "France", None),
        ("", 58.0, "France", None),
        ("   ", 58.0, "France", None),
    ],
)
def test_parse_price_level(
    raw_price: str | None,
    daily_food_eur: float,
    country: str,
    expected: int | None,
) -> None:
    assert (
        parse_price_level(raw_price, daily_food_eur=daily_food_eur, country=country) == expected
    )


def test_convert_google_open_hours_to_osm_and_scheduler_compatibility() -> None:
    weekday_schedule = {
        "Monday": ["9 AM–5 PM"],
        "Tuesday": ["9 AM–5 PM"],
        "Wednesday": ["9 AM–5 PM"],
        "Thursday": ["9 AM–5 PM"],
        "Friday": ["9 AM–5 PM"],
        "Saturday": ["10 AM–2 PM"],
        "Sunday": ["Closed"],
    }
    osm_weekday = convert_google_open_hours_to_osm(weekday_schedule)
    assert osm_weekday == "Mo-Fr 09:00-17:00; Sa 10:00-14:00; Su off"
    status_mon, intervals_mon = evaluate_opening_hours_for_date(osm_weekday, date(2026, 12, 7))
    status_sun, intervals_sun = evaluate_opening_hours_for_date(osm_weekday, date(2026, 12, 13))
    assert status_mon == "known" and intervals_mon == [(540, 1020)]
    assert status_sun == "known" and intervals_sun == []

    split_shift = {
        day: ["12–3\u202fPM", "7–11\u202fPM"]
        for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    }
    osm_split = convert_google_open_hours_to_osm(split_shift)
    assert osm_split == "Mo-Su 12:00-15:00,19:00-23:00"
    status_split, intervals_split = evaluate_opening_hours_for_date(osm_split, date(2026, 12, 7))
    assert status_split == "known" and intervals_split == [(720, 900), (1140, 1380)]

    always_open = {
        day: ["Open 24 hours"]
        for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    }
    assert convert_google_open_hours_to_osm(always_open) == "24/7"

    overnight = {
        "Thursday": ["10 PM–4 AM"],
        "Friday": ["10 PM–4 AM"],
        "Saturday": ["10 PM–4 AM"],
    }
    assert convert_google_open_hours_to_osm(overnight) == "Th-Sa 22:00-04:00"

    midnight_close = {
        day: ["10\u202fam–12\u202fam"]
        for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    }
    osm_midnight = convert_google_open_hours_to_osm(midnight_close)
    assert osm_midnight == "Mo-Su 10:00-24:00"
    status_mid, intervals_mid = evaluate_opening_hours_for_date(osm_midnight, date(2026, 12, 7))
    assert status_mid == "known" and intervals_mid == [(600, 1440)]

    assert convert_google_open_hours_to_osm(None) is None
    assert convert_google_open_hours_to_osm({}) is None


def test_parse_google_maps_file_dedupes_applies_floor_and_preserves_nulls(
    tmp_path: Path,
) -> None:
    sample_records = [
        # Same place returned by three different searches
        {
            "input_id": "bucharest|local_cuisine",
            "place_id": "ChIJcarucubere1",
            "title": "Caru cu Bere",
            "category": "Romanian restaurant",
            "categories": ["Romanian restaurant", "Brewpub"],
            "latitude": 44.4321,
            "longitude": 26.0981,
            "review_rating": 4.6,
            "review_count": 32400,
            "price_range": "RON 50–100",
            "open_hours": {"Monday": ["9 AM–11 PM"], "Sunday": ["9 AM–11 PM"]},
            "web_site": "carucubere.ro",
            "link": "https://maps.google.com/?cid=101",
            "thumbnail": "https://lh5.googleusercontent.com/p/photo1",
            "status": "Open",
        },
        {
            "input_id": "bucharest|best_restaurants",
            "place_id": "ChIJcarucubere1",
            "title": "Caru cu Bere",
            "category": "Romanian restaurant",
            "categories": ["Romanian restaurant"],
            "latitude": 44.4321,
            "longitude": 26.0981,
            "review_rating": 4.6,
            "review_count": 32450,
        },
        {
            "input_id": "bucharest|cheap_eats",
            "place_id": "ChIJcarucubere1",
            "title": "Caru cu Bere",
            "category": "Romanian restaurant",
            "categories": ["Romanian restaurant"],
            "latitude": 44.4321,
            "longitude": 26.0981,
            "review_rating": 4.6,
            "review_count": 32400,
        },
        # Place without place_id (uses cid), missing price & opening hours -> kept with None
        {
            "input_id": "bucharest|wine_bars",
            "cid": "99887766",
            "title": "Cork Wine Bar",
            "category": "Wine bar",
            "categories": ["Wine bar"],
            "latitude": 44.4380,
            "longitude": 26.0990,
            "review_rating": 4.7,
            "review_count": 180,
            "price_range": "",
            "open_hours": None,
            "link": "https://maps.google.com/?cid=99887766",
        },
        # Below rating floor (3.9 < 4.0) -> dropped
        {
            "input_id": "bucharest|best_cafes",
            "place_id": "ChIJlowrating",
            "title": "Mediocre Coffee",
            "category": "Coffee shop",
            "latitude": 44.4340,
            "longitude": 26.0970,
            "review_rating": 3.9,
            "review_count": 300,
        },
        # Below review floor (45 < 50 in Bucharest) -> dropped
        {
            "input_id": "bucharest|best_cafes",
            "place_id": "ChIJlowreviews",
            "title": "Brand New Coffee",
            "category": "Coffee shop",
            "latitude": 44.4340,
            "longitude": 26.0970,
            "review_rating": 4.9,
            "review_count": 45,
        },
        # Permanently closed -> dropped
        {
            "input_id": "bucharest|cocktail_bars",
            "place_id": "ChIJclosed",
            "title": "Closed Cocktail Lounge",
            "category": "Cocktail bar",
            "latitude": 44.4340,
            "longitude": 26.0970,
            "review_rating": 4.8,
            "review_count": 400,
            "status": "Permanently closed",
        },
        # Outside destination box -> dropped
        {
            "input_id": "bucharest|best_restaurants",
            "place_id": "ChIJoutside",
            "title": "Brasov Bistro",
            "category": "Bistro",
            "latitude": 45.6427,
            "longitude": 25.5887,
            "review_rating": 4.8,
            "review_count": 900,
        },
        # Hotel -> dropped (no matching bucket)
        {
            "input_id": "bucharest|rooftop",
            "place_id": "ChIJhotel",
            "title": "Grand Hotel Bucharest",
            "category": "Hotel",
            "latitude": 44.4356,
            "longitude": 26.1025,
            "review_rating": 4.6,
            "review_count": 2100,
        },
    ]

    jsonl_path = tmp_path / "bucharest.jsonl"
    jsonl_path.write_text(
        "\n".join(json.dumps(rec) for rec in sample_records) + "\n",
        encoding="utf-8",
    )

    bucharest = get_destination_bounds("bucharest")
    result = parse_google_maps_file(bucharest, jsonl_path)

    assert result.raw_line_count == 9
    assert result.duplicates_merged == 2
    assert len(result.candidates) == 2
    assert result.dropped_counts == {
        "low_rating": 1,
        "low_reviews": 1,
        "closed": 1,
        "out_of_bounds": 1,
        "no_matching_bucket": 1,
    }

    by_id = {c.poi.source_id: c for c in result.candidates}
    caru = by_id["ChIJcarucubere1"]
    assert caru.bucket == "restaurant"
    assert caru.search_phrases == ["best_restaurants", "cheap_eats", "local_cuisine"]
    assert caru.poi.review_count == 32450
    assert caru.poi.price_level == 2
    assert caru.poi.rating == 4.6
    assert caru.poi.osm_type is None
    assert caru.poi.osm_id is None
    assert caru.poi.admission_cost_eur is None
    assert caru.poi.admission_fee_status == "unknown"
    assert caru.poi.website == "https://carucubere.ro"
    assert caru.poi.source_tags["search_phrases"] == [
        "best_restaurants",
        "cheap_eats",
        "local_cuisine",
    ]
    assert caru.poi.source_tags["raw_price"] == "RON 50–100"

    cork = by_id["99887766"]
    assert cork.bucket == "nightlife"
    assert cork.poi.price_level is None
    assert cork.poi.opening_hours is None
    assert cork.poi.osm_type is None
    assert cork.poi.osm_id is None


def test_small_mountain_destination_uses_20_review_floor() -> None:
    bansko = get_destination_bounds("bansko")
    records = [
        {
            "input_id": "bansko|local_cuisine",
            "place_id": "ChIJbansko25",
            "title": "Pirin Mehana",
            "category": "Bulgarian restaurant",
            "latitude": 41.8383,
            "longitude": 23.4885,
            "review_rating": 4.5,
            "review_count": 25,
        },
        {
            "input_id": "bansko|local_cuisine",
            "place_id": "ChIJbansko15",
            "title": "Tiny Hut",
            "category": "Bulgarian restaurant",
            "latitude": 41.8383,
            "longitude": 23.4885,
            "review_rating": 4.9,
            "review_count": 15,
        },
    ]

    result = parse_google_maps_records(bansko, records)
    assert [c.poi.source_id for c in result.candidates] == ["ChIJbansko25"]
    assert result.dropped_counts == {"low_reviews": 1}


def test_adult_venues_are_dropped_and_json_array_files_load(tmp_path: Path) -> None:
    bucharest = get_destination_bounds("bucharest")
    records = [
        {
            "input_id": "bucharest|nightclubs",
            "place_id": "ChIJstrip1",
            "title": "Lucky Love stripclub & nightclub",
            "category": "Night club",
            "latitude": 44.4321,
            "longitude": 26.0981,
            "review_rating": 4.4,
            "review_count": 200,
        },
        {
            "input_id": "bucharest|nightclubs",
            "place_id": "ChIJgent1",
            "title": "Sing Sing Gentleman's Club",
            "category": "Night club",
            "latitude": 44.4321,
            "longitude": 26.0981,
            "review_rating": 4.5,
            "review_count": 300,
        },
        {
            "input_id": "bucharest|nightclubs",
            "place_id": "ChIJclub1",
            "title": "Control Club",
            "category": "Night club",
            "latitude": 44.4360,
            "longitude": 26.0990,
            "review_rating": 4.6,
            "review_count": 4500,
        },
    ]
    json_array_path = tmp_path / "fast_array.jsonl"
    json_array_path.write_text(json.dumps(records), encoding="utf-8")

    result = parse_google_maps_file(bucharest, json_array_path)
    assert [c.poi.source_id for c in result.candidates] == ["ChIJclub1"]
    assert result.dropped_counts == {"excluded_adult_venue": 2}
