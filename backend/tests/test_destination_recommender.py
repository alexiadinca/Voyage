"""Unit tests for the Model 1 destination scoring service (VOY-98, VOY-101)."""

from __future__ import annotations

import json
import logging
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import joblib
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.ml.destination_features import TravelerFeatureInput
from app.repositories.destination_repository import SQLAlchemyDestinationRepository
from app.schemas.destination import (
    DestinationAffordability,
    DestinationDetail,
    DestinationPlanningEligibility,
    MonthlyClimateRecord,
)
from app.schemas.profile import InterestScores, TravelPreferences, UserProfileResponse
from app.services.destination_recommender import (
    FALLBACK_MODEL_VERSION,
    SEASONAL_SOURCE_MONTHLY,
    RecommenderProfileIncompleteError,
    clear_model_cache,
    estimate_destination_trip_cost_eur,
    rank_destinations,
    traveler_input_from_profile,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    clear_model_cache()


def _load_seed_destinations() -> list[DestinationDetail]:
    raw = json.loads(
        (REPO_ROOT / "data" / "seed" / "destinations_v1.json").read_text(encoding="utf-8")
    )
    items: list[DestinationDetail] = []
    for entry in raw:
        f = entry["features"]
        items.append(
            DestinationDetail(
                id=UUID(entry["id"]),
                slug=entry["slug"],
                city=entry["city"],
                country=entry["country"],
                primary_category=entry["primary_category"],
                latitude=entry["latitude"],
                longitude=entry["longitude"],
                timezone=entry["timezone"],
                description=entry["description"],
                supported_categories=entry["supported_categories"],
                active=bool(entry["active"]),
                interest_scores=InterestScores(**f["interest_scores"]),
                affordability=DestinationAffordability(
                    indicative_daily_cost_eur=f["indicative_daily_cost_eur"],
                    accommodation_economy_eur=f["accommodation_economy_eur"],
                    accommodation_standard_eur=f["accommodation_standard_eur"],
                    accommodation_premium_eur=f["accommodation_premium_eur"],
                    daily_food_eur=f["daily_food_eur"],
                    daily_local_transport_eur=f["daily_local_transport_eur"],
                    crowding_index=f["crowding_index"],
                ),
                planning_eligibility=DestinationPlanningEligibility(
                    eligible_for_full_planning=True,
                    usable_poi_count=120,
                    category_counts={"museum": 20, "restaurant": 40},
                    manual_verification_status="verified",
                ),
                monthly_climate=[MonthlyClimateRecord(**m) for m in entry["monthly_climate"]],
            )
        )
    return items


def _ski_traveler() -> TravelerFeatureInput:
    return TravelerFeatureInput(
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
        travel_pace="active",
    )


def _beach_traveler() -> TravelerFeatureInput:
    return TravelerFeatureInput(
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
        travel_pace="relaxed",
    )


def test_ranks_all_35_eligible_destinations_with_versioned_ridge_artifact() -> None:
    destinations = _load_seed_destinations()

    result = rank_destinations(
        traveler=_ski_traveler(),
        destinations=destinations,
        start_date=date(2027, 1, 15),
        end_date=date(2027, 1, 20),
        budget_eur=Decimal("2500.00"),
        traveler_count=2,
    )

    assert result.model_version == "destination_ranker_ridge_v1"
    assert result.is_fallback is False
    assert result.seasonal_source == SEASONAL_SOURCE_MONTHLY
    assert len(result.items) == 35
    assert all(0.0 <= item.compatibility_score <= 100.0 for item in result.items)
    assert all(len(item.recommendation_reasons) >= 1 for item in result.items)

    # Descending order preserved.
    scores = [item.compatibility_score for item in result.items]
    assert scores == sorted(scores, reverse=True)

    # Contrasting profile produces distinct top 5.
    beach_result = rank_destinations(
        traveler=_beach_traveler(),
        destinations=destinations,
        start_date=date(2027, 7, 10),
        end_date=date(2027, 7, 16),
        budget_eur=Decimal("2500.00"),
        traveler_count=2,
    )
    ski_top5 = [item.slug for item in result.items[:5]]
    beach_top5 = [item.slug for item in beach_result.items[:5]]
    assert "val-thorens" in ski_top5
    assert "punta-cana" in beach_top5
    assert set(ski_top5).isdisjoint(set(beach_top5))


def test_filters_out_inactive_and_ineligible_destinations() -> None:
    destinations = _load_seed_destinations()[:4]
    inactive = destinations[0].model_copy(update={"active": False})
    ineligible = destinations[1].model_copy(
        update={
            "planning_eligibility": DestinationPlanningEligibility(
                eligible_for_full_planning=False,
                usable_poi_count=10,
            )
        }
    )

    result = rank_destinations(
        traveler=_ski_traveler(),
        destinations=[inactive, ineligible, destinations[2], destinations[3]],
        start_date=date(2027, 1, 15),
        end_date=date(2027, 1, 18),
        budget_eur=Decimal("1500.00"),
        traveler_count=1,
    )

    returned_slugs = {item.slug for item in result.items}
    assert returned_slugs == {destinations[2].slug, destinations[3].slug}


def test_consistent_deterministic_tie_breaking_regardless_of_input_order() -> None:
    base = _load_seed_destinations()[0]
    twin_zeta = base.model_copy(update={"id": uuid4(), "city": "Zeta Town", "slug": "zeta-town"})
    twin_alpha = base.model_copy(
        update={"id": uuid4(), "city": "Alpha Town", "slug": "alpha-town"}
    )
    twin_alpha_b = base.model_copy(
        update={"id": uuid4(), "city": "Alpha Town", "slug": "alpha-town-b"}
    )

    r1 = rank_destinations(
        traveler=_beach_traveler(),
        destinations=[twin_zeta, twin_alpha_b, twin_alpha],
        start_date=date(2027, 6, 1),
        end_date=date(2027, 6, 5),
        budget_eur=Decimal("2000.00"),
        traveler_count=2,
    )
    r2 = rank_destinations(
        traveler=_beach_traveler(),
        destinations=[twin_alpha, twin_zeta, twin_alpha_b],
        start_date=date(2027, 6, 1),
        end_date=date(2027, 6, 5),
        budget_eur=Decimal("2000.00"),
        traveler_count=2,
    )

    # All three share identical features -> identical scores -> sorted by (city, slug).
    assert len({item.compatibility_score for item in r1.items}) == 1
    expected_order = ["alpha-town", "alpha-town-b", "zeta-town"]
    assert [item.slug for item in r1.items] == expected_order
    assert [item.slug for item in r2.items] == expected_order


def test_budget_fit_is_computed_separately_without_altering_ml_score() -> None:
    dest = _load_seed_destinations()[0]  # Paris
    # 4 days (3 nights), 2 travelers, standard comfort.
    expected_cost = estimate_destination_trip_cost_eur(
        dest,
        trip_days=4,
        traveler_count=2,
        comfort_preference="standard",
    )

    tight = rank_destinations(
        traveler=_beach_traveler(),
        destinations=[dest],
        start_date=date(2027, 5, 1),
        end_date=date(2027, 5, 4),
        budget_eur=expected_cost - Decimal("50.00"),
        traveler_count=2,
    )
    generous = rank_destinations(
        traveler=_beach_traveler(),
        destinations=[dest],
        start_date=date(2027, 5, 1),
        end_date=date(2027, 5, 4),
        budget_eur=expected_cost + Decimal("50.00"),
        traveler_count=2,
    )

    assert tight.items[0].compatibility_score == generous.items[0].compatibility_score
    assert tight.items[0].estimated_cost_eur == expected_cost
    assert tight.items[0].budget_fit == "above"
    assert generous.items[0].budget_fit == "within"


def test_missing_and_corrupt_artifacts_trigger_logged_weighted_baseline_fallback(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    destinations = _load_seed_destinations()[:5]

    # 1. Missing artifact path.
    missing_path = tmp_path / "does_not_exist.joblib"
    with caplog.at_level(logging.WARNING, logger="app.services.destination_recommender"):
        res_missing = rank_destinations(
            traveler=_ski_traveler(),
            destinations=destinations,
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 14),
            budget_eur=Decimal("2000.00"),
            traveler_count=2,
            artifact_path=missing_path,
        )

    assert res_missing.is_fallback is True
    assert res_missing.model_version == FALLBACK_MODEL_VERSION
    assert len(res_missing.items) == 5
    assert all(0.0 <= item.compatibility_score <= 100.0 for item in res_missing.items)
    assert any("falling back" in rec.message for rec in caplog.records)

    # 2. Incompatible schema artifact.
    caplog.clear()
    bad_path = tmp_path / "bad_schema.joblib"
    joblib.dump({"model_version": "broken", "feature_schema_version": 999}, bad_path)
    with caplog.at_level(logging.WARNING, logger="app.services.destination_recommender"):
        res_bad = rank_destinations(
            traveler=_ski_traveler(),
            destinations=destinations,
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 14),
            budget_eur=Decimal("2000.00"),
            traveler_count=2,
            artifact_path=bad_path,
        )

    assert res_bad.is_fallback is True
    assert res_bad.model_version == FALLBACK_MODEL_VERSION
    assert any("Failed to load" in rec.message for rec in caplog.records)


def test_traveler_input_from_profile_requires_onboarding_and_applies_overrides() -> None:
    incomplete = UserProfileResponse(onboarding_completed=False)
    with pytest.raises(RecommenderProfileIncompleteError):
        traveler_input_from_profile(incomplete)

    complete = UserProfileResponse(
        onboarding_completed=True,
        interest_scores=InterestScores(
            culture=0.75,
            nature=0.5,
            adventure=0.25,
            relaxation=0.5,
            gastronomy=0.75,
            nightlife=0.5,
            beach=0.25,
            winter_sports=0.0,
        ),
        travel_preferences=TravelPreferences(
            travel_pace="balanced",
            climate_preference="mild",
            crowd_tolerance="medium",
            comfort_preference="standard",
        ),
    )
    overridden = traveler_input_from_profile(
        complete,
        climate_preference_override="warm",
        comfort_preference_override="premium",
    )
    assert overridden.climate_preference == "warm"
    assert overridden.comfort_preference == "premium"
    assert overridden.crowd_tolerance == "medium"
    assert complete.travel_preferences is not None
    assert complete.travel_preferences.climate_preference == "mild"


def test_repository_list_destinations_with_climate_loads_eligible_batch() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                create table destinations (
                    id text primary key, slug text, city text, country text,
                    primary_category text, latitude real, longitude real, timezone text,
                    description text, supported_categories text, active integer
                )
                """
            )
        )
        conn.execute(
            text(
                """
                create table destination_features (
                    destination_id text primary key,
                    culture_score real, nature_score real, adventure_score real,
                    relaxation_score real, gastronomy_score real, nightlife_score real,
                    beach_score real, winter_sports_score real,
                    indicative_daily_cost_eur real, accommodation_economy_eur real,
                    accommodation_standard_eur real, accommodation_premium_eur real,
                    daily_food_eur real, daily_local_transport_eur real, crowding_index real
                )
                """
            )
        )
        conn.execute(
            text(
                """
                create table destination_poi_coverage (
                    destination_slug text primary key,
                    usable_poi_count integer,
                    eligible_for_full_planning integer,
                    category_counts text,
                    manual_verification_status text
                )
                """
            )
        )
        conn.execute(
            text(
                """
                create table destination_monthly_climate (
                    destination_id text, month integer,
                    avg_temp_c real, avg_precipitation_mm real, rainy_days real
                )
                """
            )
        )

        dest_ok = _load_seed_destinations()[0]
        dest_inelig = _load_seed_destinations()[1]
        for d, elig in ((dest_ok, 1), (dest_inelig, 0)):
            conn.execute(
                text(
                    "insert into destinations values "
                    "(:id,:slug,:city,:country,:cat,:lat,:lon,:tz,:desc,:sup,1)"
                ),
                {
                    "id": str(d.id),
                    "slug": d.slug,
                    "city": d.city,
                    "country": d.country,
                    "cat": d.primary_category,
                    "lat": d.latitude,
                    "lon": d.longitude,
                    "tz": d.timezone,
                    "desc": d.description,
                    "sup": json.dumps(d.supported_categories),
                },
            )
            conn.execute(
                text(
                    "insert into destination_features values "
                    "(:id,:cul,:nat,:adv,:rel,:gas,:nig,:bea,:win,:day,:eco,:std,:pre,:food,:tr,:crd)"
                ),
                {
                    "id": str(d.id),
                    "cul": d.interest_scores.culture,
                    "nat": d.interest_scores.nature,
                    "adv": d.interest_scores.adventure,
                    "rel": d.interest_scores.relaxation,
                    "gas": d.interest_scores.gastronomy,
                    "nig": d.interest_scores.nightlife,
                    "bea": d.interest_scores.beach,
                    "win": d.interest_scores.winter_sports,
                    "day": d.affordability.indicative_daily_cost_eur,
                    "eco": d.affordability.accommodation_economy_eur,
                    "std": d.affordability.accommodation_standard_eur,
                    "pre": d.affordability.accommodation_premium_eur,
                    "food": d.affordability.daily_food_eur,
                    "tr": d.affordability.daily_local_transport_eur,
                    "crd": d.affordability.crowding_index,
                },
            )
            conn.execute(
                text(
                    "insert into destination_poi_coverage values (:slug,100,:elig,'{}','verified')"
                ),
                {"slug": d.slug, "elig": elig},
            )
            for m in d.monthly_climate:
                conn.execute(
                    text("insert into destination_monthly_climate values (:id,:mo,:t,:p,:r)"),
                    {
                        "id": str(d.id),
                        "mo": m.month,
                        "t": m.avg_temp_c,
                        "p": m.avg_precipitation_mm,
                        "r": m.rainy_days,
                    },
                )

    with Session(engine) as session:
        repo = SQLAlchemyDestinationRepository(session)
        results = repo.list_destinations_with_climate(eligible_only=True)
        assert len(results) == 1
        assert results[0].slug == dest_ok.slug
        assert len(results[0].monthly_climate) == 12
    engine.dispose()
