"""ML destination recommendation endpoints (VOY-98, VOY-99, Spec §14.2–14.4)."""

from uuid import UUID

from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUser
from app.api.v1.destinations import DestinationRepo
from app.api.v1.profile import ProfileRepo
from app.core.rate_limit import limiter
from app.schemas.common import ErrorResponse
from app.schemas.recommendation import (
    DestinationRecommendationItem,
    DestinationRecommendationRequest,
    DestinationRecommendationsResponse,
    RecommendationClimateSummary,
)
from app.services.destination_recommender import (
    rank_destinations,
    traveler_input_from_profile,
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
