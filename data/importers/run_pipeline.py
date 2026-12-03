"""End-to-end offline runner for the curated Voyage POI pipeline (VOY-18)."""

from __future__ import annotations

import argparse
import json
import logging
import shlex
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from data.images.image_store import populate_picked_poi_images
from data.importers.db_loader import (
    InMemoryPOIStore,
    upsert_coverage_to_postgres,
    upsert_pois_to_postgres,
)
from data.importers.destination_bounds import (
    ALL_DESTINATIONS,
    DestinationBounds,
    get_destination_bounds,
)
from data.importers.google_maps_importer import (
    DEFAULT_GMAPS_RAW_DIR,
    DEFAULT_QUERIES_DIR,
    GoogleMapsCandidate,
    build_docker_command,
    parse_google_maps_file,
    write_query_file,
)
from data.importers.overpass_importer import DEFAULT_RAW_DIR as DEFAULT_OSM_RAW_DIR
from data.importers.overpass_importer import import_destinations
from data.importers.wikidata_enricher import (
    DEFAULT_WIKIDATA_RAW_DIR,
    SightCandidate,
    build_sight_candidates,
    load_or_fetch_wikidata,
)
from data.normalization.place_tagger import apply_tags_to_candidate
from data.normalization.poi_normalizer import DEFAULT_OUTPUT_DIR
from data.selection.quota_selector import SelectionResult, select_destination_places
from data.validation.coverage_report import (
    CURATED_SOURCE_ATTRIBUTION,
    DEFAULT_REPORT_DIR,
    build_coverage_report,
    write_coverage_reports,
)

LOGGER = logging.getLogger(__name__)


def process_destination_from_cache(
    bounds: DestinationBounds,
    *,
    osm_dir: Path = DEFAULT_OSM_RAW_DIR,
    wikidata_dir: Path = DEFAULT_WIKIDATA_RAW_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    skip_images: bool = True,
) -> tuple[SelectionResult, Path, dict[str, int]]:
    """Run stages 3-6 offline from cached raw files and write picked output JSON."""
    sight_candidates: list[SightCandidate] = []
    gmaps_candidates: list[GoogleMapsCandidate] = []
    dropped_counts: dict[str, int] = {}
    raw_count = 0

    osm_path = osm_dir / f"{bounds.slug}.json"
    wikidata_path = wikidata_dir / f"{bounds.slug}.json"
    if osm_path.exists():
        overpass_payload = json.loads(osm_path.read_text(encoding="utf-8"))
        wikidata_payload = (
            json.loads(wikidata_path.read_text(encoding="utf-8"))
            if wikidata_path.exists()
            else {"resolved_wikipedia_qids": {}, "entities": {}, "p31_labels": {}}
        )
        sight_res = build_sight_candidates(bounds, overpass_payload, wikidata_payload)
        sight_candidates = sight_res.candidates
        raw_count += sight_res.raw_element_count
        for reason, cnt in sight_res.dropped_counts.items():
            key = f"sights_{reason}"
            dropped_counts[key] = dropped_counts.get(key, 0) + cnt
    else:
        LOGGER.warning("Missing cached Overpass payload for %s at %s", bounds.slug, osm_path)

    gmaps_path = gmaps_dir / f"{bounds.slug}.jsonl"
    if gmaps_path.exists():
        gmaps_res = parse_google_maps_file(bounds, gmaps_path)
        gmaps_candidates = gmaps_res.candidates
        raw_count += gmaps_res.raw_line_count
        for reason, cnt in gmaps_res.dropped_counts.items():
            key = f"gmaps_{reason}"
            dropped_counts[key] = dropped_counts.get(key, 0) + cnt
    else:
        LOGGER.warning("Missing cached Google Maps JSONL for %s at %s", bounds.slug, gmaps_path)

    # Stage 4: Tag every candidate strictly from the 29-tag set.
    for sight in sight_candidates:
        apply_tags_to_candidate(sight, country=bounds.country)
    for gmaps in gmaps_candidates:
        apply_tags_to_candidate(gmaps, country=bounds.country)

    # Stage 5: Pick deterministically by quota and verify repeatability.
    selection = select_destination_places(bounds.slug, sight_candidates, gmaps_candidates)
    repeat = select_destination_places(bounds.slug, sight_candidates, gmaps_candidates)
    first_keys = [(p.source, p.source_id) for p in selection.picked_pois]
    repeat_keys = [(p.source, p.source_id) for p in repeat.picked_pois]
    if first_keys != repeat_keys:
        raise RuntimeError(f"Non-deterministic selection detected for {bounds.slug}.")

    # Stage 6: Fetch, resize, and upload images for picked places only.
    if not skip_images:
        img_stats = populate_picked_poi_images(selection.picked_pois)
        LOGGER.info(
            "Images for %s: uploaded=%s skipped_no_source=%s failed=%s",
            bounds.slug,
            img_stats.uploaded,
            img_stats.skipped_no_source,
            img_stats.failed,
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{bounds.slug}.json"
    serialized: dict[str, Any] = {
        "destination_slug": bounds.slug,
        "destination_name": bounds.name,
        "country": bounds.country,
        "raw_count": raw_count,
        "usable_count": len(selection.picked_pois),
        "dropped_counts": dropped_counts,
        "source_attribution": CURATED_SOURCE_ATTRIBUTION,
        "selected_at": datetime.now(UTC).isoformat(),
        "pois": [poi.to_dict() for poi in selection.picked_pois],
    }
    out_path.write_text(json.dumps(serialized, ensure_ascii=False, indent=2), encoding="utf-8")
    return selection, out_path, dropped_counts


def main() -> None:
    """Run fetch, build, tag, select, image upload, idempotency check, DB upsert, and report."""
    parser = argparse.ArgumentParser(description="Run Voyage curated POI pipeline (VOY-18).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--destination",
        help="Destination slug or comma-separated slugs (e.g. bucharest or rome,interlaken).",
    )
    group.add_argument("--all", action="store_true", help="Run for all 35 confirmed destinations.")
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip Overpass and Wikidata network calls and use cached raw files.",
    )
    parser.add_argument(
        "--force-fetch",
        action="store_true",
        help="Re-fetch Overpass and Wikidata files even when cached.",
    )
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Skip downloading and uploading POI images to Supabase Storage.",
    )
    parser.add_argument("--load-db", action="store_true", help="Upsert results into PostgreSQL.")
    parser.add_argument("--database-url", default=None, help="Optional PostgreSQL connection URL.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_OSM_RAW_DIR)
    parser.add_argument("--wikidata-dir", type=Path, default=DEFAULT_WIKIDATA_RAW_DIR)
    parser.add_argument("--queries-dir", type=Path, default=DEFAULT_QUERIES_DIR)
    parser.add_argument("--gmaps-dir", type=Path, default=DEFAULT_GMAPS_RAW_DIR)
    parser.add_argument("--normalized-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--delay", type=float, default=2.0, help="Seconds between Overpass calls.")
    parser.add_argument(
        "--endpoint",
        default=None,
        help="Optional Overpass interpreter URL override.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.all:
        targets = list(ALL_DESTINATIONS)
    else:
        slugs = [slug.strip() for slug in args.destination.split(",") if slug.strip()]
        if not slugs:
            parser.error("--destination requires at least one valid destination slug.")
        targets = [get_destination_bounds(slug) for slug in slugs]

    # Stage 1: Fetch Overpass & Wikidata for sights (cached on disk).
    if not args.skip_fetch:
        import_destinations(
            targets,
            output_dir=args.raw_dir,
            force=args.force_fetch,
            delay_seconds=args.delay,
            endpoints=(args.endpoint,) if args.endpoint else None,
        )
        for bounds in targets:
            osm_path = args.raw_dir / f"{bounds.slug}.json"
            if osm_path.exists():
                overpass_payload = json.loads(osm_path.read_text(encoding="utf-8"))
                load_or_fetch_wikidata(
                    bounds.slug,
                    overpass_payload.get("elements", []),
                    cache_dir=args.wikidata_dir,
                    force=args.force_fetch,
                )

    # Stage 2: Ensure query files exist and warn with Docker command if JSONL is absent.
    for bounds in targets:
        query_path = args.queries_dir / f"{bounds.slug}.txt"
        if not query_path.exists():
            write_query_file(bounds, output_dir=args.queries_dir)
        gmaps_path = args.gmaps_dir / f"{bounds.slug}.jsonl"
        if not gmaps_path.exists():
            cmd = shlex.join(
                build_docker_command(
                    bounds,
                    queries_dir=args.queries_dir,
                    raw_dir=args.gmaps_dir,
                )
            )
            LOGGER.info("Google Maps scrape missing for %s. Run manually:\n  %s", bounds.slug, cmd)

    # Stages 3-7: Build candidates, tag, select by quota, upload images, verify & upsert.
    store = InMemoryPOIStore()
    for bounds in targets:
        selection, out_path, _ = process_destination_from_cache(
            bounds,
            osm_dir=args.raw_dir,
            wikidata_dir=args.wikidata_dir,
            gmaps_dir=args.gmaps_dir,
            output_dir=args.normalized_dir,
            skip_images=args.skip_images,
        )
        first_pass = store.upsert_destination_pois(bounds.slug, selection.picked_pois)
        second_pass = store.upsert_destination_pois(bounds.slug, selection.picked_pois)
        if first_pass.total_after_upsert != second_pass.total_after_upsert:
            raise RuntimeError(
                f"Idempotency check failed for {bounds.slug}: "
                f"{first_pass.total_after_upsert} != {second_pass.total_after_upsert}"
            )
        LOGGER.info(
            "Selected %s places for %s -> %s (idempotent re-import verified)",
            len(selection.picked_pois),
            bounds.slug,
            out_path,
        )

        if args.load_db:
            db_stats = upsert_pois_to_postgres(
                bounds.slug,
                selection.picked_pois,
                database_url=args.database_url,
            )
            LOGGER.info(
                "Upserted %s to PostgreSQL: inserted=%s updated=%s total=%s",
                bounds.slug,
                db_stats.inserted,
                db_stats.updated,
                db_stats.total_after_upsert,
            )

    # Stage 8: Publish reports and update destination_poi_coverage eligibility.
    existing_report_path = (
        None if args.all else args.report_dir / "poi_coverage_report.json"
    )
    report = build_coverage_report(
        normalized_dir=args.normalized_dir,
        existing_report_path=existing_report_path,
    )
    json_path, md_path = write_coverage_reports(report, report_dir=args.report_dir)
    LOGGER.info("Published coverage reports: %s and %s", json_path, md_path)

    if args.load_db:
        target_slugs = {bounds.slug for bounds in targets}
        for row in report["destinations"]:
            if row["destination_slug"] in target_slugs:
                upsert_coverage_to_postgres(row, database_url=args.database_url)
        LOGGER.info("Updated destination_poi_coverage in PostgreSQL.")


if __name__ == "__main__":
    main()
