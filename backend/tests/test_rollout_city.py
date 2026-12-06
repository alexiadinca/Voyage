"""Offline unit tests for the automated per-city rollout runner (VOY-140)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.importers.destination_bounds import ALL_DESTINATIONS, get_destination_bounds  # noqa: E402
from data.importers.rollout_city import (  # noqa: E402
    PRIORITY_SLUGS,
    TEAM_BATCHES,
    RolloutBlockedError,
    check_docker_ready,
    detect_block_signal,
    format_status_table,
    is_city_completed,
    load_progress,
    main,
    resolve_targets,
    rollout_single_destination,
    run_docker_scrape,
    save_progress,
)
from data.validation.coverage_report import (  # noqa: E402
    build_coverage_report,
    merge_coverage_reports,
    report_filenames,
    write_coverage_reports,
)


def _write_fake_jsonl(path: Path, count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps({"title": f"Place {idx}", "cid": str(idx), "review_rating": 4.6})
        for idx in range(count)
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_detect_block_signal() -> None:
    assert detect_block_signal("scrape completed cleanly with 312 places") is None
    assert detect_block_signal("redirected to google.com/sorry/index") == "sorry/index"
    assert detect_block_signal("Detected CAPTCHA challenge") == "CAPTCHA"
    assert detect_block_signal("HTTP 429 Too Many Requests") is not None


def test_check_docker_ready_reports_daemon_failure() -> None:
    def failing_run(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["docker", "info"],
            returncode=1,
            stdout="",
            stderr="Cannot connect to the Docker daemon",
        )

    with pytest.raises(RolloutBlockedError, match="Docker is not ready"):
        check_docker_ready(run_fn=failing_run)


def test_run_docker_scrape_reuses_valid_cache_without_calling_docker(tmp_path: Path) -> None:
    bounds = get_destination_bounds("rome")
    queries_dir = tmp_path / "queries"
    gmaps_dir = tmp_path / "gmaps"
    _write_fake_jsonl(gmaps_dir / "rome.jsonl", 45)

    called = False

    def fake_run(*_args, **_kwargs):
        nonlocal called
        called = True
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    outcome = run_docker_scrape(
        bounds,
        queries_dir=queries_dir,
        gmaps_dir=gmaps_dir,
        min_rows=20,
        run_fn=fake_run,
    )

    assert not called
    assert outcome.ran_docker is False
    assert outcome.raw_rows == 45
    assert (queries_dir / "rome.txt").exists()


def test_run_docker_scrape_executes_and_validates_rows(tmp_path: Path) -> None:
    bounds = get_destination_bounds("rome")
    queries_dir = tmp_path / "queries"
    gmaps_dir = tmp_path / "gmaps"
    seen_cmd: list[str] = []

    def fake_run(cmd, **_kwargs):
        seen_cmd.extend(cmd)
        _write_fake_jsonl(gmaps_dir / "rome.jsonl", 30)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="done", stderr="")

    outcome = run_docker_scrape(
        bounds,
        queries_dir=queries_dir,
        gmaps_dir=gmaps_dir,
        min_rows=20,
        run_fn=fake_run,
    )

    assert outcome.ran_docker is True
    assert outcome.raw_rows == 30
    assert "gosom/google-maps-scraper" in seen_cmd
    assert "/out/rome.jsonl" in seen_cmd


def test_run_docker_scrape_aborts_on_captcha_or_low_rows(tmp_path: Path) -> None:
    bounds = get_destination_bounds("rome")
    queries_dir = tmp_path / "queries"
    gmaps_dir = tmp_path / "gmaps"

    def captcha_run(cmd, **_kwargs):
        _write_fake_jsonl(gmaps_dir / "rome.jsonl", 50)
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="unusual traffic detected",
            stderr="",
        )

    with pytest.raises(RolloutBlockedError, match="unusual traffic"):
        run_docker_scrape(
            bounds,
            queries_dir=queries_dir,
            gmaps_dir=gmaps_dir,
            force_scrape=True,
            run_fn=captcha_run,
        )

    def empty_run(cmd, **_kwargs):
        _write_fake_jsonl(gmaps_dir / "rome.jsonl", 3)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="ok", stderr="")

    with pytest.raises(RolloutBlockedError, match="only 3 rows"):
        run_docker_scrape(
            bounds,
            queries_dir=queries_dir,
            gmaps_dir=gmaps_dir,
            force_scrape=True,
            min_rows=20,
            run_fn=empty_run,
        )


def test_resolve_targets_prioritizes_and_skips_completed(tmp_path: Path) -> None:
    norm_dir = tmp_path / "output"
    gmaps_dir = tmp_path / "gmaps"
    norm_dir.mkdir(parents=True)
    _write_fake_jsonl(gmaps_dir / "rome.jsonl", 40)
    (norm_dir / "rome.json").write_text(
        json.dumps({"usable_count": 200, "pois": []}),
        encoding="utf-8",
    )

    assert is_city_completed("rome", normalized_dir=norm_dir, gmaps_dir=gmaps_dir)

    next_two = resolve_targets(next_count=2, normalized_dir=norm_dir, gmaps_dir=gmaps_dir)
    assert [d.slug for d in next_two] == ["palma-de-mallorca", "interlaken"]

    priority = resolve_targets(priority=True, normalized_dir=norm_dir, gmaps_dir=gmaps_dir)
    assert tuple(d.slug for d in priority) == PRIORITY_SLUGS


def test_progress_roundtrip_and_cli_status_and_dry_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    progress_path = tmp_path / "rollout_progress.json"
    save_progress({"cities": {"bucharest": {"status": "completed"}}}, progress_path)
    loaded = load_progress(progress_path)
    assert loaded["cities"]["bucharest"]["status"] == "completed"

    table = format_status_table(
        osm_dir=tmp_path / "osm",
        wikidata_dir=tmp_path / "wd",
        gmaps_dir=tmp_path / "gmaps",
        normalized_dir=tmp_path / "out",
        progress=loaded,
    )
    assert "Completed: 1/35 destinations" in table
    assert "rome" in table

    exit_code = main(
        [
            "--priority",
            "--dry-run",
            "--raw-dir",
            str(tmp_path / "osm"),
            "--wikidata-dir",
            str(tmp_path / "wd"),
            "--queries-dir",
            str(tmp_path / "queries"),
            "--gmaps-dir",
            str(tmp_path / "gmaps"),
            "--normalized-dir",
            str(tmp_path / "out"),
            "--report-dir",
            str(tmp_path / "report"),
            "--progress-path",
            str(progress_path),
        ]
    )
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Dry run for 3 destination(s)" in out
    assert "rome" in out
    assert "palma-de-mallorca" in out
    assert "interlaken" in out


def test_rollout_single_destination_end_to_end_from_cache(tmp_path: Path) -> None:
    bounds = get_destination_bounds("rome")
    osm_dir = tmp_path / "osm"
    wd_dir = tmp_path / "wd"
    queries_dir = tmp_path / "queries"
    gmaps_dir = tmp_path / "gmaps"
    norm_dir = tmp_path / "out"
    report_dir = tmp_path / "report"

    osm_dir.mkdir(parents=True)
    wd_dir.mkdir(parents=True)
    (osm_dir / "rome.json").write_text(
        json.dumps(
            {
                "destination_slug": "rome",
                "elements": [
                    {
                        "type": "way",
                        "id": 1001,
                        "center": {"lat": 41.8902, "lon": 12.4922},
                        "tags": {
                            "name": "Colosseum",
                            "historic": "monument",
                            "wikidata": "Q10285",
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (wd_dir / "rome.json").write_text(
        json.dumps(
            {
                "resolved_wikipedia_qids": {},
                "entities": {
                    "Q10285": {
                        "sitelinks": {"enwiki": {"title": "Colosseum"}},
                        "edition_count": 120,
                        "p31_ids": ["Q4989906"],
                        "image_filename": None,
                    }
                },
                "p31_labels": {"Q4989906": "monument"},
            }
        ),
        encoding="utf-8",
    )
    gmaps_dir.mkdir(parents=True)
    rows = [
        {
            "title": f"Trattoria {idx}",
            "cid": f"cid-{idx}",
            "category": "Italian restaurant",
            "categories": ["Italian restaurant"],
            "review_rating": 4.7,
            "review_count": 250 + idx,
            "latitude": 41.89 + idx * 0.001,
            "longitude": 12.49 + idx * 0.001,
            "link": f"https://maps.google.com/?cid={idx}",
        }
        for idx in range(25)
    ]
    (gmaps_dir / "rome.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )

    result = rollout_single_destination(
        bounds,
        osm_dir=osm_dir,
        wikidata_dir=wd_dir,
        queries_dir=queries_dir,
        gmaps_dir=gmaps_dir,
        normalized_dir=norm_dir,
        report_dir=report_dir,
        skip_fetch=True,
        skip_images=True,
        load_db=False,
        min_gmaps_rows=20,
    )

    assert result.status == "completed"
    assert result.ran_docker is False
    assert result.bucket_counts["sights"] == 1
    assert result.bucket_counts["restaurant"] == 25
    assert result.selected_total == 26
    assert result.warnings == []
    assert (report_dir / "poi_coverage_report.json").exists()


def test_team_batches_partition_remaining_31_destinations_cleanly() -> None:
    already_live = {"bucharest", "rome", "palma-de-mallorca", "interlaken"}
    all_batch_slugs = [slug for batch in TEAM_BATCHES.values() for slug in batch]

    # Zero duplicates across batches and zero overlap with already-live destinations.
    assert [len(TEAM_BATCHES[k]) for k in sorted(TEAM_BATCHES)] == [8, 8, 8, 7]
    assert len(all_batch_slugs) == len(set(all_batch_slugs)) == 31
    assert set(all_batch_slugs).isdisjoint(already_live)
    assert set(all_batch_slugs) | already_live == {d.slug for d in ALL_DESTINATIONS}


def test_batch_report_tag_and_merge_reports(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    report_dir = tmp_path / "validation"
    norm_a = tmp_path / "out_a"
    norm_b = tmp_path / "out_b"
    norm_a.mkdir()
    norm_b.mkdir()

    def _sample_poi(slug: str, idx: int) -> dict:
        return {
            "name": f"{slug} place {idx}",
            "category": ["landmark", "museum", "restaurant"][idx % 3],
            "interest_tags": ["history"],
            "is_hidden_gem": False,
            "image_url": "https://example.org/img.webp",
            "opening_hours": "10:00-18:00",
        }

    (norm_a / "paris.json").write_text(
        json.dumps({"raw_count": 50, "pois": [_sample_poi("paris", i) for i in range(30)]}),
        encoding="utf-8",
    )
    (norm_b / "barcelona.json").write_text(
        json.dumps({"raw_count": 60, "pois": [_sample_poi("barcelona", i) for i in range(30)]}),
        encoding="utf-8",
    )

    rep_a = build_coverage_report(normalized_dir=norm_a)
    rep_b = build_coverage_report(normalized_dir=norm_b)
    json_a, md_a = write_coverage_reports(rep_a, report_dir=report_dir, report_tag="batch1")
    json_b, md_b = write_coverage_reports(rep_b, report_dir=report_dir, report_tag="batch2")

    assert json_a.name == "poi_coverage_report_batch1.json"
    assert md_a.name == "poi_coverage_report_batch1.md"
    assert json_b.name == "poi_coverage_report_batch2.json"
    assert md_b.name == "poi_coverage_report_batch2.md"
    assert not (report_dir / "poi_coverage_report.json").exists()

    merged = merge_coverage_reports([json_a, json_b])
    assert merged["summary"]["imported_destinations"] == 2
    assert merged["summary"]["total_usable_pois"] == 60

    exit_code = main(["--merge-reports", "--report-dir", str(report_dir)])
    assert exit_code == 0
    assert (report_dir / "poi_coverage_report.json").exists()
    assert (report_dir / "poi_coverage_report.md").exists()
    assert "Merged 2 report(s)" in capsys.readouterr().out

    # --batch 2 dry-run defaults to poi_coverage_report_batch2.{json,md}
    dry_code = main(
        [
            "--batch",
            "2",
            "--dry-run",
            "--report-dir",
            str(report_dir),
            "--gmaps-dir",
            str(tmp_path / "gmaps"),
            "--normalized-dir",
            str(tmp_path / "empty_out"),
            "--progress-path",
            str(tmp_path / "progress.json"),
        ]
    )
    assert dry_code == 0
    dry_out = capsys.readouterr().out
    assert "poi_coverage_report_batch2.json" in dry_out
    assert "barcelona" in dry_out
    assert report_filenames(report_dir, report_tag="Alex B!")[0].name == (
        "poi_coverage_report_alex_b.json"
    )


