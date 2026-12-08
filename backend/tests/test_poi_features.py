"""Unit tests for shared Model 2 POI feature engineering (backend/app/ml/poi_features.py)."""

from __future__ import annotations

import pandas as pd
import pytest

from app.ml.poi_features import (
    CATEGORY_INTEREST_WEIGHTS,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    NEUTRAL_QUALITY_SCORE,
    TAG_INTEREST_WEIGHTS,
    POIFeatureInput,
    POITravelerFeatureInput,
    build_poi_feature_frame_for_inference,
    build_poi_feature_frame_from_examples,
    build_poi_recommendation_reasons,
    compute_bayesian_quality_score,
    compute_comfort_style_fit,
    parse_tag_collection,
    poi_feature_input_from_item,
    poi_interest_profile,
)
from app.schemas.poi import VALID_POI_CATEGORIES, POIItem
from app.services.place_tags import load_place_tags


def _culture_foodie_traveler(
    *,
    place_tags: tuple[str, ...] = ("history", "specialty_coffee", "art_galleries"),
    crowd_tolerance: str = "low",
    comfort_preference: str = "standard",
) -> POITravelerFeatureInput:
    return POITravelerFeatureInput(
        culture=0.95,
        nature=0.35,
        adventure=0.20,
        relaxation=0.60,
        gastronomy=0.90,
        nightlife=0.15,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance=crowd_tolerance,
        comfort_preference=comfort_preference,
        place_tags=place_tags,
    )


def _sample_pois() -> list[POIFeatureInput]:
    return [
        POIFeatureInput(
            poi_id="poi-history-museum",
            name="National History Museum",
            category="museum",
            interest_tags=("history", "art_galleries"),
            popularity_score=0.40,
            is_hidden_gem=True,
            rating=None,
            review_count=None,
            admission_fee_status="known_amount",
            admission_cost_eur=12.0,
            has_opening_hours=True,
            has_image=True,
        ),
        POIFeatureInput(
            poi_id="poi-specialty-cafe",
            name="Origo Coffee",
            category="cafe",
            interest_tags=("specialty_coffee",),
            popularity_score=0.72,
            is_hidden_gem=False,
            rating=4.7,
            review_count=850,
            admission_fee_status="unknown",
            admission_cost_eur=None,
            has_opening_hours=True,
            has_image=True,
        ),
        POIFeatureInput(
            poi_id="poi-techno-club",
            name="Warehouse Pulse",
            category="nightlife",
            interest_tags=("electronic_clubs",),
            popularity_score=0.92,
            is_hidden_gem=False,
            rating=4.4,
            review_count=400,
            admission_fee_status="paid_unknown_amount",
            admission_cost_eur=None,
            has_opening_hours=True,
            has_image=True,
        ),
        POIFeatureInput(
            poi_id="poi-untagged-landmark",
            name="Old Clock Square",
            category="landmark",
            interest_tags=(),
            popularity_score=0.80,
            is_hidden_gem=False,
            rating=None,
            review_count=None,
            admission_fee_status="free",
            admission_cost_eur=0.0,
            has_opening_hours=False,
            has_image=True,
        ),
    ]


def test_every_canonical_tag_and_poi_category_is_mapped() -> None:
    definition = load_place_tags()
    canonical_tag_ids = {tag.id for tag in definition.tags}
    assert set(TAG_INTEREST_WEIGHTS.keys()) == canonical_tag_ids
    assert set(CATEGORY_INTEREST_WEIGHTS.keys()) == set(VALID_POI_CATEGORIES)
    assert FEATURE_SCHEMA_VERSION == 1
    assert len(FEATURE_COLUMNS) == 14


def test_parse_tag_collection_handles_multiple_encodings() -> None:
    assert parse_tag_collection(None) == ()
    assert parse_tag_collection(float("nan")) == ()
    assert parse_tag_collection("") == ()
    assert parse_tag_collection("[]") == ()
    assert parse_tag_collection('["history", "hiking", "history"]') == ("history", "hiking")
    assert parse_tag_collection("history|hiking|local_cuisine") == (
        "history",
        "hiking",
        "local_cuisine",
    )
    assert parse_tag_collection("history, hiking") == ("history", "hiking")
    assert parse_tag_collection(["history", "hiking"]) == ("history", "hiking")


def test_osm_sights_without_rating_receive_neutral_quality_score() -> None:
    assert compute_bayesian_quality_score(None, None) == pytest.approx(NEUTRAL_QUALITY_SCORE)
    average_rated = compute_bayesian_quality_score(4.65, 500)
    low_rated = compute_bayesian_quality_score(4.35, 500)
    high_rated = compute_bayesian_quality_score(4.9, 500)
    assert average_rated == pytest.approx(NEUTRAL_QUALITY_SCORE, abs=0.02)
    assert 0.0 <= low_rated < average_rated < high_rated <= 1.0


def test_comfort_style_fit_distinguishes_upscale_and_budget_places() -> None:
    econ_on_fine = compute_comfort_style_fit(
        "economy",
        poi_tags=("fine_dining",),
        admission_fee_status="unknown",
        admission_cost_eur=None,
    )
    prem_on_fine = compute_comfort_style_fit(
        "premium",
        poi_tags=("fine_dining",),
        admission_fee_status="unknown",
        admission_cost_eur=None,
    )
    econ_on_street = compute_comfort_style_fit(
        "economy",
        poi_tags=("street_food",),
        admission_fee_status="unknown",
        admission_cost_eur=None,
    )
    assert prem_on_fine > econ_on_fine
    assert econ_on_street > econ_on_fine


def test_inference_features_reward_exact_tag_matches_and_flag_mismatches() -> None:
    traveler = _culture_foodie_traveler()
    pois = _sample_pois()
    features = build_poi_feature_frame_for_inference(traveler, pois)

    assert list(features.columns) == list(FEATURE_COLUMNS)
    assert len(features) == 4
    assert not features.isna().any().any()

    # Museum matches 2 of 2 tags (history, art_galleries) + hidden gem + low crowd preference.
    museum = features.iloc[0]
    assert museum["tag_exact_hit"] == 1.0
    assert museum["tag_poi_precision"] == pytest.approx(1.0)
    assert museum["tag_multi_match"] == pytest.approx(2.0 / 3.0)
    assert museum["tag_group_mismatch"] == 0.0
    assert museum["hidden_gem_crowd_align"] == 1.0
    assert museum["quality_rating_norm"] == pytest.approx(NEUTRAL_QUALITY_SCORE)

    # Specialty coffee matches 1 of 1 POI tag -> full POI tag precision without penalty.
    cafe = features.iloc[1]
    assert cafe["tag_exact_hit"] == 1.0
    assert cafe["tag_poi_precision"] == pytest.approx(1.0)
    assert cafe["tag_group_mismatch"] == 0.0

    # Techno club has zero tag and zero group overlap with culture + food traveler.
    club = features.iloc[2]
    assert club["tag_exact_hit"] == 0.0
    assert club["tag_group_match"] == 0.0
    assert club["tag_group_mismatch"] == 1.0
    assert club["interest_primary_align"] < museum["interest_primary_align"]

    # Untagged landmark falls back to category group ("culture") -> matches culture group.
    landmark = features.iloc[3]
    assert landmark["tag_exact_hit"] == 0.0
    assert landmark["tag_group_match"] > 0.0
    assert landmark["tag_group_mismatch"] == 0.0


def test_cold_start_traveler_without_place_tags_has_no_tag_mismatch_penalty() -> None:
    traveler = _culture_foodie_traveler(place_tags=())
    pois = _sample_pois()
    features = build_poi_feature_frame_for_inference(traveler, pois)

    assert (features["tag_exact_hit"] == 0.0).all()
    assert (features["tag_group_mismatch"] == 0.0).all()
    # Interest alignment still cleanly separates culture museum from techno club.
    assert features.iloc[0]["interest_primary_align"] > features.iloc[2]["interest_primary_align"]
    assert features.iloc[1]["interest_primary_align"] > features.iloc[2]["interest_primary_align"]


def test_train_and_inference_feature_frames_match_identically() -> None:
    traveler = _culture_foodie_traveler(crowd_tolerance="medium", comfort_preference="premium")
    pois = _sample_pois()

    inf_df = build_poi_feature_frame_for_inference(traveler, pois)

    csv_like_rows = []
    for poi in pois:
        csv_like_rows.append(
            {
                "user_culture_score": traveler.culture,
                "user_nature_score": traveler.nature,
                "user_adventure_score": traveler.adventure,
                "user_relaxation_score": traveler.relaxation,
                "user_gastronomy_score": traveler.gastronomy,
                "user_nightlife_score": traveler.nightlife,
                "user_beach_score": traveler.beach,
                "user_winter_sports_score": traveler.winter_sports,
                "user_crowd_tolerance": traveler.crowd_tolerance,
                "user_comfort_preference": traveler.comfort_preference,
                "user_place_tags": "|".join(traveler.place_tags),
                "poi_category": poi.category,
                "poi_interest_tags": "|".join(poi.interest_tags),
                "poi_popularity_score": poi.popularity_score,
                "poi_is_hidden_gem": poi.is_hidden_gem,
                "poi_rating": poi.rating,
                "poi_review_count": poi.review_count,
                "poi_admission_fee_status": poi.admission_fee_status,
                "poi_admission_cost_eur": poi.admission_cost_eur,
                "poi_has_opening_hours": poi.has_opening_hours,
                "poi_has_image": poi.has_image,
            }
        )
    train_df = build_poi_feature_frame_from_examples(pd.DataFrame(csv_like_rows))

    pd.testing.assert_frame_equal(inf_df, train_df)


def test_empty_inputs_and_missing_columns() -> None:
    empty_inf = build_poi_feature_frame_for_inference(_culture_foodie_traveler(), [])
    assert empty_inf.empty
    assert list(empty_inf.columns) == list(FEATURE_COLUMNS)

    with pytest.raises(ValueError, match="Missing required columns"):
        build_poi_feature_frame_from_examples(pd.DataFrame({"poi_category": ["museum"]}))


def test_poi_feature_input_from_item_and_recommendation_reasons() -> None:
    item = POIItem(
        id="00000000-0000-0000-0000-000000000001",
        destination_slug="bucharest",
        name="Muzeul Satului",
        category="museum",
        interest_tags=["history", "parks_gardens"],
        latitude=44.472,
        longitude=26.077,
        visit_duration_minutes=90,
        popularity_score=0.52,
        is_hidden_gem=True,
        opening_hours="Mo-Su 09:00-17:00",
        image_url="https://example.com/img.webp",
        source="openstreetmap_overpass",
        source_attribution="OSM",
    )
    poi_input = poi_feature_input_from_item(item)
    assert poi_input.has_opening_hours is True
    assert poi_input.has_image is True
    assert poi_interest_profile(poi_input.category, poi_input.interest_tags).sum() == pytest.approx(
        1.0
    )

    traveler = _culture_foodie_traveler(place_tags=("history", "parks_gardens", "specialty_coffee"))
    reasons = build_poi_recommendation_reasons(traveler, poi_input)
    assert len(reasons) >= 2
    assert "History" in reasons[0]
    assert "Parks & gardens" in reasons[0]
    assert any("Hidden gem" in r for r in reasons)
