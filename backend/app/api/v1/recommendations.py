"""ML destination and POI recommendation endpoints (VOY-21, VOY-98, VOY-99, Spec §14.2–14.4)."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import CurrentUser
from app.api.v1.destinations import DestinationRepo, POIRepo
from app.api.v1.profile import ProfileRepo
from app.api.v1.trips import TripRepo
from app.core.rate_limit import limiter
from app.repositories.poi_repository import POIRepositoryError
from app.schemas.common import ErrorResponse
from app.schemas.recommendation import (
    DestinationRecommendationItem,
    DestinationRecommendationRequest,
    DestinationRecommendationsResponse,
    POIRecommendationItem,
    POIRecommendationRequest,
    POIRecommendationsResponse,
    RecommendationClimateSummary,
)
from app.services.destination_recommender import (
    rank_destinations,
    traveler_input_from_profile,
)
from app.services.poi_recommender import (
    rank_pois,
)
from app.services.poi_recommender import (
    traveler_input_from_profile as poi_traveler_input_from_profile,
)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post(
    "/destinations",
    response_model=DestinationRecommendationsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_429_TOO_MANY_REQUESTS: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Generate personalized ML destination recommendations",
)
@limiter.limit("60/minute")
def recommend_destinations(
    request: Request,
    payload: DestinationRecommendationRequest,
    user: CurrentUser,
    profile_repo: ProfileRepo,
    destination_repo: DestinationRepo,
) -> DestinationRecommendationsResponse:
    """Rank active eligible destinations for the authenticated traveler and trip inputs."""
    del request
    profile = profile_repo.get_profile(user.id)
    traveler = traveler_input_from_profile(
        profile,
        climate_preference_override=payload.climate_preference,
        comfort_preference_override=payload.comfort_preference,
        crowd_tolerance_override=payload.crowd_tolerance,
        travel_pace_override=payload.travel_pace,
    )

    eligible_destinations = destination_repo.list_destinations_with_climate(
        category=payload.category,
        eligible_only=True,
    )

    ranking = rank_destinations(
        traveler=traveler,
        destinations=eligible_destinations,
        start_date=payload.start_date,
        end_date=payload.end_date,
        budget_eur=payload.budget_eur,
        traveler_count=payload.traveler_count,
    )

    trip_days = (payload.end_date - payload.start_date).days + 1
    items = [
        DestinationRecommendationItem(
            destination_id=UUID(item.destination_id),
            slug=item.slug,
            city=item.city,
            country=item.country,
            primary_category=item.primary_category,
            compatibility_score=item.compatibility_score,
            estimated_cost_eur=float(item.estimated_cost_eur),
            indicative_daily_cost_eur=float(item.indicative_daily_cost_eur),
            budget_fit=item.budget_fit,
            climate=(
                RecommendationClimateSummary(
                    months=list(item.climate.months),
                    avg_temp_c=round(item.climate.avg_temp_c, 1),
                    rainy_days=round(item.climate.rainy_days, 1),
                )
                if item.climate is not None
                else None
            ),
            recommendation_reasons=list(item.recommendation_reasons),
            model_version=ranking.model_version,
        )
        for item in ranking.items
    ]

    return DestinationRecommendationsResponse(
        model_version=ranking.model_version,
        is_fallback=ranking.is_fallback,
        ranked_at=ranking.ranked_at,
        seasonal_source=ranking.seasonal_source,
        trip_days=trip_days,
        budget_eur=float(payload.budget_eur),
        traveler_count=payload.traveler_count,
        total=len(items),
        items=items,
    )


@router.post(
    "/pois",
    response_model=POIRecommendationsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_429_TOO_MANY_REQUESTS: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Generate personalized Model 2 POI recommendations for a destination",
)
@limiter.limit("60/minute")
def recommend_pois(
    request: Request,
    payload: POIRecommendationRequest,
    user: CurrentUser,
    profile_repo: ProfileRepo,
    poi_repo: POIRepo,
    trip_repo: TripRepo,
) -> POIRecommendationsResponse:
    """Rank curated destination POIs for the authenticated traveler using Model 2."""
    del request
    effective_preferences = None
    if payload.trip_id is not None:
        trip = trip_repo.get_trip(payload.trip_id, user.id)
        if trip is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trip not found.",
            )
        if (
            trip.destination is not None
            and trip.destination.slug.lower() != payload.destination_slug
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Trip destination '{trip.destination.slug}' does not match requested "
                    f"destination '{payload.destination_slug}'."
                ),
            )
        effective_preferences = trip.effective_preferences

    profile = profile_repo.get_profile(user.id)
    traveler = poi_traveler_input_from_profile(
        profile,
        effective_preferences=effective_preferences,
        crowd_tolerance_override=payload.crowd_tolerance,
        comfort_preference_override=payload.comfort_preference,
        travel_pace_override=payload.travel_pace,
    )

    try:
        pois_response = poi_repo.get_destination_pois(
            payload.destination_slug,
            categories=list(payload.categories) if payload.categories else None,
            limit=1000,
        )
    except POIRepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if pois_response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{payload.destination_slug}' was not found.",
        )

    ranking = rank_pois(
        traveler=traveler,
        pois=pois_response.items,
        destination_slug=pois_response.destination_slug,
        top_k=payload.top_k,
        include_all=payload.include_all,
    )

    items = [
        POIRecommendationItem(
            poi_id=entry.poi.id,
            name=entry.poi.name,
            category=entry.poi.category,
            interest_tags=list(entry.poi.interest_tags),
            latitude=entry.poi.latitude,
            longitude=entry.poi.longitude,
            compatibility_score=entry.compatibility_score,
            is_top_pick=entry.is_top_pick,
            top_pick_rank=entry.top_pick_rank,
            is_hidden_gem=entry.poi.is_hidden_gem,
            rating=entry.poi.rating,
            review_count=entry.poi.review_count,
            visit_duration_minutes=entry.poi.visit_duration_minutes,
            admission_cost_eur=entry.poi.admission_cost_eur,
            admission_fee_status=entry.poi.admission_fee_status,
            opening_hours=entry.poi.opening_hours,
            indoor_outdoor=entry.poi.indoor_outdoor,
            image_url=entry.poi.image_url,
            recommendation_reasons=list(entry.recommendation_reasons),
            model_version=ranking.model_version,
        )
        for entry in ranking.items
    ]

    return POIRecommendationsResponse(
        destination_slug=ranking.destination_slug,
        model_version=ranking.model_version,
        is_fallback=ranking.is_fallback,
        ranked_at=ranking.ranked_at,
        top_k=ranking.top_k,
        total_candidates=ranking.total_candidates,
        total_returned=len(items),
        has_place_tags=ranking.has_place_tags,
        items=items,
    )
