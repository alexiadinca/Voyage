"""API integration tests for POST /api/v1/recommendations/pois (VOY-21, Model 2)."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.destinations import get_poi_repository
from app.api.v1.profile import get_profile_repository
from app.api.v1.trips import get_trip_repository
from app.core.config import settings
from app.main import app
from app.ml.poi_features import parse_tag_collection
from app.schemas.auth import AuthenticatedUser
from app.schemas.poi import DestinationPOIsResponse, POIItem
from app.schemas.profile import InterestScores, TravelPreferences, UserProfileResponse
from app.schemas.trip import (
    EffectiveTripPreferences,
    TripDestinationSummary,
    TripDraftResponse,
    TripPreferenceOverrides,
)
from app.services.poi_recommender import FALLBACK_MODEL_VERSION, clear_poi_model_cache

REPO_ROOT = Path(__file__).resolve().parents[2]
POI_SNAPSHOT_PATH = REPO_ROOT / "ml" / "data" / "curated_poi_sample_v1.csv"


def _load_city_pois_map() -> dict[str, list[POIItem]]:
    df = pd.read_csv(POI_SNAPSHOT_PATH, keep_default_na=True)
    by_slug: dict[str, list[POIItem]] = {}
    for rec in df.to_dict(orient="records"):
        slug = str(rec["destination_slug"])
        by_slug.setdefault(slug, []).append(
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
    return by_slug


class _FakeProfileRepo:
    def __init__(self, profiles: dict[UUID, UserProfileResponse]) -> None:
        self._profiles = profiles

    def get_profile(self, user_id: UUID) -> UserProfileResponse:
        return self._profiles.get(user_id, UserProfileResponse(onboarding_completed=False))


class _FakePOIRepo:
    def __init__(self, by_slug: dict[str, list[POIItem]]) -> None:
        self._by_slug = by_slug

    def get_destination_pois(
        self,
        slug: str,
        *,
        categories: list[str] | None = None,
        search: str | None = None,
        indoor_outdoor: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> DestinationPOIsResponse | None:
        del search, indoor_outdoor
        items = self._by_slug.get(slug)
        if items is None:
            return None
        filtered = (
            [p for p in items if p.category in set(categories)] if categories else list(items)
        )
        sliced = filtered[offset : offset + limit]
        return DestinationPOIsResponse(
            destination_slug=slug,
            items=sliced,
            total=len(filtered),
            limit=limit,
            offset=offset,
            eligible_for_full_planning=True,
        )


class _FakeTripRepo:
    def __init__(self, trips: dict[tuple[UUID, UUID], TripDraftResponse]) -> None:
        self._trips = trips

    def get_trip(self, trip_id: UUID, user_id: UUID) -> TripDraftResponse | None:
        return self._trips.get((trip_id, user_id))


def _make_profile(
    *,
    culture: float = 0.9,
    nightlife: float = 0.1,
    gastronomy: float = 0.85,
    crowd: str = "low",
    comfort: str = "standard",
    place_tags: list[str] | None = None,
) -> UserProfileResponse:
    return UserProfileResponse(
        onboarding_completed=True,
        questionnaire_version=2,
        profile_revision=1,
        completed_at=datetime.now(UTC),
        interest_scores=InterestScores(
            culture=culture,
            nature=0.4,
            adventure=0.2,
            relaxation=0.7,
            gastronomy=gastronomy,
            nightlife=nightlife,
            beach=0.2,
            winter_sports=0.0,
        ),
        travel_preferences=TravelPreferences(
            travel_pace="balanced",
            climate_preference="mild",
            crowd_tolerance=crowd,
            comfort_preference=comfort,
        ),
        place_tags=place_tags if place_tags is not None else ["history", "specialty_coffee"],
    )


def _auth_user(
    user_id: UUID, email: str, *, onboarding_completed: bool = True
) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id,
        email=email,
        first_name="Test",
        last_name="Traveler",
        onboarding_completed=onboarding_completed,
    )


@pytest.fixture
def api_setup():
    clear_poi_model_cache()
    user_id = uuid4()
    other_user_id = uuid4()
    trip_id = uuid4()
    dest_id = uuid4()

    profiles = {
        user_id: _make_profile(
            culture=0.95,
            nightlife=0.1,
            gastronomy=0.85,
            place_tags=["history", "art_galleries", "specialty_coffee"],
        ),
        other_user_id: _make_profile(
            culture=0.2,
            nightlife=1.0,
            gastronomy=0.75,
            crowd="high",
            comfort="economy",
            place_tags=["electronic_clubs", "cocktail_bars", "street_food"],
        ),
    }

    now = datetime.now(UTC)
    trip = TripDraftResponse(
        id=trip_id,
        user_id=user_id,
        destination_id=dest_id,
        destination=TripDestinationSummary(
            id=dest_id,
            slug="bucharest",
            city="Bucharest",
            country="Romania",
            primary_category="city_break_cultural",
            latitude=44.43,
            longitude=26.10,
            timezone="Europe/Bucharest",
            eligible_for_full_planning=True,
            usable_poi_count=200,
        ),
        status="draft",
        start_date=date(2026, 7, 10),
        end_date=date(2026, 7, 12),
        trip_days=3,
        total_budget_eur=Decimal("900.00"),
        traveler_count=2,
        travel_group="couple",
        children_count=0,
        budget_per_person_eur=Decimal("450.00"),
        preference_overrides=TripPreferenceOverrides(),
        effective_preferences=EffectiveTripPreferences(
            travel_pace="relaxed",
            climate_preference="mild",
            crowd_tolerance="low",
            comfort_preference="premium",
            interest_scores=InterestScores(
                culture=0.95,
                nature=0.4,
                adventure=0.2,
                relaxation=0.8,
                gastronomy=0.9,
                nightlife=0.1,
                beach=0.2,
                winter_sports=0.0,
            ),
        ),
        profile_revision=1,
        created_at=now,
        updated_at=now,
    )

    active_user = {"user": _auth_user(user_id, "traveler@example.com")}
    pois_map = _load_city_pois_map()

    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_profile_repository] = lambda: _FakeProfileRepo(profiles)
    app.dependency_overrides[get_poi_repository] = lambda: _FakePOIRepo(pois_map)
    app.dependency_overrides[get_trip_repository] = lambda: _FakeTripRepo(
        {(trip_id, user_id): trip}
    )

    try:
        yield {
            "client": TestClient(app),
            "active_user": active_user,
            "user_id": user_id,
            "other_user_id": other_user_id,
            "trip_id": trip_id,
            "profiles": profiles,
        }
    finally:
        app.dependency_overrides.clear()


def test_recommend_pois_returns_diverse_top_15_and_separates_two_profiles(api_setup) -> None:
    client: TestClient = api_setup["client"]

    resp_a = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "top_k": 15},
    )
    assert resp_a.status_code == 200
    body_a = resp_a.json()
    assert body_a["destination_slug"] == "bucharest"
    assert body_a["model_version"] == "poi_ranker_hgb_v1"
    assert body_a["is_fallback"] is False
    assert body_a["has_place_tags"] is True
    assert body_a["total_candidates"] == 200
    assert body_a["total_returned"] == 15
    assert [item["top_pick_rank"] for item in body_a["items"]] == list(range(1, 16))
    assert all(item["is_top_pick"] for item in body_a["items"])
    assert all(len(item["recommendation_reasons"]) >= 1 for item in body_a["items"])

    # Switch to contrasting nightlife user and confirm distinct Top 15.
    api_setup["active_user"]["user"] = _auth_user(
        api_setup["other_user_id"],
        "nightowl@example.com",
    )
    resp_b = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "top_k": 15},
    )
    assert resp_b.status_code == 200
    body_b = resp_b.json()
    ids_a = {item["poi_id"] for item in body_a["items"]}
    ids_b = {item["poi_id"] for item in body_b["items"]}
    assert len(ids_a & ids_b) <= 5


def test_recommend_pois_include_all_and_category_filter(api_setup) -> None:
    client: TestClient = api_setup["client"]

    resp = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "top_k": 10, "include_all": True},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_returned"] == 200
    assert sum(1 for item in body["items"] if item["is_top_pick"]) == 10

    cat_resp = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "categories": ["museum", "cafe"], "top_k": 10},
    )
    assert cat_resp.status_code == 200
    assert all(item["category"] in {"museum", "cafe"} for item in cat_resp.json()["items"])


def test_recommend_pois_trip_id_scoping_and_destination_validation(api_setup) -> None:
    client: TestClient = api_setup["client"]
    trip_id = str(api_setup["trip_id"])

    ok = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "trip_id": trip_id, "top_k": 5},
    )
    assert ok.status_code == 200
    assert ok.json()["total_returned"] == 5

    # Mismatched destination slug vs trip's destination returns 409.
    mismatch = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "paris", "trip_id": trip_id},
    )
    assert mismatch.status_code == 409

    # Foreign user cannot reference another user's trip -> 404.
    api_setup["active_user"]["user"] = _auth_user(
        api_setup["other_user_id"],
        "nightowl@example.com",
    )
    foreign = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest", "trip_id": trip_id},
    )
    assert foreign.status_code == 404


def test_recommend_pois_errors_and_logged_fallback(
    api_setup,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client: TestClient = api_setup["client"]

    # Unknown destination -> 404.
    unknown = client.post("/api/v1/recommendations/pois", json={"destination_slug": "atlantis"})
    assert unknown.status_code == 404

    # Incomplete onboarding -> 409.
    incomplete_id = uuid4()
    api_setup["active_user"]["user"] = _auth_user(
        incomplete_id,
        "new@example.com",
        onboarding_completed=False,
    )
    incomplete = client.post(
        "/api/v1/recommendations/pois",
        json={"destination_slug": "bucharest"},
    )
    assert incomplete.status_code == 409

    # Missing artifact -> logged fallback to curated_heuristic_v1.
    api_setup["active_user"]["user"] = _auth_user(
        api_setup["user_id"],
        "traveler@example.com",
    )
    monkeypatch.setattr(settings, "poi_model_artifact_path", str(tmp_path / "missing.joblib"))
    clear_poi_model_cache()
    with caplog.at_level(logging.WARNING, logger="app.services.poi_recommender"):
        fb = client.post(
            "/api/v1/recommendations/pois",
            json={"destination_slug": "bucharest", "top_k": 10},
        )
    assert fb.status_code == 200
    body = fb.json()
    assert body["is_fallback"] is True
    assert body["model_version"] == FALLBACK_MODEL_VERSION
    assert body["total_returned"] == 10
    assert any("falling back to 'curated_heuristic_v1'" in rec.message for rec in caplog.records)
