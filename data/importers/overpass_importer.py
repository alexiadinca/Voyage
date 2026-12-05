"""Offline OpenStreetMap / Overpass POI importer (VOY-18 / VOY-63).

Fetches candidate points of interest for one destination or all 35 confirmed
destinations and writes raw JSON payloads under data/importers/raw/.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from data.importers.destination_bounds import (
    ALL_DESTINATIONS,
    DestinationBounds,
    get_destination_bounds,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_RAW_DIR = Path(__file__).resolve().parent / "raw" / "osm"
OVERPASS_ENDPOINTS: tuple[str, ...] = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)
USER_AGENT = (
    "VoyageTravelPlanner-POIImporter/1.0 "
    "(https://github.com/alexiadinca/Voyage; adrian_gecala@yahoo.com; educational project)"
)
OSM_ATTRIBUTION = "Data © OpenStreetMap contributors (ODbL)"

# Selected OSM tag filters for sights (food and nightlife come from Google Maps).
OVERPASS_TAG_FILTERS: tuple[str, ...] = (
    '["tourism"~"^(museum|gallery|attraction|viewpoint|artwork|theme_park|zoo|aquarium)$"]',
    '["historic"~"^(monument|memorial|castle|ruins|archaeological_site|palace|fort|cathedral)$"]',
    '["leisure"~"^(park|garden|nature_reserve|beach_resort|water_park|stadium|marina)$"]',
    '["natural"~"^(beach|peak|waterfall|glacier|cave_entrance|hot_spring|cliff|bay)$"]',
    '["amenity"~"^(theatre|cinema|arts_centre|marketplace|place_of_worship)$"]',
    '["sport"~"^(skiing|climbing|hiking|surfing|scuba_diving|kayaking|paragliding)$"]',
    '["aerialway"~"^(gondola|cable_car|chair_lift)$"]',
)


def build_overpass_query(bounds: DestinationBounds, timeout_seconds: int = 90) -> str:
    """Build an Overpass QL query returning named, wiki-linked candidate sights inside the bbox."""
    bbox = bounds.as_overpass_bbox()
    clauses: list[str] = []
    for tag_filter in OVERPASS_TAG_FILTERS:
        clauses.append(f'  nwr{tag_filter}["name"]["wikidata"]({bbox});')
        clauses.append(f'  nwr{tag_filter}["name"]["wikipedia"]({bbox});')
    joined = "\n".join(clauses)
    return f"[out:json][timeout:{timeout_seconds}];\n(\n{joined}\n);\nout center tags;\n"


def fetch_destination_raw(
    bounds: DestinationBounds,
    *,
    timeout_seconds: int = 90,
    max_retries: int = 8,
    client: httpx.Client | None = None,
    endpoints: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Query Overpass API for a single destination and wrap response with provenance metadata."""
    query = build_overpass_query(bounds, timeout_seconds=timeout_seconds)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds + 20, headers=headers)
    active_endpoints = endpoints or OVERPASS_ENDPOINTS

    last_error: Exception | None = None
    try:
        for attempt in range(1, max_retries + 1):
            endpoint = active_endpoints[(attempt - 1) % len(active_endpoints)]
            try:
                response = active_client.post(endpoint, data={"data": query}, headers=headers)
                if response.status_code in {429, 502, 503, 504}:
                    wait_seconds = min(30, 3 * attempt)
                    LOGGER.warning(
                        "Overpass HTTP %s for %s (attempt %s/%s). Retrying in %ss.",
                        response.status_code,
                        bounds.slug,
                        attempt,
                        max_retries,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                    continue
                response.raise_for_status()
                payload = response.json()
                elements = payload.get("elements", [])
                return {
                    "destination_slug": bounds.slug,
                    "destination_name": bounds.name,
                    "country": bounds.country,
                    "primary_category": bounds.primary_category,
                    "bbox": {
                        "south": bounds.south,
                        "west": bounds.west,
                        "north": bounds.north,
                        "east": bounds.east,
                    },
                    "source": "openstreetmap_overpass",
                    "source_endpoint": endpoint,
                    "source_attribution": OSM_ATTRIBUTION,
                    "fetched_at": datetime.now(UTC).isoformat(),
                    "element_count": len(elements),
                    "elements": elements,
                }
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                wait_seconds = min(30, 3 * attempt)
                LOGGER.warning(
                    "Overpass request failed for %s on %s (attempt %s/%s): %s",
                    bounds.slug,
                    endpoint,
                    attempt,
                    max_retries,
                    exc,
                )
                if attempt < max_retries:
                    time.sleep(wait_seconds)
    finally:
        if owns_client:
            active_client.close()

    raise RuntimeError(
        f"Failed to fetch Overpass POIs for '{bounds.slug}' after {max_retries} attempts."
    ) from last_error


def save_raw_payload(payload: dict[str, Any], output_dir: Path = DEFAULT_RAW_DIR) -> Path:
    """Persist a raw destination payload to disk."""
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = payload["destination_slug"]
    out_path = output_dir / f"{slug}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def import_destinations(
    destinations: list[DestinationBounds],
    *,
    output_dir: Path = DEFAULT_RAW_DIR,
    force: bool = False,
    delay_seconds: float = 2.0,
    endpoints: tuple[str, ...] | None = None,
) -> list[Path]:
    """Import one or more destinations sequentially with polite Overpass throttling."""
    written_paths: list[Path] = []
    with httpx.Client(timeout=110, headers={"User-Agent": USER_AGENT}) as client:
        for index, bounds in enumerate(destinations):
            target = output_dir / f"{bounds.slug}.json"
            if target.exists() and not force:
                LOGGER.info("Skipping %s (cached at %s)", bounds.slug, target)
                written_paths.append(target)
                continue

            LOGGER.info(
                "Fetching Overpass POIs for %s (%s/%s)...",
                bounds.slug,
                index + 1,
                len(destinations),
            )
            payload = fetch_destination_raw(bounds, client=client, endpoints=endpoints)
            written_paths.append(save_raw_payload(payload, output_dir=output_dir))

            if index + 1 < len(destinations) and delay_seconds > 0:
                time.sleep(delay_seconds)

    return written_paths


def main() -> None:
    """CLI entrypoint for offline Overpass POI import."""
    parser = argparse.ArgumentParser(description="Import raw POIs from OpenStreetMap via Overpass.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", help="Single destination slug (e.g. bucharest, paris).")
    group.add_argument("--all", action="store_true", help="Import all 35 confirmed destinations.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--force", action="store_true", help="Re-fetch even if raw cache exists.")
    parser.add_argument("--delay", type=float, default=2.0, help="Seconds between requests.")
    parser.add_argument(
        "--endpoint",
        default=None,
        help="Optional Overpass interpreter URL override.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    targets = list(ALL_DESTINATIONS) if args.all else [get_destination_bounds(args.destination)]
    paths = import_destinations(
        targets,
        output_dir=args.output_dir,
        force=args.force,
        delay_seconds=args.delay,
        endpoints=(args.endpoint,) if args.endpoint else None,
    )
    LOGGER.info("Completed Overpass import for %s destination(s).", len(paths))


if __name__ == "__main__":
    main()
