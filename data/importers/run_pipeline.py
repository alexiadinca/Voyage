"""End-to-end offline runner for the VOY-18 POI import and validation pipeline."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from data.importers.db_loader import (
    InMemoryPOIStore,
    upsert_coverage_to_postgres,
    upsert_pois_to_postgres,
)
from data.importers.destination_bounds import ALL_DESTINATIONS, get_destination_bounds
from data.importers.overpass_importer import DEFAULT_RAW_DIR, import_destinations
from data.normalization.poi_normalizer import DEFAULT_OUTPUT_DIR, normalize_raw_file
from data.validation.coverage_report import (
    DEFAULT_REPORT_DIR,
    build_coverage_report,
    write_coverage_reports,
)

LOGGER = logging.getLogger(__name__)


def main() -> None:
    """Run fetch, normalize, idempotency check, coverage report, and optional DB upsert."""
    parser = argparse.ArgumentParser(description="Run Voyage offline POI import pipeline (VOY-18).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--destination",
        help="Destination slug or comma-separated slugs (e.g. bucharest or ibiza,tenerife).",
    )
    group.add_argument("--all", action="store_true", help="Run for all 35 confirmed destinations.")
    parser.add_argument("--skip-fetch", action="store_true", help="Use cached raw Overpass files.")
    parser.add_argument("--force-fetch", action="store_true", help="Re-fetch Overpass files.")
    parser.add_argument("--load-db", action="store_true", help="Upsert results into PostgreSQL.")
    parser.add_argument("--database-url", default=None, help="Optional PostgreSQL connection URL.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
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

    if not args.skip_fetch:
        import_destinations(
            targets,
            output_dir=args.raw_dir,
            force=args.force_fetch,
            delay_seconds=args.delay,
            endpoints=(args.endpoint,) if args.endpoint else None,
        )

    store = InMemoryPOIStore()
    for bounds in targets:
        raw_path = args.raw_dir / f"{bounds.slug}.json"
        if not raw_path.exists():
            LOGGER.warning("Missing raw Overpass payload for %s at %s", bounds.slug, raw_path)
            continue

        norm_result, _ = normalize_raw_file(raw_path, output_dir=args.normalized_dir)
        first_pass = store.upsert_destination_pois(bounds.slug, norm_result.usable_pois)
        second_pass = store.upsert_destination_pois(bounds.slug, norm_result.usable_pois)
        if first_pass.total_after_upsert != second_pass.total_after_upsert:
            raise RuntimeError(
                f"Idempotency check failed for {bounds.slug}: "
                f"{first_pass.total_after_upsert} != {second_pass.total_after_upsert}"
            )

        LOGGER.info(
            "Validated %s: usable=%s (idempotent re-import verified)",
            bounds.slug,
            first_pass.total_after_upsert,
        )

        if args.load_db:
            db_stats = upsert_pois_to_postgres(
                bounds.slug,
                norm_result.usable_pois,
                database_url=args.database_url,
            )
            LOGGER.info(
                "Upserted %s to PostgreSQL: inserted=%s updated=%s total=%s",
                bounds.slug,
                db_stats.inserted,
                db_stats.updated,
                db_stats.total_after_upsert,
            )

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
