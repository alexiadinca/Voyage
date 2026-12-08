"""Unit tests for Model 2 POI recommender service (backend/app/services/poi_recommender.py)."""

from __future__ import annotations

import logging
from pathlib import Path

import joblib
import pandas as pd
import pytest

from app.ml.poi_features import POITravelerFeatureInput, parse_tag_collection
from app.schemas.poi import POIItem
from app.services.poi_recommender import (
    FALLBACK_MODEL_VERSION,
    clear_poi_model_cache,
    load_poi_model,
    rank_pois,
    select_diverse_top_k,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
POI_SNAPSHOT_PATH = REPO_ROOT / "ml" / "data" / "curated_poi_sample_v1.csv"


def _load_snapshot_poi_items(slug: str) -> list[POIItem]:
    df = pd.read_csv(POI_SNAPSHOT_PATH, keep_default_na=True)
    city_df = df[df["destination_slug"] == slug]
    items: list[POIItem] = []
    for rec in city_df.to_dict(orient="records"):
        items.append(
            POIItem(
                id=str(rec["poi_id"]),
                destination_slug=slug,
                name=str(rec["name"]),
                category=str(rec["category"]),
                interest_tags=list(parse_tag_collection(rec["poi_interest_tags"])),
                latitude=44.43,
                longitude=26.10,
                visit_duration_minutes=60,
                popularity_score=(
                    None
                    if pd.isna(rec["poi_popularity_score"])
                    else float(rec["poi_popularity_score"])
                ),
                is_hidden_gem=bool(rec["poi_is_hidden_gem"]),
                rating=None if pd.isna(rec["poi_rating"]) else float(rec["poi_rating"]),
                review_count=(
                    None
                    if pd.isna(rec["poi_review_count"])
                    else int(float(rec["poi_review_count"]))
                ),
                admission_fee_status=str(rec["poi_admission_fee_status"] or "unknown"),
                admission_cost_eur=(
                    None
                    if pd.isna(rec["poi_admission_cost_eur"])
                    else float(rec["poi_admission_cost_eur"])
                ),
                opening_hours="Mo-Su 09:00-18:00" if bool(rec["poi_has_opening_hours"]) else None,
                image_url="https://example.com/img.webp" if bool(rec["poi_has_image"]) else None,
                source=str(rec["source"]),
                source_attribution="Curated",
            )
        )
    return items


def _culture_traveler(
    *, place_tags: tuple[str, ...] = ("history", "art_galleries", "specialty_coffee")
):
    return POITravelerFeatureInput(
        culture=0.95,
        nature=0.40,
        adventure=0.15,
        relaxation=0.75,
        gastronomy=0.85,
        nightlife=0.10,
        beach=0.15,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=place_tags,
    )


def test_load_versioned_poi_model_and_rank_diverse_top_15() -> None:
    clear_poi_model_cache()
    loaded = load_poi_model()
    assert loaded is not None
    assert loaded.model_version == "poi_ranker_hgb_v1"

    pois = _load_snapshot_poi_items("bucharest")
    result = rank_pois(
        traveler=_culture_traveler(),
        pois=pois,
        destination_slug="bucharest",
        top_k=15,
        include_all=False,
    )

    assert result.is_fallback is False
    assert result.model_version == "poi_ranker_hgb_v1"
    assert result.total_candidates == 200
    assert len(result.items) == 15
    assert all(item.is_top_pick for item in result.items)
    assert [item.top_pick_rank for item in result.items] == list(range(1, 16))
    assert all(0.0 <= item.compatibility_score <= 100.0 for item in result.items)
    assert all(len(item.recommendation_reasons) >= 1 for item in result.items)

    # Diversity check: food+cafe venues cannot monopolize all 15 slots when sights exist.
    food_count = sum(1 for item in result.items if item.poi.category in {"restaurant", "cafe"})
    sights_count = sum(1 for item in result.items if item.poi.category in {"museum", "landmark"})
    assert food_count <= 7
    assert sights_count >= 3


def test_include_all_returns_top_k_first_then_remaining_by_score() -> None:
    pois = _load_snapshot_poi_items("bucharest")
    result = rank_pois(
        traveler=_culture_traveler(),
        pois=pois,
        destination_slug="bucharest",
        top_k=10,
        include_all=True,
    )
    assert len(result.items) == 200
    assert sum(1 for item in result.items if item.is_top_pick) == 10
    assert all(item.is_top_pick for item in result.items[:10])
    assert all(not item.is_top_pick and item.top_pick_rank is None for item in result.items[10:])
    remaining_scores = [item.compatibility_score for item in result.items[10:]]
    assert remaining_scores == sorted(remaining_scores, reverse=True)


def test_missing_or_incompatible_artifact_triggers_logged_heuristic_fallback(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    clear_poi_model_cache()
    pois = _load_snapshot_poi_items("bucharest")[:25]
    missing_path = tmp_path / "does_not_exist.joblib"

    with caplog.at_level(logging.WARNING, logger="app.services.poi_recommender"):
        result = rank_pois(
            traveler=_culture_traveler(),
            pois=pois,
            destination_slug="bucharest",
            top_k=10,
            artifact_path=missing_path,
        )
    assert result.is_fallback is True
    assert result.model_version == FALLBACK_MODEL_VERSION
    assert len(result.items) == 10
    assert any("falling back to 'curated_heuristic_v1'" in rec.message for rec in caplog.records)

    # Incompatible schema version also falls back cleanly.
    bad_artifact = tmp_path / "bad_schema.joblib"
    joblib.dump(
        {
            "model_version": "poi_ranker_bad",
            "feature_schema_version": 999,
            "feature_columns": [],
            "pipeline": object(),
        },
        bad_artifact,
    )
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="app.services.poi_recommender"):
        bad_result = rank_pois(
            traveler=_culture_traveler(),
            pois=pois,
            destination_slug="bucharest",
            top_k=10,
            artifact_path=bad_artifact,
        )
    assert bad_result.is_fallback is True
    assert bad_result.model_version == FALLBACK_MODEL_VERSION
    assert any("Failed to load POI ranking model artifact" in rec.message for rec in caplog.records)


def test_cold_start_empty_place_tags_ranks_cleanly() -> None:
    pois = _load_snapshot_poi_items("bucharest")
    result = rank_pois(
        traveler=_culture_traveler(place_tags=()),
        pois=pois,
        destination_slug="bucharest",
        top_k=15,
    )
    assert result.is_fallback is False
    assert result.has_place_tags is False
    assert len(result.items) == 15


def test_select_diverse_top_k_deterministic_tie_breaking() -> None:
    pois = [
        POIItem(
            id=f"id-{idx}",
            destination_slug="paris",
            name=name,
            category="museum",
            latitude=48.85,
            longitude=2.35,
            visit_duration_minutes=60,
            source="osm",
            source_attribution="OSM",
        )
        for idx, name in enumerate(["Zeta Museum", "Alpha Museum", "Beta Museum"])
    ]
    tied_scores = {p.id: 80.0 for p in pois}
    picked = select_diverse_top_k(pois, tied_scores, top_k=3)
    assert [p.name for p in picked] == ["Alpha Museum", "Beta Museum", "Zeta Museum"]
