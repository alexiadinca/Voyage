"""Automated end-to-end per-city rollout runner for Voyage POIs (VOY-140).

Orchestrates query generation, sequential gosom/google-maps-scraper Docker runs,
Overpass + Wikidata sights enrichment, tagging, deterministic quota selection,
WebP image upload to Supabase Storage, idempotent PostgreSQL upsert, and coverage
report updates — with captcha/block detection, cooldowns, and resumable state.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
    build_docker_command,
    load_jsonl_file,
    write_query_file,
)
from data.importers.overpass_importer import DEFAULT_RAW_DIR as DEFAULT_OSM_RAW_DIR
from data.importers.overpass_importer import import_destinations
from data.importers.run_pipeline import process_destination_from_cache
from data.importers.wikidata_enricher import (
    DEFAULT_WIKIDATA_RAW_DIR,
    load_or_fetch_wikidata,
)
from data.normalization.poi_normalizer import DEFAULT_OUTPUT_DIR
from data.validation.coverage_report import (
    DEFAULT_REPORT_DIR,
    build_coverage_report,
    merge_coverage_reports,
    report_filenames,
    write_coverage_reports,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_PROGRESS_PATH = Path(__file__).resolve().parent / "raw" / "rollout_progress.json"
PRIORITY_SLUGS: tuple[str, ...] = ("rome", "palma-de-mallorca", "interlaken")
# Balanced 4-person split of the 31 remaining destinations (8, 8, 8, 7; 3-4 large + 4 med/small).
TEAM_BATCHES: dict[int, tuple[str, ...]] = {
    1: ("paris", "florence", "athens", "budapest", "santorini", "dubai", "bled", "poiana-brasov"),
    2: ("barcelona", "prague", "venice", "tokyo", "ibiza", "antalya", "bansko", "zakynthos"),
    3: ("madrid", "vienna", "istanbul", "marrakech", "miami", "mykonos", "val-thorens", "mamaia"),
    4: (
        "lisbon",
        "amsterdam",
        "new-york-city",
        "tenerife",
        "punta-cana",
        "cortina-dampezzo",
        "tromso",
    ),
}
DEFAULT_MIN_GMAPS_ROWS = 20
DEFAULT_COOLDOWN_SECONDS = 60.0
DEFAULT_DOCKER_TIMEOUT_SECONDS = 1800
SCRAPE_HEARTBEAT_SECONDS = 30.0

_BLOCK_SIGNAL_RE = re.compile(
    r"(?:captcha|sorry/index|unusual traffic|too many requests|http\s*429|access denied|blocked)",
    re.IGNORECASE,
)


class RolloutBlockedError(RuntimeError):
    """Raised when a Google Maps scrape fails, returns too few rows, or looks blocked."""


@dataclass(slots=True)
class ScrapeOutcome:
    """Result of executing (or reusing) a single destination's Docker scrape."""

    slug: str
    ran_docker: bool
    raw_rows: int
    elapsed_seconds: float
    block_signal: str | None = None
    exit_code: int = 0


@dataclass(slots=True)
class CityRolloutResult:
    """Summary of one destination's end-to-end rollout run."""

    slug: str
    name: str
    country: str
    status: str
    ran_docker: bool
    scrape_seconds: float
    pipeline_seconds: float
    raw_gmaps_rows: int
    selected_total: int
    bucket_counts: dict[str, int] = field(default_factory=dict)
    photos_present: int = 0
    hidden_gem_count: int = 0
    db_inserted: int = 0
    db_updated: int = 0
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    finished_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


def detect_block_signal(output_text: str) -> str | None:
    """Return the first matched captcha/rate-limit indicator in scraper logs, if any."""
    match = _BLOCK_SIGNAL_RE.search(output_text)
    return match.group(0) if match else None


def count_gmaps_rows(jsonl_path: Path) -> int:
    """Count parseable JSON objects in a saved gosom output file."""
    if not jsonl_path.exists() or jsonl_path.stat().st_size == 0:
        return 0
    try:
        return len(load_jsonl_file(jsonl_path))
    except (OSError, ValueError):
        return 0


def load_progress(progress_path: Path = DEFAULT_PROGRESS_PATH) -> dict[str, Any]:
    """Load persistent per-city rollout status from disk."""
    if not progress_path.exists():
        return {"cities": {}, "updated_at": None}
    try:
        data = json.loads(progress_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("cities"), dict):
            return data
    except (OSError, ValueError):
        LOGGER.warning("Ignoring unreadable progress file at %s", progress_path)
    return {"cities": {}, "updated_at": None}


def save_progress(
    progress: dict[str, Any],
    progress_path: Path = DEFAULT_PROGRESS_PATH,
) -> Path:
    """Atomically write rollout progress state to disk."""
    progress["updated_at"] = datetime.now(UTC).isoformat()
    progress_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = progress_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(progress_path)
    return progress_path


def is_city_completed(
    slug: str,
    *,
    normalized_dir: Path = DEFAULT_OUTPUT_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    progress: dict[str, Any] | None = None,
) -> bool:
    """Return True when a destination already has both GMaps raw data and curated output."""
    if progress:
        entry = progress.get("cities", {}).get(slug)
        if isinstance(entry, dict) and entry.get("status") == "completed":
            return True
    out_path = normalized_dir / f"{slug}.json"
    gmaps_path = gmaps_dir / f"{slug}.jsonl"
    if not (out_path.exists() and gmaps_path.exists()):
        return False
    try:
        payload = json.loads(out_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(payload, dict) and int(payload.get("usable_count", 0)) >= 30


def check_docker_ready(
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> None:
    """Verify Docker daemon is reachable before launching scrapes."""
    try:
        proc = run_fn(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RolloutBlockedError("Docker CLI was not found on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RolloutBlockedError("Timed out checking Docker daemon status.") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = detail[-1] if detail else "Docker daemon is not running."
        raise RolloutBlockedError(f"Docker is not ready: {msg}")


def _run_docker_with_heartbeat(
    cmd: list[str],
    *,
    jsonl_path: Path,
    slug: str,
    timeout_seconds: int,
    heartbeat_seconds: float = SCRAPE_HEARTBEAT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """Run Docker scrape while logging periodic row-count heartbeats."""
    started = time.monotonic()
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    while True:
        elapsed = time.monotonic() - started
        remaining = timeout_seconds - elapsed
        if remaining <= 0:
            process.kill()
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(cmd, timeout_seconds, output=stdout, stderr=stderr)
        try:
            stdout, stderr = process.communicate(timeout=min(heartbeat_seconds, remaining))
            return subprocess.CompletedProcess(cmd, process.returncode, stdout, stderr)
        except subprocess.TimeoutExpired:
            rows_so_far = count_gmaps_rows(jsonl_path)
            LOGGER.info(
                "Still scraping %s... %s rows saved so far (%.0fs elapsed)",
                slug,
                rows_so_far,
                time.monotonic() - started,
            )


def run_docker_scrape(
    bounds: DestinationBounds,
    *,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    force_scrape: bool = False,
    min_rows: int = DEFAULT_MIN_GMAPS_ROWS,
    timeout_seconds: int = DEFAULT_DOCKER_TIMEOUT_SECONDS,
    zoom: int = 13,
    depth: int = 3,
    concurrency: int = 2,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> ScrapeOutcome:
    """Generate query file and run gosom/google-maps-scraper unless valid cache exists."""
    write_query_file(bounds, output_dir=queries_dir)
    gmaps_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = gmaps_dir / f"{bounds.slug}.jsonl"

    if not force_scrape and jsonl_path.exists():
        existing_rows = count_gmaps_rows(jsonl_path)
        if existing_rows >= min_rows:
            LOGGER.info(
                "Reusing cached Google Maps scrape for %s (%s rows at %s)",
                bounds.slug,
                existing_rows,
                jsonl_path,
            )
            return ScrapeOutcome(
                slug=bounds.slug,
                ran_docker=False,
                raw_rows=existing_rows,
                elapsed_seconds=0.0,
            )

    if jsonl_path.exists():
        jsonl_path.unlink()

    cmd = build_docker_command(
        bounds,
        queries_dir=queries_dir,
        raw_dir=gmaps_dir,
        zoom=zoom,
        depth=depth,
        concurrency=concurrency,
    )
    LOGGER.info("Starting Docker scrape for %s (%s)...", bounds.name, bounds.slug)
    LOGGER.info("Command: %s", shlex.join(cmd))

    started = time.monotonic()
    try:
        if run_fn is subprocess.run:
            proc = _run_docker_with_heartbeat(
                cmd,
                jsonl_path=jsonl_path,
                slug=bounds.slug,
                timeout_seconds=timeout_seconds,
            )
        else:
            proc = run_fn(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.monotonic() - started
        raise RolloutBlockedError(
            f"Docker scrape for {bounds.slug} timed out after {elapsed:.1f}s."
        ) from exc

    elapsed = time.monotonic() - started
    combined_log = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    block_signal = detect_block_signal(combined_log)
    raw_rows = count_gmaps_rows(jsonl_path)

    if block_signal:
        raise RolloutBlockedError(
            f"Stopping rollout: detected '{block_signal}' in scraper output for "
            f"{bounds.slug} ({raw_rows} rows saved in {elapsed:.1f}s)."
        )
    if proc.returncode != 0:
        tail = "\n".join(combined_log.strip().splitlines()[-8:])
        raise RolloutBlockedError(
            f"Docker scrape for {bounds.slug} exited with code {proc.returncode} "
            f"({raw_rows} rows saved).\n{tail}"
        )
    if raw_rows < min_rows:
        raise RolloutBlockedError(
            f"Stopping rollout: Google Maps scrape for {bounds.slug} produced only "
            f"{raw_rows} rows (minimum expected: {min_rows}). Possible block or empty run."
        )

    LOGGER.info(
        "Docker scrape finished for %s: %s raw rows in %.1fs",
        bounds.slug,
        raw_rows,
        elapsed,
    )
    return ScrapeOutcome(
        slug=bounds.slug,
        ran_docker=True,
        raw_rows=raw_rows,
        elapsed_seconds=round(elapsed, 2),
        exit_code=proc.returncode,
    )


def rollout_single_destination(
    bounds: DestinationBounds,
    *,
    osm_dir: Path = DEFAULT_OSM_RAW_DIR,
    wikidata_dir: Path = DEFAULT_WIKIDATA_RAW_DIR,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    normalized_dir: Path = DEFAULT_OUTPUT_DIR,
    report_dir: Path = DEFAULT_REPORT_DIR,
    report_tag: str | None = None,
    force_scrape: bool = False,
    force_fetch: bool = False,
    skip_fetch: bool = False,
    skip_images: bool = False,
    load_db: bool = True,
    database_url: str | None = None,
    min_gmaps_rows: int = DEFAULT_MIN_GMAPS_ROWS,
    docker_timeout: int = DEFAULT_DOCKER_TIMEOUT_SECONDS,
    overpass_delay: float = 2.0,
    overpass_endpoint: str | None = None,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> CityRolloutResult:
    """Run every stage for one destination and return a structured rollout summary."""
    scrape = run_docker_scrape(
        bounds,
        queries_dir=queries_dir,
        gmaps_dir=gmaps_dir,
        force_scrape=force_scrape,
        min_rows=min_gmaps_rows,
        timeout_seconds=docker_timeout,
        run_fn=run_fn,
    )

    pipeline_started = time.monotonic()

    if not skip_fetch:
        import_destinations(
            [bounds],
            output_dir=osm_dir,
            force=force_fetch,
            delay_seconds=overpass_delay,
            endpoints=(overpass_endpoint,) if overpass_endpoint else None,
        )
        osm_path = osm_dir / f"{bounds.slug}.json"
        if osm_path.exists():
            overpass_payload = json.loads(osm_path.read_text(encoding="utf-8"))
            load_or_fetch_wikidata(
                bounds.slug,
                overpass_payload.get("elements", []),
                cache_dir=wikidata_dir,
                force=force_fetch,
            )

    selection, _, _ = process_destination_from_cache(
        bounds,
        osm_dir=osm_dir,
        wikidata_dir=wikidata_dir,
        gmaps_dir=gmaps_dir,
        output_dir=normalized_dir,
        skip_images=skip_images,
    )

    # Local idempotency check before touching PostgreSQL.
    store = InMemoryPOIStore()
    first_pass = store.upsert_destination_pois(bounds.slug, selection.picked_pois)
    second_pass = store.upsert_destination_pois(bounds.slug, selection.picked_pois)
    if first_pass.total_after_upsert != second_pass.total_after_upsert:
        raise RuntimeError(f"Idempotency check failed for {bounds.slug}.")

    db_inserted = 0
    db_updated = 0
    if load_db:
        db_stats = upsert_pois_to_postgres(
            bounds.slug,
            selection.picked_pois,
            database_url=database_url,
        )
        db_inserted = db_stats.inserted
        db_updated = db_stats.updated

    existing_report_path, _ = report_filenames(report_dir, report_tag=report_tag)
    report = build_coverage_report(
        normalized_dir=normalized_dir,
        existing_report_path=existing_report_path if existing_report_path.exists() else None,
    )
    write_coverage_reports(report, report_dir=report_dir, report_tag=report_tag)

    if load_db:
        for row in report["destinations"]:
            if row["destination_slug"] == bounds.slug:
                upsert_coverage_to_postgres(row, database_url=database_url)
                break

    pipeline_seconds = round(time.monotonic() - pipeline_started, 2)
    picked = selection.picked_pois
    bucket_counts = {bucket: len(items) for bucket, items in selection.by_bucket.items()}
    photos_present = sum(1 for poi in picked if poi.image_url)
    hidden_gem_count = sum(1 for poi in picked if poi.is_hidden_gem)

    warnings: list[str] = []
    if not skip_images and photos_present < len(picked):
        warnings.append(f"missing_photos ({len(picked) - photos_present}/{len(picked)})")

    return CityRolloutResult(
        slug=bounds.slug,
        name=bounds.name,
        country=bounds.country,
        status="completed",
        ran_docker=scrape.ran_docker,
        scrape_seconds=scrape.elapsed_seconds,
        pipeline_seconds=pipeline_seconds,
        raw_gmaps_rows=scrape.raw_rows,
        selected_total=len(picked),
        bucket_counts=bucket_counts,
        photos_present=photos_present,
        hidden_gem_count=hidden_gem_count,
        db_inserted=db_inserted,
        db_updated=db_updated,
        warnings=warnings,
    )


def resolve_targets(
    *,
    destination: str | None = None,
    batch: int | None = None,
    priority: bool = False,
    next_count: int | None = None,
    run_all: bool = False,
    include_completed: bool = False,
    normalized_dir: Path = DEFAULT_OUTPUT_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    progress: dict[str, Any] | None = None,
) -> list[DestinationBounds]:
    """Resolve the ordered list of destinations to process."""
    if destination:
        slugs = [slug.strip() for slug in destination.split(",") if slug.strip()]
        return [get_destination_bounds(slug) for slug in slugs]

    if batch is not None:
        if batch not in TEAM_BATCHES:
            valid = ", ".join(str(k) for k in sorted(TEAM_BATCHES))
            raise ValueError(f"Unknown --batch {batch}. Valid batches: {valid}.")
        ordered = [get_destination_bounds(slug) for slug in TEAM_BATCHES[batch]]
        if not include_completed:
            ordered = [
                dest
                for dest in ordered
                if not is_city_completed(
                    dest.slug,
                    normalized_dir=normalized_dir,
                    gmaps_dir=gmaps_dir,
                    progress=progress,
                )
            ]
        return ordered

    if priority:
        return [get_destination_bounds(slug) for slug in PRIORITY_SLUGS]

    # Put priority cities first in --next / --all ordering so Model 2 cities land early.
    priority_set = set(PRIORITY_SLUGS)
    ordered = [get_destination_bounds(slug) for slug in PRIORITY_SLUGS] + [
        dest for dest in ALL_DESTINATIONS if dest.slug not in priority_set
    ]

    if not include_completed:
        ordered = [
            dest
            for dest in ordered
            if not is_city_completed(
                dest.slug,
                normalized_dir=normalized_dir,
                gmaps_dir=gmaps_dir,
                progress=progress,
            )
        ]

    if next_count is not None:
        return ordered[: max(0, next_count)]
    if run_all:
        return ordered
    return []


def format_status_table(
    *,
    osm_dir: Path = DEFAULT_OSM_RAW_DIR,
    wikidata_dir: Path = DEFAULT_WIKIDATA_RAW_DIR,
    gmaps_dir: Path = DEFAULT_GMAPS_RAW_DIR,
    normalized_dir: Path = DEFAULT_OUTPUT_DIR,
    progress: dict[str, Any] | None = None,
) -> str:
    """Render a compact rollout status table across all 35 confirmed destinations."""
    lines = [
        f"{'Slug':<22} {'OSM':<4} {'WD':<4} {'GMaps':>6} {'Picked':>6} {'Photos':>7} {'State'}",
        "-" * 74,
    ]
    completed_total = 0
    for dest in ALL_DESTINATIONS:
        has_osm = "yes" if (osm_dir / f"{dest.slug}.json").exists() else "-"
        has_wd = "yes" if (wikidata_dir / f"{dest.slug}.json").exists() else "-"
        gmaps_rows = count_gmaps_rows(gmaps_dir / f"{dest.slug}.jsonl")
        out_path = normalized_dir / f"{dest.slug}.json"
        picked_str = "-"
        photos_str = "-"
        if out_path.exists():
            try:
                payload = json.loads(out_path.read_text(encoding="utf-8"))
                pois = payload.get("pois", [])
                picked_str = str(len(pois))
                photos_str = f"{sum(1 for p in pois if p.get('image_url'))}/{len(pois)}"
            except (OSError, ValueError):
                picked_str = "err"
        done = is_city_completed(
            dest.slug,
            normalized_dir=normalized_dir,
            gmaps_dir=gmaps_dir,
            progress=progress,
        )
        if done:
            completed_total += 1
            state = "done"
        elif progress and dest.slug in progress.get("cities", {}):
            state = str(progress["cities"][dest.slug].get("status", "pending"))
        else:
            state = "pending"
        tag = " [priority]" if dest.slug in PRIORITY_SLUGS else ""
        lines.append(
            f"{dest.slug:<22} {has_osm:<4} {has_wd:<4} "
            f"{gmaps_rows:>6} {picked_str:>6} {photos_str:>7} {state}{tag}"
        )

    lines.append("-" * 74)
    lines.append(f"Completed: {completed_total}/{len(ALL_DESTINATIONS)} destinations")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for automated per-city scraping, enrichment, image upload, and DB load."""
    parser = argparse.ArgumentParser(
        description="Automated per-city Voyage POI rollout (Docker GMaps + OSM/Wikidata + DB)."
    )
    target_group = parser.add_mutually_exclusive_group(required=True)
    target_group.add_argument(
        "--destination",
        help="Single slug or comma-separated slugs (e.g. rome or rome,interlaken).",
    )
    target_group.add_argument(
        "--batch",
        type=int,
        choices=sorted(TEAM_BATCHES),
        help=(
            "Run one of the 4 balanced teammate batches (1-4). "
            "Automatically writes a separate report poi_coverage_report_batchN.{json,md}."
        ),
    )
    target_group.add_argument(
        "--priority",
        action="store_true",
        help="Run the 3 priority cities: rome, palma-de-mallorca, interlaken.",
    )
    target_group.add_argument(
        "--next",
        dest="next_count",
        type=int,
        help="Run the next N incomplete destinations sequentially.",
    )
    target_group.add_argument(
        "--all",
        dest="run_all",
        action="store_true",
        help="Run all remaining incomplete destinations sequentially.",
    )
    target_group.add_argument(
        "--status",
        action="store_true",
        help="Print rollout completion status across all 35 cities and exit.",
    )
    target_group.add_argument(
        "--merge-reports",
        action="store_true",
        help=(
            "Merge all poi_coverage_report*.json files in --report-dir into the "
            "unified poi_coverage_report.{json,md} and exit."
        ),
    )

    parser.add_argument(
        "--report-tag",
        default=None,
        help=(
            "Write coverage reports to poi_coverage_report_<tag>.{json,md} instead of "
            "the shared file so teammates never hit git merge conflicts."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned steps and Docker commands without running scrapes or DB writes.",
    )
    parser.add_argument(
        "--force-scrape",
        action="store_true",
        help="Re-run Docker Google Maps scrape even when a valid .jsonl cache already exists.",
    )
    parser.add_argument(
        "--force-fetch",
        action="store_true",
        help="Re-fetch Overpass and Wikidata payloads even when cached.",
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip Overpass and Wikidata network fetches (use cached files only).",
    )
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Skip downloading and uploading WebP images to Supabase Storage.",
    )
    parser.add_argument(
        "--no-load-db",
        action="store_true",
        help="Skip PostgreSQL upsert (only write local normalized JSON and reports).",
    )
    parser.add_argument(
        "--include-completed",
        action="store_true",
        help="With --next or --all, include cities already marked completed.",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=DEFAULT_COOLDOWN_SECONDS,
        help=(
            "Seconds to pause between consecutive Docker scrapes "
            f"(default: {DEFAULT_COOLDOWN_SECONDS:.0f})."
        ),
    )
    parser.add_argument(
        "--min-gmaps-rows",
        type=int,
        default=DEFAULT_MIN_GMAPS_ROWS,
        help=(
            "Abort batch if a scrape saves fewer than this many rows "
            f"(default: {DEFAULT_MIN_GMAPS_ROWS})."
        ),
    )
    parser.add_argument(
        "--docker-timeout",
        type=int,
        default=DEFAULT_DOCKER_TIMEOUT_SECONDS,
        help=(
            "Timeout in seconds for a single city Docker scrape "
            f"(default: {DEFAULT_DOCKER_TIMEOUT_SECONDS})."
        ),
    )
    parser.add_argument("--database-url", default=None, help="Optional PostgreSQL URL override.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_OSM_RAW_DIR)
    parser.add_argument("--wikidata-dir", type=Path, default=DEFAULT_WIKIDATA_RAW_DIR)
    parser.add_argument("--queries-dir", type=Path, default=DEFAULT_QUERIES_DIR)
    parser.add_argument("--gmaps-dir", type=Path, default=DEFAULT_GMAPS_RAW_DIR)
    parser.add_argument("--normalized-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--progress-path", type=Path, default=DEFAULT_PROGRESS_PATH)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    progress = load_progress(args.progress_path)

    if args.status:
        print(
            format_status_table(
                osm_dir=args.raw_dir,
                wikidata_dir=args.wikidata_dir,
                gmaps_dir=args.gmaps_dir,
                normalized_dir=args.normalized_dir,
                progress=progress,
            )
        )
        return 0

    if args.merge_reports:
        candidates = sorted(args.report_dir.glob("poi_coverage_report*.json"))
        report = merge_coverage_reports(candidates)
        json_path, md_path = write_coverage_reports(report, report_dir=args.report_dir)
        summary = report["summary"]
        print(
            f"Merged {len(candidates)} report(s) -> {json_path} and {md_path} "
            f"({summary['imported_destinations']}/{summary['total_destinations']} destinations, "
            f"{summary['total_usable_pois']} POIs)"
        )
        return 0

    effective_report_tag = args.report_tag or (
        f"batch{args.batch}" if args.batch is not None else None
    )

    targets = resolve_targets(
        destination=args.destination,
        batch=args.batch,
        priority=args.priority,
        next_count=args.next_count,
        run_all=args.run_all,
        include_completed=args.include_completed,
        normalized_dir=args.normalized_dir,
        gmaps_dir=args.gmaps_dir,
        progress=progress,
    )
    if not targets:
        LOGGER.info("No destinations left to process.")
        return 0

    if args.dry_run:
        report_json, report_md = report_filenames(args.report_dir, report_tag=effective_report_tag)
        print(f"Dry run for {len(targets)} destination(s):")
        print(f"  Report output: {report_json.name} & {report_md.name}")
        for index, dest in enumerate(targets, start=1):
            gmaps_path = args.gmaps_dir / f"{dest.slug}.jsonl"
            existing_rows = count_gmaps_rows(gmaps_path)
            will_scrape = args.force_scrape or existing_rows < args.min_gmaps_rows
            cmd = shlex.join(
                build_docker_command(dest, queries_dir=args.queries_dir, raw_dir=args.gmaps_dir)
            )
            scrape_note = (
                f"RUN Docker -> {cmd}"
                if will_scrape
                else f"REUSE cached ({existing_rows} rows)"
            )
            print(f"  [{index}/{len(targets)}] {dest.name} ({dest.slug})")
            print(f"       1. GMaps: {scrape_note}")
            print(
                f"       2. Pipeline: fetch={'no' if args.skip_fetch else 'yes'}, "
                f"images={'no' if args.skip_images else 'yes'}, "
                f"load_db={'no' if args.no_load_db else 'yes'}"
            )
        return 0

    needs_docker = any(
        args.force_scrape
        or count_gmaps_rows(args.gmaps_dir / f"{dest.slug}.jsonl") < args.min_gmaps_rows
        for dest in targets
    )
    if needs_docker:
        check_docker_ready()

    results: list[CityRolloutResult] = []
    for index, dest in enumerate(targets, start=1):
        LOGGER.info("=== [%s/%s] Starting %s (%s) ===", index, len(targets), dest.name, dest.slug)
        try:
            result = rollout_single_destination(
                dest,
                osm_dir=args.raw_dir,
                wikidata_dir=args.wikidata_dir,
                queries_dir=args.queries_dir,
                gmaps_dir=args.gmaps_dir,
                normalized_dir=args.normalized_dir,
                report_dir=args.report_dir,
                report_tag=effective_report_tag,
                force_scrape=args.force_scrape,
                force_fetch=args.force_fetch,
                skip_fetch=args.skip_fetch,
                skip_images=args.skip_images,
                load_db=not args.no_load_db,
                database_url=args.database_url,
                min_gmaps_rows=args.min_gmaps_rows,
                docker_timeout=args.docker_timeout,
            )
        except RolloutBlockedError as exc:
            LOGGER.error("ABORTED on %s: %s", dest.slug, exc)
            progress["cities"][dest.slug] = {
                "slug": dest.slug,
                "status": "blocked_or_failed",
                "error": str(exc),
                "finished_at": datetime.now(UTC).isoformat(),
            }
            save_progress(progress, args.progress_path)
            return 2

        results.append(result)
        progress["cities"][dest.slug] = asdict(result)
        save_progress(progress, args.progress_path)

        b = result.bucket_counts
        LOGGER.info(
            "DONE %s: picked=%s (sights=%s rest=%s cafes=%s night=%s) "
            "photos=%s/%s gems=%s db=+%s/~%s (scrape=%.0fs pipe=%.0fs)",
            dest.slug,
            result.selected_total,
            b.get("sights", 0),
            b.get("restaurant", 0),
            b.get("cafe", 0),
            b.get("nightlife", 0),
            result.photos_present,
            result.selected_total,
            result.hidden_gem_count,
            result.db_inserted,
            result.db_updated,
            result.scrape_seconds,
            result.pipeline_seconds,
        )
        for warning in result.warnings:
            LOGGER.warning("  [%s] %s", dest.slug, warning)

        # Pause politely only when we just ran Docker and another city still needs Docker.
        remaining = targets[index:]
        next_needs_docker = bool(remaining) and (
            args.force_scrape
            or count_gmaps_rows(args.gmaps_dir / f"{remaining[0].slug}.jsonl") < args.min_gmaps_rows
        )
        if result.ran_docker and next_needs_docker and args.cooldown > 0:
            LOGGER.info("Cooling down %.0fs before next Google Maps scrape...", args.cooldown)
            time.sleep(args.cooldown)

    LOGGER.info("Rollout batch complete: %s/%s destinations succeeded.", len(results), len(targets))
    return 0


if __name__ == "__main__":
    sys.exit(main())
