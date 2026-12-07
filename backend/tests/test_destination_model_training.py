"""Tests for Model 1 offline datasets, evaluation pipeline, and saved RidgeCV artifact."""

import json
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np

from app.ml.destination_features import (
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    DestinationFeatureInput,
    TravelerFeatureInput,
    build_feature_frame_for_inference,
    compute_trip_climate,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ML_TRAINING_DIR = REPO_ROOT / "ml" / "training"
if str(ML_TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(ML_TRAINING_DIR))

from train_destination_model import (  # noqa: E402
    ARTIFACT_PATH,
    DATASET_NOTE_PATH,
    EVAL_REPORT_PATH,
    METRICS_JSON_PATH,
    MODEL_VERSION,
    compute_dataset_stats,
    load_datasets,
)


def _load_catalog_for_dates(start: date, end: date) -> list[DestinationFeatureInput]:
    seed_items = json.loads(
        (REPO_ROOT / "data" / "seed" / "destinations_v1.json").read_text(encoding="utf-8")
    )
    destinations: list[DestinationFeatureInput] = []
    for item in seed_items:
        f = item["features"]
        s = f["interest_scores"]
        clim_map = {
            int(m["month"]): (float(m["avg_temp_c"]), float(m["rainy_days"]))
            for m in item["monthly_climate"]
        }
        yr_temp = float(np.mean([v[0] for v in clim_map.values()]))
        trip_clim = compute_trip_climate(clim_map, start, end)
        destinations.append(
            DestinationFeatureInput(
                destination_id=item["id"],
                slug=item["slug"],
                culture=s["culture"],
                nature=s["nature"],
                adventure=s["adventure"],
                relaxation=s["relaxation"],
                gastronomy=s["gastronomy"],
                nightlife=s["nightlife"],
                beach=s["beach"],
                winter_sports=s["winter_sports"],
                crowding_index=f["crowding_index"],
                indicative_daily_cost_eur=f["indicative_daily_cost_eur"],
                year_avg_temp_c=yr_temp,
                trip_avg_temp_c=trip_clim.avg_temp_c if trip_clim else None,
                trip_avg_rainy_days=trip_clim.rainy_days if trip_clim else None,
            )
        )
    return destinations


def test_versioned_datasets_and_reports_exist_with_full_catalog_coverage() -> None:
    real_df, syn_df, combined_df = load_datasets()
    assert len(real_df) > 0
    assert syn_df["user_id"].nunique() == 25
    assert combined_df["destination_slug"].nunique() == 35

    combined_stats = compute_dataset_stats(combined_df)
    assert combined_stats["warnings"] == []
    assert combined_stats["min_raters_per_destination"] >= 3

    assert ARTIFACT_PATH.is_file()
    assert DATASET_NOTE_PATH.is_file()
    assert EVAL_REPORT_PATH.is_file()
    assert METRICS_JSON_PATH.is_file()


def test_saved_ridge_artifact_is_deterministic_and_separates_contrasting_profiles() -> None:
    artifact = joblib.load(ARTIFACT_PATH)
    assert artifact["model_version"] == MODEL_VERSION
    assert artifact["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert artifact["feature_columns"] == list(FEATURE_COLUMNS)
    pipeline = artifact["pipeline"]

    ski_traveler = TravelerFeatureInput(
        culture=0.125,
        nature=0.875,
        adventure=0.875,
        relaxation=0.375,
        gastronomy=0.5,
        nightlife=0.375,
        beach=0.0,
        winter_sports=1.0,
        climate_preference="cold",
        comfort_preference="standard",
        crowd_tolerance="medium",
    )
    beach_traveler = TravelerFeatureInput(
        culture=0.125,
        nature=0.5,
        adventure=0.25,
        relaxation=1.0,
        gastronomy=0.5,
        nightlife=0.375,
        beach=1.0,
        winter_sports=0.0,
        climate_preference="warm",
        comfort_preference="standard",
        crowd_tolerance="medium",
    )

    winter_dests = _load_catalog_for_dates(date(2027, 1, 15), date(2027, 1, 21))
    summer_dests = _load_catalog_for_dates(date(2027, 7, 10), date(2027, 7, 17))

    ski_scores_1 = np.clip(
        pipeline.predict(build_feature_frame_for_inference(ski_traveler, winter_dests)), 0.0, 100.0
    )
    ski_scores_2 = np.clip(
        pipeline.predict(build_feature_frame_for_inference(ski_traveler, winter_dests)), 0.0, 100.0
    )
    beach_scores = np.clip(
        pipeline.predict(build_feature_frame_for_inference(beach_traveler, summer_dests)),
        0.0,
        100.0,
    )

    np.testing.assert_allclose(ski_scores_1, ski_scores_2, rtol=0.0, atol=0.0)
    assert np.all((ski_scores_1 >= 0.0) & (ski_scores_1 <= 100.0))
    assert np.all((beach_scores >= 0.0) & (beach_scores <= 100.0))

    ski_order = sorted(
        range(len(winter_dests)),
        key=lambda i: (-ski_scores_1[i], winter_dests[i].slug),
    )
    ski_top5 = [winter_dests[i].slug for i in ski_order[:5]]

    beach_order = sorted(
        range(len(summer_dests)),
        key=lambda i: (-beach_scores[i], summer_dests[i].slug),
    )
    beach_top5 = [summer_dests[i].slug for i in beach_order[:5]]

    assert "val-thorens" in ski_top5
    assert "punta-cana" in beach_top5
    assert set(ski_top5).isdisjoint(set(beach_top5))
