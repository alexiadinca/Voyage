"""API tests for POST /api/v1/recommendations/destinations (VOY-99, VOY-101)."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.destinations import get_destination_repository
from app.api.v1.profile import get_profile_repository
from app.core.config import settings
from app.main import app
from app.schemas.auth import AuthenticatedUser
from app.schemas.destination import (
    DestinationAffordability,
    DestinationDetail,
    DestinationPlanningEligibility,
    DestinationPrimaryCategory,
    DestinationSummary,
    MonthlyClimateRecord,
)
from app.schemas.profile import InterestScores, TravelPreferences, UserProfileResponse
from app.services.destination_recommender import (
    FALLBACK_MODEL_VERSION,
    SEASONAL_SOURCE_MONTHLY,
    clear_model_cache,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_seed_catalog() -> list[DestinationDetail]:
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
                    category_counts={"museum": 25, "restaurant": 40},
                    manual_verification_status="verified",
                ),
                monthly_climate=[MonthlyClimateRecord(**m) for m in entry["monthly_climate"]],
            )
        )
    return items


class _FakeProfileRepo:
    def __init__(self, profiles: dict[UUID, UserProfileResponse]) -> None:
        self._profiles = profiles

    def get_profile(self, user_id: UUID) -> UserProfileResponse:
        return self._profiles.get(user_id, UserProfileResponse(onboarding_completed=False))


class _FakeDestinationRepo:
    def __init__(self, catalog: list[DestinationDetail]) -> None:
        self._catalog = catalog

    def list_destinations(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = False,
        search: str | None = None,
    ) -> list[DestinationSummary]:
        del search
        items = self._catalog
        if category is not None:
            items = [d for d in items if d.primary_category == category]
        if eligible_only:
            items = [
                d for d in items if d.active and d.planning_eligibility.eligible_for_full_planning
            ]
        return [DestinationSummary(**d.model_dump(exclude={"monthly_climate"})) for d in items]

    def list_destinations_with_climate(
        self,
        *,
        category: DestinationPrimaryCategory | None = None,
        eligible_only: bool = True,
    ) -> list[DestinationDetail]:
        items = self._catalog
        if category is not None:
            items = [d for d in items if d.primary_category == category]
        if eligible_only:
            items = [
                d for d in items if d.active and d.planning_eligibility.eligible_for_full_planning
            ]
        return items

    def get_destination_by_slug(self, slug: str) -> DestinationDetail | None:
        return next((d for d in self._catalog if d.slug == slug), None)


def _ski_profile() -> UserProfileResponse:
    return UserProfileResponse(
        onboarding_completed=True,
        questionnaire_version=2,
        profile_revision=1,
        interest_scores=InterestScores(
            culture=0.125,
            nature=0.875,
            adventure=0.875,
            relaxation=0.375,
            gastronomy=0.5,
            nightlife=0.375,
            beach=0.0,
            winter_sports=1.0,
        ),
        travel_preferences=TravelPreferences(
            travel_pace="active",
            climate_preference="cold",
            crowd_tolerance="medium",
            comfort_preference="standard",
        ),
    )


def _beach_profile() -> UserProfileResponse:
    return UserProfileResponse(
        onboarding_completed=True,
        questionnaire_version=2,
        profile_revision=1,
        interest_scores=InterestScores(
            culture=0.125,
            nature=0.5,
            adventure=0.25,
            relaxation=1.0,
            gastronomy=0.5,
            nightlife=0.375,
            beach=1.0,
            winter_sports=0.0,
        ),
        travel_preferences=TravelPreferences(
            travel_pace="relaxed",
            climate_preference="warm",
            crowd_tolerance="medium",
            comfort_preference="standard",
        ),
    )


@pytest.fixture(autouse=True)
def _cleanup() -> None:
    clear_model_cache()
    yield
    app.dependency_overrides.clear()
    clear_model_cache()


def test_recommendations_requires_authentication() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-01-15",
            "end_date": "2027-01-19",
            "budget_eur": 2000,
            "traveler_count": 2,
        },
    )
    assert response.status_code == 401


def _auth_user(
    user_id: UUID,
    email: str,
    *,
    onboarding_completed: bool = True,
) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id,
        email=email,
        first_name=None,
        last_name=None,
        onboarding_completed=onboarding_completed,
    )


def test_recommendations_returns_409_when_onboarding_incomplete() -> None:
    uid = uuid4()
    app.dependency_overrides[get_current_user] = lambda: _auth_user(
        uid, "new@example.com", onboarding_completed=False
    )
    app.dependency_overrides[get_profile_repository] = lambda: _FakeProfileRepo({})
    app.dependency_overrides[get_destination_repository] = lambda: _FakeDestinationRepo(
        _load_seed_catalog()
    )

    client = TestClient(app)
    response = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-01-15",
            "end_date": "2027-01-19",
            "budget_eur": 2000,
            "traveler_count": 2,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"] == "conflict"


def test_recommendations_validates_dates_duration_and_budget() -> None:
    uid = uuid4()
    app.dependency_overrides[get_current_user] = lambda: _auth_user(uid, "ski@example.com")
    app.dependency_overrides[get_profile_repository] = lambda: _FakeProfileRepo(
        {uid: _ski_profile()}
    )
    app.dependency_overrides[get_destination_repository] = lambda: _FakeDestinationRepo(
        _load_seed_catalog()
    )

    client = TestClient(app)

    # End before start -> 422.
    r_order = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-05-10",
            "end_date": "2027-05-05",
            "budget_eur": 1500,
            "traveler_count": 2,
        },
    )
    assert r_order.status_code == 422

    # Exceeds max trip duration (7 days) -> 422.
    r_long = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-05-01",
            "end_date": "2027-05-12",
            "budget_eur": 3000,
            "traveler_count": 2,
        },
    )
    assert r_long.status_code == 422

    # Non-positive budget -> 422.
    r_budget = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-05-01",
            "end_date": "2027-05-04",
            "budget_eur": 0,
            "traveler_count": 2,
        },
    )
    assert r_budget.status_code == 422


def test_recommendations_returns_full_voy99_contract_and_separates_two_distinct_profiles() -> None:
    ski_uid = uuid4()
    beach_uid = uuid4()
    catalog = _load_seed_catalog()
    profiles = {ski_uid: _ski_profile(), beach_uid: _beach_profile()}

    active_user = {"id": ski_uid, "email": "ski@example.com"}
    app.dependency_overrides[get_current_user] = lambda: _auth_user(
        active_user["id"], active_user["email"]
    )
    app.dependency_overrides[get_profile_repository] = lambda: _FakeProfileRepo(profiles)
    app.dependency_overrides[get_destination_repository] = lambda: _FakeDestinationRepo(catalog)

    client = TestClient(app)

    # Profile 1: Winter Ski Purist in January.
    r_ski = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-01-15",
            "end_date": "2027-01-20",
            "budget_eur": 2200,
            "traveler_count": 2,
        },
    )
    assert r_ski.status_code == 200
    body_ski = r_ski.json()

    assert body_ski["model_version"] == "destination_ranker_ridge_v1"
    assert body_ski["is_fallback"] is False
    assert body_ski["seasonal_source"] == SEASONAL_SOURCE_MONTHLY
    assert body_ski["trip_days"] == 6
    assert body_ski["total"] == 35
    assert len(body_ski["items"]) == 35
    # Valid ISO timestamp.
    datetime.fromisoformat(body_ski["ranked_at"])

    first = body_ski["items"][0]
    assert first["model_version"] == "destination_ranker_ridge_v1"
    assert 0.0 <= first["compatibility_score"] <= 100.0
    assert first["estimated_cost_eur"] > 0.0
    assert first["budget_fit"] in ("within", "above")
    assert len(first["recommendation_reasons"]) >= 1
    assert first["climate"]["months"] == [1]

    # Profile 2: Tropical Beach Relaxer in July (VOY-101 distinct profile verification).
    active_user["id"] = beach_uid
    active_user["email"] = "beach@example.com"
    r_beach = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-07-10",
            "end_date": "2027-07-15",
            "budget_eur": 2200,
            "traveler_count": 2,
        },
    )
    assert r_beach.status_code == 200
    body_beach = r_beach.json()

    ski_top5 = [item["slug"] for item in body_ski["items"][:5]]
    beach_top5 = [item["slug"] for item in body_beach["items"][:5]]
    assert "val-thorens" in ski_top5
    assert "punta-cana" in beach_top5
    assert set(ski_top5).isdisjoint(set(beach_top5))

    # Optional category filter works cleanly.
    r_cat = client.post(
        "/api/v1/recommendations/destinations",
        json={
            "start_date": "2027-07-10",
            "end_date": "2027-07-15",
            "budget_eur": 2200,
            "traveler_count": 2,
            "category": "beach_seaside",
        },
    )
    assert r_cat.status_code == 200
    cat_items = r_cat.json()["items"]
    assert len(cat_items) == 11
    assert all(item["primary_category"] == "beach_seaside" for item in cat_items)


def test_recommendations_logged_weighted_baseline_fallback_over_http(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    uid = uuid4()
    app.dependency_overrides[get_current_user] = lambda: _auth_user(uid, "ski@example.com")
    app.dependency_overrides[get_profile_repository] = lambda: _FakeProfileRepo(
        {uid: _ski_profile()}
    )
    app.dependency_overrides[get_destination_repository] = lambda: _FakeDestinationRepo(
        _load_seed_catalog()
    )
    monkeypatch.setattr(settings, "model_artifact_path", str(tmp_path / "missing_model.joblib"))

    client = TestClient(app)
    with caplog.at_level(logging.WARNING, logger="app.services.destination_recommender"):
        response = client.post(
            "/api/v1/recommendations/destinations",
            json={
                "start_date": "2027-01-15",
                "end_date": "2027-01-19",
                "budget_eur": 2000,
                "traveler_count": 2,
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["is_fallback"] is True
    assert body["model_version"] == FALLBACK_MODEL_VERSION
    assert body["total"] == 35
    assert all(item["model_version"] == FALLBACK_MODEL_VERSION for item in body["items"])
    assert any("falling back" in rec.message for rec in caplog.records)


def test_openapi_documents_destination_recommendations_endpoint() -> None:
    schema = app.openapi()
    path = schema["paths"].get("/api/v1/recommendations/destinations")
    assert path is not None
    assert "post" in path
    assert "200" in path["post"]["responses"]
    assert "409" in path["post"]["responses"]
