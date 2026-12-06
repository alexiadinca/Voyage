"""Coverage validation, curated mix reporting, and eligibility rules (VOY-18 / VOY-66).

Reports per-destination bucket fill against caps, price mix, hidden-gem share, 29-tag
coverage, missing images/opening hours, dropped candidate reasons, and catalog score
cross-checks, while preserving the >= 30 usable POIs across >= 3 categories eligibility rule.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from data.importers.destination_bounds import ALL_DESTINATIONS
from data.normalization.place_tagger import load_canonical_tag_ids
from data.normalization.poi_normalizer import DEFAULT_OUTPUT_DIR, PRIMARY_CATEGORIES
from data.selection.quota_selector import DEFAULT_BUCKET_CAPS, MIN_PER_TAG

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEED_DESTINATIONS_PATH = REPO_ROOT / "data" / "seed" / "destinations_v1.json"
DEFAULT_REPORT_DIR = Path(__file__).resolve().parent
MIN_USABLE_POIS_FOR_ELIGIBILITY = 30
MIN_CATEGORIES_FOR_ELIGIBILITY = 3
CATALOG_CROSS_CHECK_MIN_SCORE = 0.80
CATALOG_CROSS_CHECK_MIN_FILL = 0.50

CURATED_SOURCE_ATTRIBUTION = (
    "Data © OpenStreetMap contributors (ODbL); food and nightlife via Google Maps"
)

SIGHT_CATEGORIES: frozenset[str] = frozenset(
    {"museum", "landmark", "park", "nature", "adventure", "entertainment"}
)
GOOGLE_BUCKET_NAMES: tuple[str, ...] = ("restaurant", "cafe", "nightlife")
ALL_BUCKET_NAMES: tuple[str, ...] = ("sights", "restaurant", "cafe", "nightlife")

# Default demonstration destinations prioritized for manual spot checks (Spec §4.3, VOY-18).
DEFAULT_DEMO_DESTINATIONS: dict[str, dict[str, Any]] = {
    "bucharest": {
        "status": "verified",
        "notes": (
            "Spot-checked 2026-12-01: verified Palace of the Parliament (relation/2230391), "
            "Royal Palace (way/232472401), The Old Court Princely Palace (way/658220894), "
            "plus 98 museums, 149 parks, and 924 restaurants."
        ),
    },
    "paris": {
        "status": "verified",
        "notes": (
            "Spot-checked 2026-12-01: verified Louvre Museum (relation/7515426), "
            "Eiffel Tower (way/5013364), Arc de Triomphe (way/226413508), and "
            "Museum of Orsay (way/63178753), plus 710 museums and 1,088 parks."
        ),
    },
    "rome": {
        "status": "verified",
        "notes": (
            "Spot-checked 2026-12-01: verified Colosseum (relation/1834818), "
            "Pantheon (relation/3374342), and Trevi Fountain (relation/13448560), "
            "plus 171 museums, 346 parks, and 2,457 restaurants."
        ),
    },
}


@lru_cache(maxsize=2)
def load_catalog_scores_map(
    seed_path: Path = DEFAULT_SEED_DESTINATIONS_PATH,
) -> dict[str, dict[str, float]]:
    """Load per-destination interest scores from data/seed/destinations_v1.json."""
    if not seed_path.exists():
        return {}
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    entries = raw["destinations"] if isinstance(raw, dict) else raw
    result: dict[str, dict[str, float]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        features = entry.get("features", {})
        scores = features.get("interest_scores", {}) if isinstance(features, dict) else {}
        if isinstance(slug, str) and isinstance(scores, dict):
            result[slug] = {
                str(k): float(v)
                for k, v in scores.items()
                if isinstance(v, (int, float))
            }
    return result


def _bucket_for_poi(poi: dict[str, Any]) -> str | None:
    cat = str(poi.get("category", "")).lower()
    if cat in GOOGLE_BUCKET_NAMES:
        return cat
    if cat in SIGHT_CATEGORIES:
        return "sights"
    return None


def _compute_bucket_stats(pois: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {name: [] for name in ALL_BUCKET_NAMES}
    for poi in pois:
        bucket = _bucket_for_poi(poi)
        if bucket is not None:
            grouped[bucket].append(poi)

    stats: dict[str, dict[str, Any]] = {}
    for bucket in ALL_BUCKET_NAMES:
        items = grouped[bucket]
        cap = DEFAULT_BUCKET_CAPS[bucket]
        count = len(items)
        hidden = sum(1 for item in items if bool(item.get("is_hidden_gem")))
        stats[bucket] = {
            "count": count,
            "cap": cap,
            "short": count < cap,
            "fill_ratio": round(count / cap, 4) if cap > 0 else 0.0,
            "hidden_gem_count": hidden,
            "hidden_gem_share": round(hidden / count, 4) if count > 0 else 0.0,
        }
    return stats


def _compute_catalog_warnings(
    destination_slug: str,
    buckets: dict[str, dict[str, Any]],
    catalog_scores: dict[str, float] | None,
) -> list[str]:
    if not catalog_scores:
        return []
    warnings: list[str] = []
    nightlife_score = catalog_scores.get("nightlife", 0.0)
    nightlife_fill = buckets["nightlife"]["fill_ratio"]
    if (
        nightlife_score >= CATALOG_CROSS_CHECK_MIN_SCORE
        and nightlife_fill < CATALOG_CROSS_CHECK_MIN_FILL
    ):
        warnings.append(
            f"{destination_slug}: nightlife score is {nightlife_score:.2f} "
            f"but nightlife bucket has {buckets['nightlife']['count']}/"
            f"{buckets['nightlife']['cap']} places (< 50%)."
        )

    gastronomy_score = catalog_scores.get("gastronomy", 0.0)
    restaurant_fill = buckets["restaurant"]["fill_ratio"]
    if (
        gastronomy_score >= CATALOG_CROSS_CHECK_MIN_SCORE
        and restaurant_fill < CATALOG_CROSS_CHECK_MIN_FILL
    ):
        warnings.append(
            f"{destination_slug}: gastronomy score is {gastronomy_score:.2f} "
            f"but restaurant bucket has {buckets['restaurant']['count']}/"
            f"{buckets['restaurant']['cap']} places (< 50%)."
        )
    return warnings


def evaluate_destination_coverage(
    destination_slug: str,
    destination_name: str,
    country: str,
    primary_category: str,
    pois: list[dict[str, Any]],
    *,
    raw_count: int = 0,
    exact_duplicates_removed: int = 0,
    near_duplicates_removed: int = 0,
    rejected_counts: dict[str, int] | None = None,
    dropped_counts: dict[str, int] | None = None,
    last_imported_at: str | None = None,
    manual_check: dict[str, Any] | None = None,
    catalog_scores: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute curated mix metrics, catalog cross-checks, and planning eligibility."""
    usable_count = len(pois)
    counter = Counter(poi["category"] for poi in pois)
    category_counts = {category: int(counter.get(category, 0)) for category in PRIMARY_CATEGORIES}
    distinct_categories = sum(1 for count in category_counts.values() if count > 0)

    eligible = (
        usable_count >= MIN_USABLE_POIS_FOR_ELIGIBILITY
        and distinct_categories >= MIN_CATEGORIES_FOR_ELIGIBILITY
    )

    with_opening_hours = sum(1 for poi in pois if poi.get("opening_hours"))
    with_website = sum(1 for poi in pois if poi.get("website"))
    with_description = sum(1 for poi in pois if poi.get("description"))
    with_known_price = sum(1 for poi in pois if poi.get("admission_cost_eur") is not None)
    with_image = sum(1 for poi in pois if poi.get("image_url"))
    without_image = usable_count - with_image
    without_opening_hours = usable_count - with_opening_hours

    buckets = _compute_bucket_stats(pois)

    canonical_tags = load_canonical_tag_ids()
    tag_counter: Counter[str] = Counter()
    for poi in pois:
        raw_tags = poi.get("interest_tags") or []
        if isinstance(raw_tags, list):
            for tag in set(raw_tags):
                tag_counter[str(tag)] += 1
    tag_counts = {tag_id: int(tag_counter.get(tag_id, 0)) for tag_id in canonical_tags}
    short_tags = [tag_id for tag_id in canonical_tags if tag_counts[tag_id] < MIN_PER_TAG]

    resolved_scores = (
        catalog_scores
        if catalog_scores is not None
        else load_catalog_scores_map().get(destination_slug)
    )
    catalog_warnings = (
        _compute_catalog_warnings(destination_slug, buckets, resolved_scores)
        if usable_count > 0
        else []
    )

    merged_dropped = dict(dropped_counts if dropped_counts is not None else (rejected_counts or {}))

    sample_names: list[str] = []
    for preferred_category in ("landmark", "museum", "park", "nature", "restaurant"):
        for poi in pois:
            if poi["category"] == preferred_category and poi["name"] not in sample_names:
                sample_names.append(poi["name"])
                break
        if len(sample_names) >= 5:
            break
    if not sample_names:
        sample_names = [poi["name"] for poi in pois[:5]]

    manual_info = manual_check or DEFAULT_DEMO_DESTINATIONS.get(
        destination_slug,
        {"status": "pending", "notes": ""},
    )

    return {
        "destination_slug": destination_slug,
        "destination_name": destination_name,
        "country": country,
        "primary_category": primary_category,
        "raw_count": raw_count,
        "usable_poi_count": usable_count,
        "distinct_category_count": distinct_categories,
        "eligible_for_full_planning": eligible,
        "category_counts": category_counts,
        "buckets": buckets,
        "short_buckets": [name for name in ALL_BUCKET_NAMES if buckets[name]["short"]],
        "tag_counts": tag_counts,
        "short_tags": short_tags,
        "missing_fields": {
            "without_image": without_image,
            "without_image_share": round(without_image / usable_count, 4) if usable_count else 0.0,
            "without_opening_hours": without_opening_hours,
            "without_opening_hours_share": (
                round(without_opening_hours / usable_count, 4) if usable_count else 0.0
            ),
        },
        "dropped_counts": merged_dropped,
        "catalog_warnings": catalog_warnings,
        "duplicates_removed": {
            "exact": exact_duplicates_removed,
            "near": near_duplicates_removed,
        },
        "rejected_counts": rejected_counts or merged_dropped,
        "completeness": {
            "with_opening_hours": with_opening_hours,
            "with_website": with_website,
            "with_description": with_description,
            "with_known_admission_cost": with_known_price,
            "with_image": with_image,
        },
        "sample_pois": sample_names,
        "manual_verification": {
            "is_demo_destination": destination_slug in DEFAULT_DEMO_DESTINATIONS,
            "status": manual_info.get("status", "pending"),
            "notes": manual_info.get("notes", ""),
        },
        "last_imported_at": last_imported_at or datetime.now(UTC).isoformat(),
    }


def build_coverage_report(
    normalized_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    manual_overrides: dict[str, dict[str, Any]] | None = None,
    existing_report_path: Path | None = None,
) -> dict[str, Any]:
    """Build the full 35-destination curated coverage and eligibility report."""
    overrides = manual_overrides or {}
    existing_by_slug: dict[str, dict[str, Any]] = {}
    if existing_report_path is not None and existing_report_path.exists():
        existing_data = json.loads(existing_report_path.read_text(encoding="utf-8"))
        existing_by_slug = {
            row["destination_slug"]: row
            for row in existing_data.get("destinations", [])
            if isinstance(row, dict) and "destination_slug" in row
        }

    destinations_report: list[dict[str, Any]] = []

    for bounds in ALL_DESTINATIONS:
        norm_path = normalized_dir / f"{bounds.slug}.json"
        if norm_path.exists():
            payload = json.loads(norm_path.read_text(encoding="utf-8"))
            entry = evaluate_destination_coverage(
                destination_slug=bounds.slug,
                destination_name=bounds.name,
                country=bounds.country,
                primary_category=bounds.primary_category,
                pois=payload.get("pois", []),
                raw_count=int(payload.get("raw_count", 0)),
                exact_duplicates_removed=int(payload.get("exact_duplicates_removed", 0)),
                near_duplicates_removed=int(payload.get("near_duplicates_removed", 0)),
                rejected_counts=payload.get("rejected_counts"),
                dropped_counts=payload.get("dropped_counts"),
                last_imported_at=payload.get("selected_at") or payload.get("normalized_at"),
                manual_check=overrides.get(bounds.slug),
            )
        elif (
            bounds.slug in existing_by_slug
            and int(existing_by_slug[bounds.slug].get("usable_poi_count", 0)) > 0
        ):
            entry = dict(existing_by_slug[bounds.slug])
            entry["destination_name"] = bounds.name
            entry["country"] = bounds.country
            entry["primary_category"] = bounds.primary_category
            if bounds.slug in overrides:
                manual_info = overrides[bounds.slug]
                entry["manual_verification"] = {
                    "is_demo_destination": bounds.slug in DEFAULT_DEMO_DESTINATIONS,
                    "status": manual_info.get("status", "pending"),
                    "notes": manual_info.get("notes", ""),
                }
        else:
            entry = evaluate_destination_coverage(
                destination_slug=bounds.slug,
                destination_name=bounds.name,
                country=bounds.country,
                primary_category=bounds.primary_category,
                pois=[],
                manual_check=overrides.get(bounds.slug),
            )
        destinations_report.append(entry)

    eligible_count = sum(1 for row in destinations_report if row["eligible_for_full_planning"])
    imported_count = sum(1 for row in destinations_report if row["usable_poi_count"] > 0)
    total_pois = sum(row["usable_poi_count"] for row in destinations_report)
    demo_checks = [
        row for row in destinations_report if row["manual_verification"]["is_demo_destination"]
    ]
    all_warnings = [
        warning
        for row in destinations_report
        for warning in row.get("catalog_warnings", [])
    ]

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "source_attribution": CURATED_SOURCE_ATTRIBUTION,
        "eligibility_rules": {
            "min_usable_pois": MIN_USABLE_POIS_FOR_ELIGIBILITY,
            "min_distinct_categories": MIN_CATEGORIES_FOR_ELIGIBILITY,
        },
        "bucket_caps": dict(DEFAULT_BUCKET_CAPS),
        "summary": {
            "total_destinations": len(destinations_report),
            "imported_destinations": imported_count,
            "eligible_destinations": eligible_count,
            "ineligible_destinations": len(destinations_report) - eligible_count,
            "total_usable_pois": total_pois,
            "catalog_warning_count": len(all_warnings),
            "demo_destinations_count": len(demo_checks),
            "demo_destinations_verified": sum(
                1 for row in demo_checks if row["manual_verification"]["status"] == "verified"
            ),
        },
        "catalog_warnings": all_warnings,
        "destinations": destinations_report,
    }


def _fmt_pct(value: float) -> str:
    return f"{round(value * 100)}%"


def render_markdown_report(report: dict[str, Any]) -> str:
    """Render the curated POI coverage and quality report as Markdown."""
    summary = report["summary"]
    rules = report["eligibility_rules"]
    min_pois = rules["min_usable_pois"]
    min_cats = rules["min_distinct_categories"]
    imported = summary["imported_destinations"]
    eligible = summary["eligible_destinations"]
    total_dests = summary["total_destinations"]

    lines: list[str] = [
        "# Voyage Curated POI Coverage & Quality Report (VOY-18 / VOY-66)",
        "",
        f"- **Generated at:** `{report['generated_at']}`",
        f"- **Attribution:** {report['source_attribution']}",
        f"- **Eligibility threshold:** >= {min_pois} usable POIs across >= {min_cats} categories",
        f"- **Imported destinations:** {imported} / {total_dests}",
        f"- **Eligible for full planning:** {eligible} / {total_dests}",
        f"- **Total curated POIs:** {summary['total_usable_pois']}",
        f"- **Catalog cross-check warnings:** {summary.get('catalog_warning_count', 0)}",
        "",
        "## Bucket Fill & Completeness by Destination",
        "",
        "| Destination | Total | Eligible | Sights /85 | Rest /60 | Cafes /25 | Night /30 | "
        "No Image | No Hours | Short Tags |",
        "|---|---:|:---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for row in report["destinations"]:
        eligible_label = "Yes" if row["eligible_for_full_planning"] else "No"
        buckets = row.get("buckets")
        if buckets:
            s_cnt = buckets["sights"]["count"]
            r_cnt = buckets["restaurant"]["count"]
            c_cnt = buckets["cafe"]["count"]
            n_cnt = buckets["nightlife"]["count"]
        else:
            cats = row["category_counts"]
            s_cnt = sum(cats.get(c, 0) for c in SIGHT_CATEGORIES)
            r_cnt = cats.get("restaurant", 0)
            c_cnt = cats.get("cafe", 0)
            n_cnt = cats.get("nightlife", 0)

        missing = row.get("missing_fields", {})
        no_img = missing.get("without_image", "—")
        no_hrs = missing.get("without_opening_hours", "—")
        short_tags_cnt = len(row.get("short_tags", [])) if "short_tags" in row else "—"

        lines.append(
            f"| {row['destination_name']} | {row['usable_poi_count']} | {eligible_label} "
            f"| {s_cnt} | {r_cnt} | {c_cnt} | {n_cnt} "
            f"| {no_img} | {no_hrs} | {short_tags_cnt} |"
        )

    warnings = report.get("catalog_warnings", [])
    lines.extend(["", "## Catalog Cross-Check Warnings", ""])
    if warnings:
        for warning in warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("None.")

    lines.extend(
        [
            "",
            "## Manual Verification Checks (Demo Destinations)",
            "",
            "| Destination | Status | Usable POIs | Sample POIs | Notes |",
            "|---|---|---:|---|---|",
        ]
    )
    for row in report["destinations"]:
        manual = row["manual_verification"]
        if manual["is_demo_destination"] or manual["status"] == "verified":
            samples = ", ".join(row["sample_pois"][:3]) if row["sample_pois"] else "—"
            lines.append(
                f"| {row['destination_name']} | {manual['status']} | {row['usable_poi_count']} "
                f"| {samples} | {manual['notes']} |"
            )

    lines.append("")
    return "\n".join(lines)


_REPORT_TAG_RE = re.compile(r"[^a-z0-9_-]+")


def sanitize_report_tag(report_tag: str) -> str:
    """Normalize a report tag into a safe filename suffix (e.g. 'Batch 2' -> 'batch_2')."""
    cleaned = _REPORT_TAG_RE.sub("_", report_tag.strip().lower()).strip("_-")
    if not cleaned:
        raise ValueError("report_tag must contain at least one letter or digit.")
    return cleaned


def report_filenames(
    report_dir: Path = DEFAULT_REPORT_DIR,
    *,
    report_tag: str | None = None,
) -> tuple[Path, Path]:
    """Return the (json_path, md_path) for the shared report or a tagged teammate report."""
    if report_tag:
        suffix = f"_{sanitize_report_tag(report_tag)}"
    else:
        suffix = ""
    return (
        report_dir / f"poi_coverage_report{suffix}.json",
        report_dir / f"poi_coverage_report{suffix}.md",
    )


def merge_coverage_reports(
    report_paths: list[Path],
    *,
    manual_overrides: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Merge multiple coverage JSON reports into one unified 35-destination report."""
    merged_by_slug: dict[str, dict[str, Any]] = {}
    for path in report_paths:
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in payload.get("destinations", []):
            slug = row.get("destination_slug")
            if not slug or int(row.get("usable_poi_count", 0)) <= 0:
                continue
            existing = merged_by_slug.get(slug)
            if existing is None:
                merged_by_slug[slug] = dict(row)
                continue
            new_ts = str(row.get("last_imported_at") or "")
            old_ts = str(existing.get("last_imported_at") or "")
            if new_ts >= old_ts:
                merged_by_slug[slug] = dict(row)

    overrides = manual_overrides or {}
    destinations_report: list[dict[str, Any]] = []
    for bounds in ALL_DESTINATIONS:
        if bounds.slug in merged_by_slug:
            entry = dict(merged_by_slug[bounds.slug])
            entry["destination_name"] = bounds.name
            entry["country"] = bounds.country
            entry["primary_category"] = bounds.primary_category
            if bounds.slug in overrides:
                manual_info = overrides[bounds.slug]
                entry["manual_verification"] = {
                    "is_demo_destination": bounds.slug in DEFAULT_DEMO_DESTINATIONS,
                    "status": manual_info.get("status", "pending"),
                    "notes": manual_info.get("notes", ""),
                }
        else:
            entry = evaluate_destination_coverage(
                destination_slug=bounds.slug,
                destination_name=bounds.name,
                country=bounds.country,
                primary_category=bounds.primary_category,
                pois=[],
                manual_check=overrides.get(bounds.slug),
            )
        destinations_report.append(entry)

    eligible_count = sum(1 for row in destinations_report if row["eligible_for_full_planning"])
    imported_count = sum(1 for row in destinations_report if row["usable_poi_count"] > 0)
    total_pois = sum(row["usable_poi_count"] for row in destinations_report)
    demo_checks = [
        row for row in destinations_report if row["manual_verification"]["is_demo_destination"]
    ]
    all_warnings = [
        warning
        for row in destinations_report
        for warning in row.get("catalog_warnings", [])
    ]

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "source_attribution": CURATED_SOURCE_ATTRIBUTION,
        "eligibility_rules": {
            "min_usable_pois": MIN_USABLE_POIS_FOR_ELIGIBILITY,
            "min_distinct_categories": MIN_CATEGORIES_FOR_ELIGIBILITY,
        },
        "bucket_caps": dict(DEFAULT_BUCKET_CAPS),
        "summary": {
            "total_destinations": len(destinations_report),
            "imported_destinations": imported_count,
            "eligible_destinations": eligible_count,
            "ineligible_destinations": len(destinations_report) - eligible_count,
            "total_usable_pois": total_pois,
            "catalog_warning_count": len(all_warnings),
            "demo_destinations_count": len(demo_checks),
            "demo_destinations_verified": sum(
                1 for row in demo_checks if row["manual_verification"]["status"] == "verified"
            ),
        },
        "catalog_warnings": all_warnings,
        "destinations": destinations_report,
    }


def write_coverage_reports(
    report: dict[str, Any],
    *,
    report_dir: Path = DEFAULT_REPORT_DIR,
    report_tag: str | None = None,
) -> tuple[Path, Path]:
    """Write JSON and Markdown coverage reports to disk."""
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = report_filenames(report_dir, report_tag=report_tag)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown_report(report), encoding="utf-8")
    return json_path, md_path


def main() -> None:
    """CLI entrypoint for generating or merging coverage and quality reports."""
    parser = argparse.ArgumentParser(description="Generate Voyage curated POI coverage report.")
    parser.add_argument("--normalized-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument(
        "--report-tag",
        default=None,
        help="Optional filename suffix (e.g. batch2 -> poi_coverage_report_batch2.{json,md}).",
    )
    parser.add_argument(
        "--merge-reports",
        action="store_true",
        help="Merge poi_coverage_report*.json in --report-dir into poi_coverage_report.{json,md}.",
    )
    parser.add_argument(
        "--existing-report",
        type=Path,
        default=None,
        help="Optional existing poi_coverage_report.json to preserve entries lacking local files.",
    )
    args = parser.parse_args()

    if args.merge_reports:
        candidates = sorted(args.report_dir.glob("poi_coverage_report*.json"))
        report = merge_coverage_reports(candidates)
        json_path, md_path = write_coverage_reports(report, report_dir=args.report_dir)
        print(
            f"Merged {len(candidates)} report(s) -> {json_path} and {md_path} "
            f"({report['summary']['imported_destinations']}/"
            f"{report['summary']['total_destinations']} destinations)"
        )
        return

    report = build_coverage_report(
        normalized_dir=args.normalized_dir,
        existing_report_path=args.existing_report,
    )
    json_path, md_path = write_coverage_reports(
        report,
        report_dir=args.report_dir,
        report_tag=args.report_tag,
    )
    print(f"Wrote coverage reports: {json_path} and {md_path}")


if __name__ == "__main__":
    main()
