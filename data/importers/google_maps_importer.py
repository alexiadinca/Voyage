"""Google Maps food and nightlife importer for Voyage (VOY-137).

Generates per-destination query files for gosom/google-maps-scraper, documents the
offline Docker command, and parses saved JSON Lines output into filtered, deduplicated
restaurant, cafe, and nightlife candidates.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shlex
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from data.importers.destination_bounds import (
    ALL_DESTINATIONS,
    DestinationBounds,
    get_destination_bounds,
)
from data.normalization.poi_normalizer import (
    CURATED_DURATION_MINUTES,
    CURATED_INDOOR_OUTDOOR,
    NormalizedPOI,
)

LOGGER = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUERIES_DIR = Path(__file__).resolve().parent / "queries"
DEFAULT_GMAPS_RAW_DIR = Path(__file__).resolve().parent / "raw" / "gmaps"
DEFAULT_SEED_DESTINATIONS_PATH = REPO_ROOT / "data" / "seed" / "destinations_v1.json"

GOOGLE_MAPS_SOURCE = "google_maps"
GOOGLE_MAPS_ATTRIBUTION = "Food and nightlife listings via Google Maps"

MIN_RATING = 4.0
MIN_REVIEWS_DEFAULT = 50
MIN_REVIEWS_SMALL_DESTINATIONS = 20
SMALL_DESTINATION_TYPES: frozenset[str] = frozenset({"mountain_ski", "nature_adventure"})

# Fixed FX rates to EUR used for numeric Google Maps price ranges (set 2026-12-03).
FX_TO_EUR: dict[str, float] = {
    "EUR": 1.0,
    "USD": 0.92,
    "GBP": 1.19,
    "RON": 0.20,
    "HUF": 0.0025,
    "CZK": 0.040,
    "CHF": 1.06,
    "TRY": 0.027,
    "JPY": 0.0061,
    "MAD": 0.093,
    "AED": 0.25,
    "DOP": 0.015,
    "BGN": 0.5113,
    "NOK": 0.086,
}

COUNTRY_DEFAULT_CURRENCY: dict[str, str] = {
    "Austria": "EUR",
    "Bulgaria": "BGN",
    "Czechia": "CZK",
    "Dominican Republic": "DOP",
    "France": "EUR",
    "Greece": "EUR",
    "Hungary": "HUF",
    "Italy": "EUR",
    "Japan": "JPY",
    "Morocco": "MAD",
    "Netherlands": "EUR",
    "Norway": "NOK",
    "Portugal": "EUR",
    "Romania": "RON",
    "Slovenia": "EUR",
    "Spain": "EUR",
    "Switzerland": "CHF",
    "Türkiye": "TRY",
    "United Arab Emirates": "AED",
    "United States": "USD",
}

# Ordered longest/most-specific token first so multi-char codes match before single symbols.
_CURRENCY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bRD\$|\bDOP\b", re.I), "DOP"),
    (re.compile(r"\bUS\$|\bUSD\b", re.I), "USD"),
    (re.compile(r"\bEUR\b|€", re.I), "EUR"),
    (re.compile(r"\bRON\b|\blei\b|\bleu\b", re.I), "RON"),
    (re.compile(r"\bHUF\b|\bFt\b", re.I), "HUF"),
    (re.compile(r"\bCZK\b|Kč|\bKc\b", re.I), "CZK"),
    (re.compile(r"\bCHF\b|\bFr\.", re.I), "CHF"),
    (re.compile(r"\bTRY\b|₺|\bTL\b", re.I), "TRY"),
    (re.compile(r"\bJPY\b|[¥￥]", re.I), "JPY"),
    (re.compile(r"\bMAD\b|\bDH\b", re.I), "MAD"),
    (re.compile(r"\bAED\b|د\.إ", re.I), "AED"),
    (re.compile(r"\bBGN\b|лв\.?", re.I), "BGN"),
    (re.compile(r"\bNOK\b|\bkr\b", re.I), "NOK"),
    (re.compile(r"\bGBP\b|£", re.I), "GBP"),
    (re.compile(r"\$"), "USD"),
)

_SYMBOL_PRICE_RE = re.compile(r"^[\s]*([€$£¥￥₺])\1{0,5}[\s]*$")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


@dataclass(frozen=True, slots=True)
class SearchPhrase:
    """Single stratified search phrase fed into gosom/google-maps-scraper."""

    key: str
    phrase: str
    bucket: str
    tag: str | None


SEARCH_PHRASES: tuple[SearchPhrase, ...] = (
    SearchPhrase(
        "local_cuisine",
        "traditional restaurants in {place}",
        "restaurant",
        "local_cuisine",
    ),
    SearchPhrase("street_food", "street food in {place}", "restaurant", "street_food"),
    SearchPhrase("fine_dining", "fine dining restaurants in {place}", "restaurant", "fine_dining"),
    SearchPhrase("vegan", "vegan restaurants in {place}", "restaurant", "vegan_vegetarian"),
    SearchPhrase("seafood", "seafood restaurants in {place}", "restaurant", "seafood"),
    SearchPhrase("brunch", "brunch in {place}", "restaurant", "brunch"),
    SearchPhrase("cheap_eats", "cheap eats in {place}", "restaurant", None),
    SearchPhrase("best_restaurants", "best restaurants in {place}", "restaurant", None),
    SearchPhrase("specialty_coffee", "specialty coffee in {place}", "cafe", "specialty_coffee"),
    SearchPhrase("bakery", "bakeries and pastry shops in {place}", "cafe", "bakery_dessert"),
    SearchPhrase("best_cafes", "best cafes in {place}", "cafe", None),
    SearchPhrase("cocktail_bars", "cocktail bars in {place}", "nightlife", "cocktail_bars"),
    SearchPhrase("wine_bars", "wine bars in {place}", "nightlife", "wine_bars"),
    SearchPhrase("craft_beer", "craft beer bars in {place}", "nightlife", "craft_beer"),
    SearchPhrase("live_music", "live music venues in {place}", "nightlife", "live_music"),
    SearchPhrase(
        "electronic",
        "techno and electronic music clubs in {place}",
        "nightlife",
        "electronic_clubs",
    ),
    SearchPhrase("nightclubs", "nightclubs in {place}", "nightlife", "mainstream_clubs"),
    SearchPhrase("rooftop", "rooftop bars in {place}", "nightlife", "rooftop_views"),
)

SEARCH_PHRASE_TAGS: dict[str, str | None] = {p.key: p.tag for p in SEARCH_PHRASES}

BUCKET_CATEGORY_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "restaurant",
        (
            "restaurant",
            "bistro",
            "brasserie",
            "trattoria",
            "osteria",
            "taverna",
            "pizzeria",
            "steak house",
            "diner",
            "grill",
            "tapas",
            "sushi",
            "oyster",
            "gastropub",
            "food court",
            "eatery",
            "kebab",
            "snack",
        ),
    ),
    (
        "cafe",
        (
            "cafe",
            "café",
            "coffee",
            "espresso",
            "tea house",
            "bakery",
            "pastry",
            "patisserie",
            "dessert",
            "ice cream",
            "chocolate",
            "juice",
            "smoothie",
        ),
    ),
    (
        "nightlife",
        (
            "bar",
            "pub",
            "night club",
            "nightclub",
            "dance club",
            "disco",
            "jazz club",
            "lounge",
            "brewery",
            "brewpub",
            "beer",
            "live music",
            "karaoke",
            "cocktail",
            "wine",
        ),
    ),
)

_COMPILED_BUCKET_PATTERNS: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (
        bucket,
        tuple(re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.I) for word in words),
    )
    for bucket, words in BUCKET_CATEGORY_WORDS
)

_WEEKDAY_ORDER: tuple[tuple[str, str], ...] = (
    ("monday", "Mo"),
    ("tuesday", "Tu"),
    ("wednesday", "We"),
    ("thursday", "Th"),
    ("friday", "Fr"),
    ("saturday", "Sa"),
    ("sunday", "Su"),
)
_WEEKDAY_TO_OSM: dict[str, str] = {
    **dict(_WEEKDAY_ORDER),
    "mon": "Mo",
    "tue": "Tu",
    "tues": "Tu",
    "wed": "We",
    "thu": "Th",
    "thur": "Th",
    "thurs": "Th",
    "fri": "Fr",
    "sat": "Sa",
    "sun": "Su",
    "mo": "Mo",
    "tu": "Tu",
    "we": "We",
    "th": "Th",
    "fr": "Fr",
    "sa": "Sa",
    "su": "Su",
}

_TIME_RANGE_RE = re.compile(
    r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*[–—\-to]+\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$",
    re.I,
)
_ADULT_VENUE_RE = re.compile(
    r"\b(?:strip\s*club|stripclub|gentlem[ae]n'?s\s+club|adult\s+entertainment|lap\s+dance)\b",
    re.I,
)


@dataclass(slots=True)
class GoogleMapsCandidate:
    """Filtered, deduplicated Google Maps place ready for tagging and quota selection."""

    poi: NormalizedPOI
    bucket: str
    google_categories: list[str]
    raw_price: str | None
    search_phrases: list[str]
    thumbnail_url: str | None
    attributes: list[str]


@dataclass(slots=True)
class GoogleMapsBuildResult:
    """Output and drop counters from parsing a destination's Google Maps JSONL file."""

    destination_slug: str
    raw_line_count: int
    duplicates_merged: int
    candidates: list[GoogleMapsCandidate] = field(default_factory=list)
    dropped_counts: dict[str, int] = field(default_factory=dict)


def min_reviews_for_destination(bounds: DestinationBounds) -> int:
    """Return the minimum review count floor for a destination."""
    if bounds.primary_category in SMALL_DESTINATION_TYPES:
        return MIN_REVIEWS_SMALL_DESTINATIONS
    return MIN_REVIEWS_DEFAULT


def format_search_place(bounds: DestinationBounds) -> str:
    """Format the '{place}' substitution string as 'City, Country'."""
    return f"{bounds.name}, {bounds.country}"


def generate_query_lines(bounds: DestinationBounds) -> list[str]:
    """Generate the 18 search lines with '#!#{slug}|{phrase_key}' input_id tags."""
    place = format_search_place(bounds)
    return [
        f"{spec.phrase.format(place=place)} #!#{bounds.slug}|{spec.key}"
        for spec in SEARCH_PHRASES
    ]


def write_query_file(
    bounds: DestinationBounds,
    *,
    output_dir: Path = DEFAULT_QUERIES_DIR,
) -> Path:
    """Write a destination's 18-line query file for gosom/google-maps-scraper."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{bounds.slug}.txt"
    lines = generate_query_lines(bounds)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def build_docker_command(
    bounds: DestinationBounds,
    *,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
    raw_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    zoom: int = 13,
    depth: int = 3,
    concurrency: int = 2,
    fast_mode: bool = False,
    resume: bool = False,
) -> list[str]:
    """Build the offline docker run command for scraping one destination."""
    query_file = (queries_dir / f"{bounds.slug}.txt").resolve()
    out_dir = raw_dir.resolve()
    cmd = [
        "docker",
        "run",
        "--rm",
        "-v",
        "gmaps-playwright-cache:/opt",
        "-v",
        f"{query_file}:/queries.txt:ro",
        "-v",
        f"{out_dir}:/out",
        "gosom/google-maps-scraper",
        "-input",
        "/queries.txt",
        "-results",
        f"/out/{bounds.slug}.jsonl",
        "-json",
        "-lang",
        "en",
        "-geo",
        f"{bounds.center_lat},{bounds.center_lon}",
        "-zoom",
        str(zoom),
        "-depth",
        str(depth),
        "-c",
        str(concurrency),
        "-exit-on-inactivity",
        "3m",
    ]
    if fast_mode:
        cmd.append("-fast-mode")
    if resume:
        cmd.append("-resume")
    return cmd


@lru_cache(maxsize=2)
def load_daily_food_eur_map(
    seed_path: Path = DEFAULT_SEED_DESTINATIONS_PATH,
) -> dict[str, float]:
    """Read per-destination daily_food_eur from the seeded catalog file."""
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    entries = raw["destinations"] if isinstance(raw, dict) else raw
    result: dict[str, float] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        features = entry.get("features")
        if isinstance(slug, str) and isinstance(features, dict):
            daily_food = features.get("daily_food_eur")
            if isinstance(daily_food, (int, float)) and daily_food > 0:
                result[slug] = float(daily_food)
    return result


def classify_google_bucket(
    primary_category: str | None,
    other_categories: list[str] | None = None,
) -> str | None:
    """Assign restaurant, cafe, or nightlife from Google categories; return None to drop."""
    primary = (primary_category or "").strip()
    if primary:
        for bucket, patterns in _COMPILED_BUCKET_PATTERNS:
            if any(pattern.search(primary) for pattern in patterns):
                return bucket

    for cat in other_categories or ():
        cleaned = cat.strip()
        if not cleaned or cleaned.lower() == primary.lower():
            continue
        for bucket, patterns in _COMPILED_BUCKET_PATTERNS:
            if any(pattern.search(cleaned) for pattern in patterns):
                return bucket

    return None


def _parse_numeric_token(token: str) -> float | None:
    cleaned = token.strip()
    if not cleaned:
        return None
    # Treat comma or dot followed by exactly 3 digits as a thousands separator (e.g. 1,000).
    if re.match(r"^\d{1,3}(?:,\d{3})+$", cleaned):
        cleaned = cleaned.replace(",", "")
    elif re.match(r"^\d{1,3}(?:\.\d{3})+$", cleaned):
        cleaned = cleaned.replace(".", "")
    else:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _detect_currency(text: str, country: str | None = None) -> str | None:
    for pattern, code in _CURRENCY_PATTERNS:
        if pattern.search(text):
            return code
    if country and country in COUNTRY_DEFAULT_CURRENCY:
        return COUNTRY_DEFAULT_CURRENCY[country]
    return None


def parse_price_level(
    raw_price: Any,
    *,
    daily_food_eur: float,
    country: str | None = None,
) -> int | None:
    """Convert Google Maps price_range (symbols or numeric range) into level 1-4 or None."""
    if not isinstance(raw_price, str):
        return None
    text = " ".join(raw_price.replace("\u202f", " ").replace("\u00a0", " ").split()).strip()
    if not text:
        return None

    # 1. Numeric range or single bound (check before symbol counting because '€10-20' has '€').
    raw_numbers = _NUMBER_RE.findall(text)
    if raw_numbers:
        numbers = [val for tok in raw_numbers if (val := _parse_numeric_token(tok)) is not None]
        if not numbers or daily_food_eur <= 0:
            return None
        currency = _detect_currency(text, country=country)
        if currency is None or currency not in FX_TO_EUR:
            return None

        if len(numbers) >= 2:
            midpoint_local = (numbers[0] + numbers[1]) / 2.0
        elif "+" in text:
            midpoint_local = numbers[0] * 1.15
        else:
            midpoint_local = numbers[0]

        midpoint_eur = midpoint_local * FX_TO_EUR[currency]
        meal_ref_eur = 0.4 * daily_food_eur
        ratio = midpoint_eur / meal_ref_eur
        if ratio < 0.7:
            return 1
        if ratio < 1.4:
            return 2
        if ratio < 2.5:
            return 3
        return 4

    # 2. Repeated currency symbols such as '$$', '€€€'.
    symbol_match = _SYMBOL_PRICE_RE.match(text)
    if symbol_match:
        return min(4, len(text.strip()))

    return None


def _to_24h_hhmm(hour: int, minute: int, meridiem: str | None) -> str | None:
    if minute < 0 or minute > 59:
        return None
    if meridiem is not None:
        m = meridiem.lower()
        if hour < 1 or hour > 12:
            return None
        if m == "am":
            hour_24 = 0 if hour == 12 else hour
        else:
            hour_24 = 12 if hour == 12 else hour + 12
        return f"{hour_24:02d}:{minute:02d}"
    if hour == 24 and minute == 0:
        return "24:00"
    if 0 <= hour <= 23:
        return f"{hour:02d}:{minute:02d}"
    return None


def _parse_single_google_span(raw_span: str) -> str | None:
    cleaned = (
        raw_span.replace("\u202f", " ")
        .replace("\u00a0", " ")
        .replace("\u2009", " ")
        .strip()
    )
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower in {"closed", "off"}:
        return "off"
    if "24 hours" in lower or lower == "24/7":
        return "00:00-24:00"

    match = _TIME_RANGE_RE.match(cleaned)
    if not match:
        return None

    start_h = int(match.group(1))
    start_m = int(match.group(2) or "0")
    start_mer = match.group(3)
    end_h = int(match.group(4))
    end_m = int(match.group(5) or "0")
    end_mer = match.group(6)

    # Inherit meridiem for shorthand like "12–3 PM" or "9–11 AM".
    if start_mer is None and end_mer is not None:
        if end_mer.lower() == "pm" and start_h < end_h and start_h != 12:
            start_mer = "pm"
        elif end_mer.lower() == "pm" and start_h == 12:
            start_mer = "pm"
        elif end_mer.lower() == "pm" and start_h > end_h:
            start_mer = "am"
        else:
            start_mer = end_mer

    start_hhmm = _to_24h_hhmm(start_h, start_m, start_mer)
    end_hhmm = _to_24h_hhmm(end_h, end_m, end_mer)
    if start_hhmm is None or end_hhmm is None:
        return None
    if end_hhmm == "00:00" and start_hhmm != "00:00":
        end_hhmm = "24:00"
    return f"{start_hhmm}-{end_hhmm}"


def _normalize_day_hours(raw_entries: Any) -> str | None:
    if isinstance(raw_entries, str):
        parts = [part.strip() for part in raw_entries.split(",") if part.strip()]
    elif isinstance(raw_entries, list):
        parts = []
        for entry in raw_entries:
            if isinstance(entry, str):
                parts.extend(part.strip() for part in entry.split(",") if part.strip())
    else:
        return None

    if not parts:
        return None

    normalized_spans: list[str] = []
    for part in parts:
        span = _parse_single_google_span(part)
        if span is None:
            return None
        if span == "off":
            return "off"
        if span not in normalized_spans:
            normalized_spans.append(span)

    return ",".join(normalized_spans) if normalized_spans else None


def convert_google_open_hours_to_osm(open_hours: Any) -> str | None:
    """Convert Google Maps open_hours structure into the OSM subset parsed by the scheduler."""
    if not open_hours:
        return None

    by_osm_day: dict[str, str] = {}
    if isinstance(open_hours, dict):
        for raw_day, raw_spans in open_hours.items():
            osm_day = _WEEKDAY_TO_OSM.get(str(raw_day).strip().lower())
            if osm_day is None:
                continue
            normalized = _normalize_day_hours(raw_spans)
            if normalized is None:
                return None
            by_osm_day[osm_day] = normalized
    elif isinstance(open_hours, list):
        for entry in open_hours:
            if not isinstance(entry, str) or ":" not in entry:
                continue
            raw_day, raw_spans = entry.split(":", 1)
            osm_day = _WEEKDAY_TO_OSM.get(raw_day.strip().lower())
            if osm_day is None:
                continue
            normalized = _normalize_day_hours(raw_spans)
            if normalized is None:
                return None
            by_osm_day[osm_day] = normalized
    else:
        return None

    if not by_osm_day:
        return None

    ordered_days = [osm_day for _, osm_day in _WEEKDAY_ORDER if osm_day in by_osm_day]
    if len(ordered_days) == 7 and all(by_osm_day[day] == "00:00-24:00" for day in ordered_days):
        return "24/7"

    groups: list[tuple[list[str], str]] = []
    for _, osm_day in _WEEKDAY_ORDER:
        if osm_day not in by_osm_day:
            continue
        value = by_osm_day[osm_day]
        if groups and groups[-1][1] == value:
            groups[-1][0].append(osm_day)
        else:
            groups.append(([osm_day], value))

    rules: list[str] = []
    for days, value in groups:
        selector = days[0] if len(days) == 1 else f"{days[0]}-{days[-1]}"
        rules.append(f"{selector} {value}")
    return "; ".join(rules) if rules else None


def _clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned or None


def _extract_source_id(record: dict[str, Any]) -> str | None:
    for key in ("place_id", "cid"):
        raw = record.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
        if isinstance(raw, int) and raw > 0:
            return str(raw)
    return None


def _extract_phrase_key(record: dict[str, Any]) -> str | None:
    raw = record.get("input_id")
    if not isinstance(raw, str) or not raw.strip():
        return None
    cleaned = raw.strip()
    if "|" in cleaned:
        _, key = cleaned.split("|", 1)
        return key.strip() or None
    return cleaned


def _extract_categories(record: dict[str, Any]) -> tuple[str | None, list[str]]:
    primary = _clean_text(record.get("category"))
    raw_list = record.get("categories")
    others: list[str] = []
    seen: set[str] = set()
    if primary:
        seen.add(primary.lower())
    if isinstance(raw_list, list):
        for item in raw_list:
            cleaned = _clean_text(item)
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                others.append(cleaned)
    if primary is None and others:
        primary = others.pop(0)
    return primary, others


def _extract_coordinates(record: dict[str, Any]) -> tuple[float, float] | None:
    lat = record.get("latitude")
    if lat is None:
        lat = record.get("lat")
    lon = record.get("longitude")
    if lon is None:
        lon = record.get("long")
    if lon is None:
        lon = record.get("lng")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return None
    lat_f = float(lat)
    lon_f = float(lon)
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None
    return round(lat_f, 6), round(lon_f, 6)


def _is_excluded_adult_venue(
    name: str,
    categories: list[str],
    description: str | None,
) -> bool:
    texts = [name, *categories]
    if description:
        texts.append(description)
    return any(_ADULT_VENUE_RE.search(text) for text in texts)


def _is_closed(record: dict[str, Any]) -> bool:
    if record.get("permanently_closed") is True or record.get("temporarily_closed") is True:
        return True
    for key in ("status", "business_status"):
        val = _clean_text(record.get(key))
        if val:
            lower = val.lower()
            if "permanently closed" in lower or "temporarily closed" in lower:
                return True
    return False


def _extract_thumbnail(record: dict[str, Any]) -> str | None:
    thumb = _clean_text(record.get("thumbnail"))
    if thumb and thumb.startswith(("http://", "https://")):
        return thumb
    images = record.get("images")
    if isinstance(images, list):
        for item in images:
            if isinstance(item, str) and item.startswith(("http://", "https://")):
                return item.strip()
            if isinstance(item, dict):
                url = _clean_text(item.get("image") or item.get("url"))
                if url and url.startswith(("http://", "https://")):
                    return url
    return None


def _extract_attributes(record: dict[str, Any]) -> list[str]:
    about = record.get("about")
    attrs: list[str] = []
    seen: set[str] = set()

    def add(label: str) -> None:
        cleaned = _clean_text(label)
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            attrs.append(cleaned)

    if isinstance(about, list):
        for group in about:
            if not isinstance(group, dict):
                continue
            for option in group.get("options", []):
                if isinstance(option, dict) and option.get("enabled") is True:
                    name = option.get("name")
                    if isinstance(name, str):
                        add(name)
    elif isinstance(about, dict):
        for values in about.values():
            if isinstance(values, list):
                for val in values:
                    if isinstance(val, str):
                        add(val)
    return attrs


def _normalize_website(raw: Any) -> str | None:
    cleaned = _clean_text(raw)
    if not cleaned:
        return None
    if cleaned.startswith(("http://", "https://")):
        return cleaned
    if "." in cleaned and " " not in cleaned:
        return f"https://{cleaned}"
    return None


def _merge_records(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    # Prefer the richer non-empty values and highest review count.
    for key in (
        "title",
        "name",
        "category",
        "price_range",
        "open_hours",
        "description",
        "web_site",
        "website",
        "link",
        "thumbnail",
        "images",
        "about",
    ):
        if not merged.get(key) and incoming.get(key):
            merged[key] = incoming[key]

    if _is_closed(incoming):
        merged["status"] = incoming.get("status") or merged.get("status")
        if incoming.get("permanently_closed") is True:
            merged["permanently_closed"] = True
        if incoming.get("temporarily_closed") is True:
            merged["temporarily_closed"] = True

    base_primary, base_others = _extract_categories(base)
    inc_primary, inc_others = _extract_categories(incoming)
    combined_cats: list[str] = []
    seen: set[str] = set()
    for cat in [base_primary, *base_others, inc_primary, *inc_others]:
        if cat and cat.lower() not in seen:
            seen.add(cat.lower())
            combined_cats.append(cat)
    if combined_cats:
        merged["category"] = combined_cats[0]
        merged["categories"] = combined_cats

    base_reviews = merged.get("review_count")
    inc_reviews = incoming.get("review_count")
    if isinstance(inc_reviews, (int, float)) and (
        not isinstance(base_reviews, (int, float)) or inc_reviews > base_reviews
    ):
        merged["review_count"] = int(inc_reviews)
        if isinstance(incoming.get("review_rating"), (int, float)):
            merged["review_rating"] = float(incoming["review_rating"])

    return merged


def parse_google_maps_records(
    bounds: DestinationBounds,
    records: list[dict[str, Any]],
    *,
    daily_food_eur: float | None = None,
    imported_at: str | None = None,
) -> GoogleMapsBuildResult:
    """Filter, deduplicate, bucket, and normalize Google Maps scraper records."""
    timestamp = imported_at or datetime.now(UTC).isoformat()
    resolved_daily_food = (
        daily_food_eur
        if daily_food_eur is not None
        else load_daily_food_eur_map().get(bounds.slug, 40.0)
    )
    review_floor = min_reviews_for_destination(bounds)

    dropped: dict[str, int] = {}

    def record_drop(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1

    # Step 1: Merge duplicates across search phrases by place_id (or cid).
    merged_by_id: dict[str, dict[str, Any]] = {}
    phrases_by_id: dict[str, set[str]] = {}
    duplicates_merged = 0

    for record in records:
        if not isinstance(record, dict):
            record_drop("invalid_record")
            continue
        source_id = _extract_source_id(record)
        if source_id is None:
            record_drop("missing_source_id")
            continue
        phrase_key = _extract_phrase_key(record)
        if source_id in merged_by_id:
            duplicates_merged += 1
            merged_by_id[source_id] = _merge_records(merged_by_id[source_id], record)
        else:
            merged_by_id[source_id] = dict(record)
            phrases_by_id[source_id] = set()
        if phrase_key:
            phrases_by_id[source_id].add(phrase_key)

    # Step 2: Apply floor, bucket assignment, price level, and opening hours rules.
    candidates: list[GoogleMapsCandidate] = []
    for source_id in sorted(merged_by_id):
        record = merged_by_id[source_id]
        name = _clean_text(record.get("title") or record.get("name"))
        if not name or len(name) < 2:
            record_drop("missing_name")
            continue

        coords = _extract_coordinates(record)
        if coords is None:
            record_drop("missing_coordinates")
            continue
        lat, lon = coords
        if not bounds.contains(lat, lon):
            record_drop("out_of_bounds")
            continue

        if _is_closed(record):
            record_drop("closed")
            continue

        raw_rating = record.get("review_rating")
        if raw_rating is None:
            raw_rating = record.get("rating")
        if not isinstance(raw_rating, (int, float)) or float(raw_rating) < MIN_RATING:
            record_drop("low_rating")
            continue
        rating = round(float(raw_rating), 1)

        raw_reviews = record.get("review_count")
        if raw_reviews is None:
            raw_reviews = record.get("reviews")
        if not isinstance(raw_reviews, (int, float)) or int(raw_reviews) < review_floor:
            record_drop("low_reviews")
            continue
        review_count = int(raw_reviews)

        primary_cat, other_cats = _extract_categories(record)
        all_categories = [c for c in [primary_cat, *other_cats] if c]
        description = _clean_text(record.get("description"))
        if _is_excluded_adult_venue(name, all_categories, description):
            record_drop("excluded_adult_venue")
            continue

        bucket = classify_google_bucket(primary_cat, other_cats)
        if bucket is None:
            record_drop("no_matching_bucket")
            continue

        raw_price = _clean_text(record.get("price_range"))
        price_level = parse_price_level(
            raw_price,
            daily_food_eur=resolved_daily_food,
            country=bounds.country,
        )
        opening_hours = convert_google_open_hours_to_osm(record.get("open_hours"))
        website = _normalize_website(record.get("web_site") or record.get("website"))
        google_maps_url = _clean_text(record.get("link"))
        thumbnail_url = _extract_thumbnail(record)
        attributes = _extract_attributes(record)
        phrase_keys = sorted(phrases_by_id[source_id])

        duration_minutes = CURATED_DURATION_MINUTES[bucket]
        indoor_outdoor = CURATED_INDOOR_OUTDOOR[bucket]
        curated_estimates: dict[str, Any] = {
            "visit_duration_minutes": {
                "value": duration_minutes,
                "basis": "category_default",
            },
            "indoor_outdoor": {
                "value": indoor_outdoor,
                "basis": "category_default",
            },
        }
        source_tags: dict[str, Any] = {
            "google_categories": all_categories,
            "raw_price": raw_price,
            "search_phrases": phrase_keys,
            "thumbnail": thumbnail_url,
            "attributes": attributes,
            "fallback_tags": [],
        }

        poi = NormalizedPOI(
            destination_slug=bounds.slug,
            osm_type=None,
            osm_id=None,
            source_id=source_id,
            name=name,
            category=bucket,
            interest_tags=[],
            latitude=lat,
            longitude=lon,
            description=description,
            admission_cost_eur=None,
            admission_fee_status="unknown",
            opening_hours=opening_hours,
            website=website,
            visit_duration_minutes=duration_minutes,
            indoor_outdoor=indoor_outdoor,
            source=GOOGLE_MAPS_SOURCE,
            source_attribution=GOOGLE_MAPS_ATTRIBUTION,
            source_imported_at=timestamp,
            source_tags=source_tags,
            curated_estimates=curated_estimates,
            verification_status="auto_validated",
            price_level=price_level,
            rating=rating,
            review_count=review_count,
            google_maps_url=google_maps_url,
        )
        candidates.append(
            GoogleMapsCandidate(
                poi=poi,
                bucket=bucket,
                google_categories=all_categories,
                raw_price=raw_price,
                search_phrases=phrase_keys,
                thumbnail_url=thumbnail_url,
                attributes=attributes,
            )
        )

    return GoogleMapsBuildResult(
        destination_slug=bounds.slug,
        raw_line_count=len(records),
        duplicates_merged=duplicates_merged,
        candidates=candidates,
        dropped_counts=dropped,
    )


def load_jsonl_file(jsonl_path: Path) -> list[dict[str, Any]]:
    """Read JSON Lines or JSON arrays written by gosom/google-maps-scraper."""
    records: list[dict[str, Any]] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            records.append(parsed)
        elif isinstance(parsed, list):
            records.extend(item for item in parsed if isinstance(item, dict))
    return records


def parse_google_maps_file(
    bounds: DestinationBounds,
    jsonl_path: Path,
    *,
    daily_food_eur: float | None = None,
) -> GoogleMapsBuildResult:
    """Parse a destination's saved JSONL scraper output into candidates."""
    records = load_jsonl_file(jsonl_path)
    return parse_google_maps_records(
        bounds,
        records,
        daily_food_eur=daily_food_eur,
    )


def main() -> None:
    """CLI entrypoint for generating query files, printing Docker commands, or parsing JSONL."""
    parser = argparse.ArgumentParser(
        description="Prepare queries and parse Google Maps scraper output (VOY-137)."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", help="Single destination slug (e.g. bucharest).")
    group.add_argument("--all", action="store_true", help="Run for all 35 destinations.")
    parser.add_argument("--queries-dir", type=Path, default=DEFAULT_QUERIES_DIR)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_GMAPS_RAW_DIR)
    parser.add_argument("--write-queries", action="store_true", help="Write query .txt files.")
    parser.add_argument(
        "--print-docker-cmd",
        action="store_true",
        help="Print the docker run command without executing it.",
    )
    parser.add_argument("--parse", action="store_true", help="Parse cached .jsonl output.")
    parser.add_argument("--fast-mode", action="store_true", help="Include -fast-mode in command.")
    parser.add_argument("--resume", action="store_true", help="Include -resume in command.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    targets = list(ALL_DESTINATIONS) if args.all else [get_destination_bounds(args.destination)]

    for bounds in targets:
        if args.write_queries:
            path = write_query_file(bounds, output_dir=args.queries_dir)
            LOGGER.info("Wrote 18 queries for %s -> %s", bounds.slug, path)
        if args.print_docker_cmd:
            cmd = build_docker_command(
                bounds,
                queries_dir=args.queries_dir,
                raw_dir=args.raw_dir,
                fast_mode=args.fast_mode,
                resume=args.resume,
            )
            print(shlex.join(cmd))
        if args.parse:
            jsonl_path = args.raw_dir / f"{bounds.slug}.jsonl"
            if not jsonl_path.exists():
                LOGGER.warning("Missing Google Maps JSONL for %s at %s", bounds.slug, jsonl_path)
                continue
            result = parse_google_maps_file(bounds, jsonl_path)
            LOGGER.info(
                "Parsed %s: %s candidates (raw=%s, merged_dups=%s, dropped=%s)",
                bounds.slug,
                len(result.candidates),
                result.raw_line_count,
                result.duplicates_merged,
                result.dropped_counts,
            )


if __name__ == "__main__":
    main()
