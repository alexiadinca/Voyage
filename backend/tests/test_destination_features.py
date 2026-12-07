"""Unit tests for shared Model 1 destination feature engineering."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.ml.destination_features import (
    FEATURE_COLUMNS,
    DestinationFeatureInput,
    TravelerFeatureInput,
    build_feature_frame_for_inference,
    build_feature_frame_from_examples,
    build_recommendation_reasons,
    climate_mismatch_value,
    compute_trip_climate,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _sample_traveler(**overrides: object) -> TravelerFeatureInput:
    defaults: dict[str, object] = {
        "culture": 0.25,
        "nature": 0.875,
        "adventure": 0.875,
        "relaxation": 0.5,
        "gastronomy": 0.5,
        "nightlife": 0.25,
        "beach": 0.0,
        "winter_sports": 1.0,
        "climate_preference": "cold",
        "comfort_preference": "standard",
        "crowd_tolerance": "low",
        "travel_pace": "active",
    }
    defaults.update(overrides)
    return TravelerFeatureInput(**defaults)  # type: ignore[arg-type]


def _sample_destination(**overrides: object) -> DestinationFeatureInput:
    defaults: dict[str, object] = {
        "destination_id": "ffb1f1ba-2374-52aa-829b-36ae0c1c5d83",
        "slug": "val-thorens",
        "culture": 0.18,
        "nature": 0.84,
        "adventure": 0.88,
        "relaxation": 0.56,
        "gastronomy": 0.58,
        "nightlife": 0.74,
        "beach": 0.0,
        "winter_sports": 0.98,
        "crowding_index": 0.62,
        "indicative_daily_cost_eur": 245.0,
        "year_avg_temp_c": 2.25,
        "trip_avg_temp_c": -5.7,
        "trip_avg_rainy_days": 11.1,
    }
    defaults.update(overrides)
    return DestinationFeatureInput(**defaults)  # type: ignore[arg-type]


def test_train_and_inference_produce_identical_features() -> None:
    traveler = _sample_traveler()
    dest = _sample_destination()

    inference_df = build_feature_frame_for_inference(traveler, [dest])

    raw_example = pd.DataFrame(
        [
            {
                "user_culture_score": traveler.culture,
                "user_nature_score": traveler.nature,
                "user_adventure_score": traveler.adventure,
                "user_relaxation_score": traveler.relaxation,
                "user_gastronomy_score": traveler.gastronomy,
                "user_nightlife_score": traveler.nightlife,
                "user_beach_score": traveler.beach,
                "user_winter_sports_score": traveler.winter_sports,
                "user_climate_preference": traveler.climate_preference,
                "user_comfort_preference": traveler.comfort_preference,
                "user_crowd_tolerance": traveler.crowd_tolerance,
                "dest_culture_score": dest.culture,
                "dest_nature_score": dest.nature,
                "dest_adventure_score": dest.adventure,
                "dest_relaxation_score": dest.relaxation,
                "dest_gastronomy_score": dest.gastronomy,
                "dest_nightlife_score": dest.nightlife,
                "dest_beach_score": dest.beach,
                "dest_winter_sports_score": dest.winter_sports,
                "dest_crowding_index": dest.crowding_index,
                "dest_indicative_daily_cost_eur": dest.indicative_daily_cost_eur,
                "dest_year_avg_temp_c": dest.year_avg_temp_c,
                "season_avg_temp_c": dest.trip_avg_temp_c,
            }
        ]
    )
    train_df = build_feature_frame_from_examples(raw_example)

    assert list(inference_df.columns) == list(FEATURE_COLUMNS)
    assert list(train_df.columns) == list(FEATURE_COLUMNS)
    pd.testing.assert_frame_equal(inference_df, train_df, check_exact=False, rtol=1e-12)


def test_climate_mismatch_bands_and_fallback() -> None:
    assert climate_mismatch_value(-5.0, "cold") == 0.0
    assert climate_mismatch_value(16.0, "cold") == pytest.approx(1.0)
    assert climate_mismatch_value(27.0, "warm") == 0.0
    assert climate_mismatch_value(12.0, "warm") == pytest.approx(1.0)
    assert climate_mismatch_value(38.0, "no_preference") == 0.0

    # When trip_avg_temp_c is None, year_avg_temp_c is used instead.
    traveler = _sample_traveler(climate_preference="warm")
    dest = _sample_destination(year_avg_temp_c=12.0, trip_avg_temp_c=None)
    feats = build_feature_frame_for_inference(traveler, [dest])
    assert feats.loc[0, "climate_mismatch"] == pytest.approx(1.0)


def test_compute_trip_climate_weights_days_across_month_boundary() -> None:
    monthly = {
        5: (18.0, 6.0),
        6: (24.0, 2.0),
    }
    # May 30, May 31 (2 days in May) + June 1, June 2 (2 days in June) -> exact midpoint.
    summary = compute_trip_climate(monthly, date(2027, 5, 30), date(2027, 6, 2))
    assert summary is not None
    assert summary.months == (5, 6)
    assert summary.avg_temp_c == pytest.approx(21.0)
    assert summary.rainy_days == pytest.approx(4.0)

    # End before start returns None.
    assert compute_trip_climate(monthly, date(2027, 6, 2), date(2027, 5, 30)) is None


def test_zero_interest_vector_produces_zero_cosine_without_nan() -> None:
    zero_traveler = _sample_traveler(
        culture=0.0,
        nature=0.0,
        adventure=0.0,
        relaxation=0.0,
        gastronomy=0.0,
        nightlife=0.0,
        beach=0.0,
        winter_sports=0.0,
    )
    feats = build_feature_frame_for_inference(zero_traveler, [_sample_destination()])
    assert feats.loc[0, "interest_cosine"] == 0.0
    assert not feats.isna().any().any()


def test_missing_columns_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Missing required columns"):
        build_feature_frame_from_examples(pd.DataFrame([{"user_culture_score": 0.5}]))


def test_empty_inputs_return_empty_canonical_frame() -> None:
    empty_inf = build_feature_frame_for_inference(_sample_traveler(), [])
    assert empty_inf.empty
    assert list(empty_inf.columns) == list(FEATURE_COLUMNS)


def test_recommendation_reasons_are_grounded_and_capped() -> None:
    traveler = _sample_traveler()
    dest = _sample_destination()
    reasons = build_recommendation_reasons(traveler, dest, budget_fit="within", max_reasons=3)
    assert 1 <= len(reasons) <= 3
    assert any("winter sports" in r for r in reasons)
    assert any("cold climate" in r for r in reasons)


def test_builds_clean_features_on_both_ml_data_csvs() -> None:
    syn_path = REPO_ROOT / "ml" / "data" / "synthetic_destination_examples_v1.csv"
    real_path = REPO_ROOT / "ml" / "data" / "real_destination_examples_v1.csv"
    combined = pd.concat([pd.read_csv(syn_path), pd.read_csv(real_path)], ignore_index=True)

    X = build_feature_frame_from_examples(combined)
    assert list(X.columns) == list(FEATURE_COLUMNS)
    assert len(X) == len(combined)
    assert np.isfinite(X.to_numpy(dtype=float)).all()
