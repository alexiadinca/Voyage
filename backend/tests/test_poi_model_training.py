"""Tests for Model 2 offline POI datasets, evaluation pipeline, and saved artifact."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.ml.poi_features import (
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    POIFeatureInput,
    POITravelerFeatureInput,
    build_poi_feature_frame_for_inference,
    parse_tag_collection,
)
from app.services.place_tags import load_place_tags

REPO_ROOT = Path(__file__).resolve().parents[2]
ML_TRAINING_DIR = REPO_ROOT / "ml" / "training"
if str(ML_TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(ML_TRAINING_DIR))

from train_poi_model import (  # noqa: E402
    ARTIFACT_PATH,
    EVAL_REPORT_PATH,
    METRICS_JSON_PATH,
    POI_DATASET_NOTE_PATH,
    POI_SNAPSHOT_PATH,
    SYNTHETIC_POI_CSV_PATH,
    load_poi_dataset,
)


def _load_city_pois(slug: str) -> list[POIFeatureInput]:
    df = pd.read_csv(POI_SNAPSHOT_PATH, keep_default_na=True)
    city_df = df[df["destination_slug"] == slug]
    pois: list[POIFeatureInput] = []
    for rec in city_df.to_dict(orient="records"):
        pois.append(
            POIFeatureInput(
                poi_id=str(rec["poi_id"]),
                name=str(rec["name"]),
                category=str(rec["category"]),
                interest_tags=parse_tag_collection(rec["poi_interest_tags"]),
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
                has_opening_hours=bool(rec["poi_has_opening_hours"]),
                has_image=bool(rec["poi_has_image"]),
            )
        )
    return pois


def test_versioned_poi_datasets_and_reports_exist_with_full_tag_coverage() -> None:
    df = load_poi_dataset()
    assert len(df) >= 3000
    assert df["user_id"].nunique() == 28
    assert df["destination_slug"].nunique() == 8
    assert (df["data_origin"] == "synthetic_curated").all()
    assert df["is_cold_start"].sum() > 0

    covered_tags: set[str] = set()
    for raw in df["user_place_tags"].dropna().unique():
        covered_tags.update(parse_tag_collection(raw))
    canonical_tags = {tag.id for tag in load_place_tags().tags}
    assert covered_tags == canonical_tags

    for path in (
        POI_SNAPSHOT_PATH,
        SYNTHETIC_POI_CSV_PATH,
        POI_DATASET_NOTE_PATH,
        ARTIFACT_PATH,
        METRICS_JSON_PATH,
        EVAL_REPORT_PATH,
    ):
        assert path.is_file(), f"Expected artifact/report file missing: {path}"


def test_saved_poi_artifact_metadata_and_determinism() -> None:
    artifact = joblib.load(ARTIFACT_PATH)
    assert artifact["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert tuple(artifact["feature_columns"]) == FEATURE_COLUMNS
    assert artifact["model_version"].startswith("poi_ranker_")
    pipeline = artifact["pipeline"]

    bucharest_pois = _load_city_pois("bucharest")
    assert len(bucharest_pois) == 200

    traveler = POITravelerFeatureInput(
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
        place_tags=("history", "art_galleries", "specialty_coffee"),
    )
    X = build_poi_feature_frame_for_inference(traveler, bucharest_pois)
    first = np.clip(pipeline.predict(X), 0.0, 100.0)
    second = np.clip(pipeline.predict(X), 0.0, 100.0)
    np.testing.assert_allclose(first, second)
    assert np.isfinite(first).all()


def test_saved_poi_artifact_separates_contrasting_travelers_on_same_city() -> None:
    artifact = joblib.load(ARTIFACT_PATH)
    pipeline = artifact["pipeline"]
    bucharest_pois = _load_city_pois("bucharest")

    culture_traveler = POITravelerFeatureInput(
        culture=1.0,
        nature=0.35,
        adventure=0.15,
        relaxation=0.75,
        gastronomy=0.80,
        nightlife=0.05,
        beach=0.10,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=("history", "art_galleries", "specialty_coffee"),
    )
    nightlife_traveler = POITravelerFeatureInput(
        culture=0.20,
        nature=0.10,
        adventure=0.30,
        relaxation=0.20,
        gastronomy=0.75,
        nightlife=1.0,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="economy",
        place_tags=("electronic_clubs", "cocktail_bars", "street_food"),
    )

    culture_scores = np.clip(
        pipeline.predict(build_poi_feature_frame_for_inference(culture_traveler, bucharest_pois)),
        0.0,
        100.0,
    )
    nightlife_scores = np.clip(
        pipeline.predict(build_poi_feature_frame_for_inference(nightlife_traveler, bucharest_pois)),
        0.0,
        100.0,
    )

    culture_top15_ids = {bucharest_pois[i].poi_id for i in np.argsort(-culture_scores)[:15]}
    nightlife_top15_ids = {bucharest_pois[i].poi_id for i in np.argsort(-nightlife_scores)[:15]}
    # Contrasting travelers in the exact same city should have almost zero Top-15 overlap.
    assert len(culture_top15_ids & nightlife_top15_ids) <= 3

    # Culture traveler should score museums higher than nightlife venues on average, and vice versa.
    museum_idx = [i for i, p in enumerate(bucharest_pois) if p.category == "museum"]
    night_idx = [i for i, p in enumerate(bucharest_pois) if p.category == "nightlife"]
    assert float(culture_scores[museum_idx].mean()) > float(culture_scores[night_idx].mean()) + 15.0
    assert (
        float(nightlife_scores[night_idx].mean())
        > float(nightlife_scores[museum_idx].mean()) + 15.0
    )


def test_metrics_report_beats_heuristic_baseline_across_all_splits() -> None:
    metrics = json.loads(METRICS_JSON_PATH.read_text(encoding="utf-8"))
    selected = metrics["selected_algorithm"]
    for split_key in ("louo_all_archetypes", "unseen_cities", "louo_cold_start_no_tags"):
        entries = {entry["model_name"]: entry for entry in metrics["splits"][split_key]}
        baseline = entries["curated_heuristic_v1 (baseline)"]
        winner = entries[selected]
        assert winner["ndcg_at_15"] > baseline["ndcg_at_15"]
        assert winner["mae"] < baseline["mae"]
