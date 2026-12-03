"""Normalize, validate, and deduplicate OpenStreetMap POIs (VOY-18 / VOY-64, VOY-65).

Strictly separates imported OpenStreetMap facts and provenance from Voyage curated
estimates. Unknown admission prices and opening hours remain None.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from data.importers.destination_bounds import (
    ALL_DESTINATIONS,
    DestinationBounds,
    get_destination_bounds,
)
from data.importers.overpass_importer import DEFAULT_RAW_DIR, OSM_ATTRIBUTION

LOGGER = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"

PRIMARY_CATEGORIES: tuple[str, ...] = (
    "museum",
    "landmark",
    "park",
    "restaurant",
    "cafe",
    "nature",
    "adventure",
    "entertainment",
    "nightlife",
    "other",
)

# Curated default visit duration (minutes) per primary category.
CURATED_DURATION_MINUTES: dict[str, int] = {
    "museum": 90,
    "landmark": 45,
    "park": 60,
    "restaurant": 75,
    "cafe": 40,
    "nature": 120,
    "adventure": 150,
    "entertainment": 90,
    "nightlife": 120,
    "other": 60,
}

# Curated default indoor/outdoor classification per primary category.
CURATED_INDOOR_OUTDOOR: dict[str, str] = {
    "museum": "indoor",
    "landmark": "outdoor",
    "park": "outdoor",
    "restaurant": "indoor",
    "cafe": "indoor",
    "nature": "outdoor",
    "adventure": "outdoor",
    "entertainment": "mixed",
    "nightlife": "indoor",
    "other": "unknown",
}

PROVENANCE_TAG_KEYS: tuple[str, ...] = (
    "tourism",
    "historic",
    "leisure",
    "natural",
    "amenity",
    "sport",
    "aerialway",
    "museum",
    "artwork_type",
    "cuisine",
    "wikidata",
    "wikipedia",
    "fee",
    "charge",
    "indoor",
    "wheelchair",
)

EUR_PRICE_PATTERN = re.compile(
    r"(?:€|eur)\s*(\d+(?:[.,]\d{1,2})?)|(\d+(?:[.,]\d{1,2})?)\s*(?:€|eur)",
    re.I,
)
NEAR_DUPLICATE_RADIUS_METERS = 75.0


@dataclass(slots=True)
class NormalizedPOI:
    """Normalized POI record with imported facts separated from curated estimates."""

    destination_slug: str
    osm_type: str | None
    osm_id: int | None
    name: str
    category: str
    interest_tags: list[str]
    latitude: float
    longitude: float
    description: str | None
    admission_cost_eur: float | None
    admission_fee_status: str
    opening_hours: str | None
    website: str | None
    visit_duration_minutes: int
    indoor_outdoor: str
    source: str
    source_attribution: str
    source_imported_at: str
    source_tags: dict[str, Any]
    curated_estimates: dict[str, Any]
    verification_status: str = "auto_validated"
    source_id: str = ""
    price_level: int | None = None
    rating: float | None = None
    review_count: int | None = None
    popularity_score: float | None = None
    is_hidden_gem: bool = False
    wikidata_id: str | None = None
    wikipedia_url: str | None = None
    google_maps_url: str | None = None
    image_url: str | None = None
    image_attribution: str | None = None

    def __post_init__(self) -> None:
        if not self.source_id.strip():
            if self.osm_type is not None and self.osm_id is not None:
                self.source_id = f"{self.osm_type}/{self.osm_id}"
            else:
                raise ValueError("NormalizedPOI requires source_id (or osm_type and osm_id).")
        if self.source == "openstreetmap_overpass" and (
            self.osm_type is None or self.osm_id is None
        ):
            raise ValueError("OpenStreetMap POIs require both osm_type and osm_id.")

    @property
    def source_key(self) -> str:
        """Stable source identifier within a destination and source."""
        return self.source_id

    def to_dict(self) -> dict[str, Any]:
        """Serialize record to a JSON-compatible dictionary."""
        data = asdict(self)
        data["source_key"] = self.source_key
        return data


@dataclass(slots=True)
class NormalizationResult:
    """Output and quality counters from normalizing one destination."""

    destination_slug: str
    raw_count: int
    usable_pois: list[NormalizedPOI] = field(default_factory=list)
    rejected_counts: dict[str, int] = field(default_factory=dict)
    exact_duplicates_removed: int = 0
    near_duplicates_removed: int = 0


def _clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned or None


def _normalize_name_key(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", ascii_only).strip()


def _normalize_website(tags: dict[str, str]) -> str | None:
    raw = _clean_text(tags.get("website") or tags.get("contact:website") or tags.get("url"))
    if not raw:
        return None
    if raw.startswith(("http://", "https://")):
        return raw
    if "." in raw and " " not in raw:
        return f"https://{raw}"
    return None


def _parse_admission_cost(tags: dict[str, str]) -> tuple[float | None, str]:
    """Parse admission cost without ever fabricating zero for unknown prices."""
    fee = (_clean_text(tags.get("fee")) or "").lower()
    charge = _clean_text(tags.get("charge")) or ""

    if charge:
        match = EUR_PRICE_PATTERN.search(charge)
        if match:
            amount_str = (match.group(1) or match.group(2)).replace(",", ".")
            try:
                amount = round(float(amount_str), 2)
                if amount >= 0:
                    return amount, "known_amount"
            except ValueError:
                pass

    if fee == "no":
        return 0.0, "free"
    if fee in {"yes", "donation"} or charge:
        return None, "paid_unknown_amount"
    return None, "unknown"


def _extract_coordinates(element: dict[str, Any]) -> tuple[float, float] | None:
    lat = element.get("lat")
    lon = element.get("lon")
    if lat is None or lon is None:
        center = element.get("center")
        if isinstance(center, dict):
            lat = center.get("lat")
            lon = center.get("lon")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return None
    lat_f = float(lat)
    lon_f = float(lon)
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None
    return round(lat_f, 6), round(lon_f, 6)


def map_osm_tags(tags: dict[str, str]) -> tuple[str, list[str]]:
    """Map raw OSM tags to one Voyage primary category and sorted interest tags."""
    tourism = tags.get("tourism", "").lower()
    historic = tags.get("historic", "").lower()
    leisure = tags.get("leisure", "").lower()
    natural = tags.get("natural", "").lower()
    amenity = tags.get("amenity", "").lower()
    sport = tags.get("sport", "").lower()
    aerialway = tags.get("aerialway", "").lower()

    interest_tags: set[str] = set()
    category = "other"

    if tourism in {"museum", "gallery"}:
        category = "museum"
        interest_tags.update({"culture", "art"})
        if historic:
            interest_tags.add("history")
    elif historic in {
        "monument",
        "memorial",
        "castle",
        "ruins",
        "archaeological_site",
        "palace",
        "fort",
        "cathedral",
    } or tourism in {"attraction", "artwork"}:
        category = "landmark"
        interest_tags.update({"culture", "sightseeing"})
        if historic:
            interest_tags.update({"history", "architecture"})
    elif (
        sport
        in {"skiing", "climbing", "hiking", "surfing", "scuba_diving", "kayaking", "paragliding"}
        or aerialway in {"gondola", "cable_car", "chair_lift"}
    ):
        category = "adventure"
        interest_tags.add("adventure")
        if sport == "skiing" or aerialway:
            interest_tags.update({"ski", "mountain"})
        elif sport in {"surfing", "scuba_diving", "kayaking"}:
            interest_tags.add("beach")
        else:
            interest_tags.add("nature")
    elif (
        natural
        in {"beach", "peak", "waterfall", "glacier", "cave_entrance", "hot_spring", "cliff", "bay"}
        or tourism == "viewpoint"
        or leisure in {"nature_reserve", "beach_resort"}
    ):
        category = "nature"
        interest_tags.add("nature")
        if natural in {"beach", "bay"} or leisure == "beach_resort":
            interest_tags.add("beach")
        if natural in {"peak", "glacier", "cliff"} or tourism == "viewpoint":
            interest_tags.add("scenic")
    elif leisure in {"park", "garden"}:
        category = "park"
        interest_tags.update({"nature", "relaxation"})
    elif amenity in {"nightclub", "bar", "pub"}:
        category = "nightlife"
        interest_tags.add("nightlife")
        if amenity in {"bar", "pub"}:
            interest_tags.add("food")
    elif amenity == "restaurant":
        category = "restaurant"
        interest_tags.add("food")
        cuisine = _clean_text(tags.get("cuisine"))
        if cuisine:
            first_cuisine = cuisine.split(";")[0].strip().lower()
            if first_cuisine:
                interest_tags.add(f"cuisine:{first_cuisine}")
    elif amenity == "cafe":
        category = "cafe"
        interest_tags.update({"food", "relaxation"})
    elif (
        tourism in {"theme_park", "zoo", "aquarium"}
        or leisure in {"water_park", "stadium", "marina"}
        or amenity in {"theatre", "cinema", "arts_centre"}
    ):
        category = "entertainment"
        interest_tags.add("entertainment")
        if tourism in {"theme_park", "zoo", "aquarium"} or leisure == "water_park":
            interest_tags.add("family")
        if amenity in {"theatre", "arts_centre"}:
            interest_tags.add("culture")
    elif amenity == "marketplace":
        category = "landmark"
        interest_tags.update({"culture", "food", "shopping"})
    elif amenity == "place_of_worship":
        category = "landmark"
        interest_tags.update({"culture", "history"})

    if not interest_tags:
        interest_tags.add(category)

    return category, sorted(interest_tags)


def _resolve_indoor_outdoor(tags: dict[str, str], category: str) -> tuple[str, str]:
    indoor_tag = (_clean_text(tags.get("indoor")) or "").lower()
    if indoor_tag == "yes":
        return "indoor", "osm_tag"
    if indoor_tag == "no":
        return "outdoor", "osm_tag"
    return CURATED_INDOOR_OUTDOOR[category], "category_default"


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _richness_score(poi: NormalizedPOI) -> int:
    score = 0
    if poi.description:
        score += 3
    if poi.opening_hours:
        score += 2
    if poi.website:
        score += 2
    if poi.admission_cost_eur is not None:
        score += 2
    if poi.osm_type in {"way", "relation"}:
        score += 1
    score += len(poi.source_tags)
    return score


def normalize_elements(
    bounds: DestinationBounds,
    elements: list[dict[str, Any]],
    *,
    source: str = "openstreetmap_overpass",
    source_attribution: str = OSM_ATTRIBUTION,
    imported_at: str | None = None,
) -> NormalizationResult:
    """Validate, normalize, and deduplicate raw Overpass elements for one destination."""
    timestamp = imported_at or datetime.now(UTC).isoformat()
    result = NormalizationResult(destination_slug=bounds.slug, raw_count=len(elements))
    rejected: dict[str, int] = {}

    def record_rejection(reason: str) -> None:
        rejected[reason] = rejected.get(reason, 0) + 1

    by_source_key: dict[str, NormalizedPOI] = {}

    for element in elements:
        osm_type = element.get("type")
        osm_id = element.get("id")
        if osm_type not in {"node", "way", "relation"} or not isinstance(osm_id, int):
            record_rejection("invalid_osm_id")
            continue

        tags = element.get("tags")
        if not isinstance(tags, dict):
            record_rejection("missing_tags")
            continue

        name = _clean_text(tags.get("name:en") or tags.get("int_name") or tags.get("name"))
        if not name or len(name) < 2:
            record_rejection("missing_name")
            continue

        coords = _extract_coordinates(element)
        if coords is None:
            record_rejection("missing_coordinates")
            continue
        lat, lon = coords
        if not bounds.contains(lat, lon):
            record_rejection("out_of_bounds")
            continue

        category, interest_tags = map_osm_tags(tags)
        admission_cost_eur, admission_fee_status = _parse_admission_cost(tags)
        opening_hours = _clean_text(tags.get("opening_hours"))
        description = _clean_text(tags.get("description:en") or tags.get("description"))
        website = _normalize_website(tags)

        duration_minutes = CURATED_DURATION_MINUTES[category]
        indoor_outdoor, indoor_basis = _resolve_indoor_outdoor(tags, category)

        curated_estimates: dict[str, Any] = {
            "visit_duration_minutes": {
                "value": duration_minutes,
                "basis": "category_default",
            },
            "indoor_outdoor": {
                "value": indoor_outdoor,
                "basis": indoor_basis,
            },
        }
        source_tags = {
            key: str(tags[key]) for key in PROVENANCE_TAG_KEYS if key in tags and tags[key] != ""
        }

        poi = NormalizedPOI(
            destination_slug=bounds.slug,
            osm_type=osm_type,
            osm_id=osm_id,
            name=name,
            category=category,
            interest_tags=interest_tags,
            latitude=lat,
            longitude=lon,
            description=description,
            admission_cost_eur=admission_cost_eur,
            admission_fee_status=admission_fee_status,
            opening_hours=opening_hours,
            website=website,
            visit_duration_minutes=duration_minutes,
            indoor_outdoor=indoor_outdoor,
            source=source,
            source_attribution=source_attribution,
            source_imported_at=timestamp,
            source_tags=source_tags,
            curated_estimates=curated_estimates,
            verification_status="auto_validated",
            source_id=f"{osm_type}/{osm_id}",
        )

        key = poi.source_key
        if key in by_source_key:
            result.exact_duplicates_removed += 1
            if _richness_score(poi) > _richness_score(by_source_key[key]):
                by_source_key[key] = poi
        else:
            by_source_key[key] = poi

    # Second pass: remove near-duplicate attractions with same normalized name and category.
    deduped: list[NormalizedPOI] = []
    buckets: dict[tuple[str, str], list[int]] = {}
    ordered_candidates = sorted(
        by_source_key.values(),
        key=lambda item: (-_richness_score(item), item.source, item.source_id),
    )

    for candidate in ordered_candidates:
        bucket_key = (_normalize_name_key(candidate.name), candidate.category)
        existing_indices = buckets.get(bucket_key, [])
        is_near_duplicate = any(
            _haversine_meters(
                candidate.latitude,
                candidate.longitude,
                deduped[idx].latitude,
                deduped[idx].longitude,
            )
            <= NEAR_DUPLICATE_RADIUS_METERS
            for idx in existing_indices
        )
        if is_near_duplicate:
            result.near_duplicates_removed += 1
            continue
        buckets.setdefault(bucket_key, []).append(len(deduped))
        deduped.append(candidate)

    deduped.sort(key=lambda item: (item.category, item.name.lower(), item.source, item.source_id))
    result.usable_pois = deduped
    result.rejected_counts = rejected
    return result


def normalize_raw_file(
    raw_path: Path,
    *,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> tuple[NormalizationResult, Path]:
    """Read a raw Overpass JSON file, normalize its POIs, and write normalized output JSON."""
    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    bounds = get_destination_bounds(payload["destination_slug"])
    norm_result = normalize_elements(
        bounds,
        payload.get("elements", []),
        source=payload.get("source", "openstreetmap_overpass"),
        source_attribution=payload.get("source_attribution", OSM_ATTRIBUTION),
        imported_at=payload.get("fetched_at"),
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{bounds.slug}.json"
    serialized = {
        "destination_slug": bounds.slug,
        "destination_name": bounds.name,
        "country": bounds.country,
        "raw_count": norm_result.raw_count,
        "usable_count": len(norm_result.usable_pois),
        "exact_duplicates_removed": norm_result.exact_duplicates_removed,
        "near_duplicates_removed": norm_result.near_duplicates_removed,
        "rejected_counts": norm_result.rejected_counts,
        "source_attribution": payload.get("source_attribution", OSM_ATTRIBUTION),
        "normalized_at": datetime.now(UTC).isoformat(),
        "pois": [poi.to_dict() for poi in norm_result.usable_pois],
    }
    out_path.write_text(json.dumps(serialized, ensure_ascii=False, indent=2), encoding="utf-8")
    return norm_result, out_path


def main() -> None:
    """CLI entrypoint for normalizing raw POI payloads."""
    parser = argparse.ArgumentParser(description="Normalize raw Overpass POI payloads.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", help="Single destination slug.")
    group.add_argument("--all", action="store_true", help="Normalize all cached destinations.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    slugs = (
        [d.slug for d in ALL_DESTINATIONS]
        if args.all
        else [get_destination_bounds(args.destination).slug]
    )
    for slug in slugs:
        raw_path = args.raw_dir / f"{slug}.json"
        if not raw_path.exists():
            LOGGER.warning("Raw file not found for %s at %s", slug, raw_path)
            continue
        res, out_path = normalize_raw_file(raw_path, output_dir=args.output_dir)
        LOGGER.info(
            "Normalized %s: %s usable POIs (raw=%s, exact_dup=%s, near_dup=%s) -> %s",
            slug,
            len(res.usable_pois),
            res.raw_count,
            res.exact_duplicates_removed,
            res.near_duplicates_removed,
            out_path,
        )


if __name__ == "__main__":
    main()
