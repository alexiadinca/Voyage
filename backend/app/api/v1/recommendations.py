from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser
from app.api.v1.destinations import DestinationRepo, POIRepo
from app.api.v1.profile import ProfileRepo
from app.api.v1.trips import TripRepo
from app.repositories.poi_repository import POIRepositoryError
from app.schemas.common import ErrorResponse
from app.schemas.poi_recommendation import POIRecommendationRequest, POIRecommendationsResponse
from app.services.poi_recommender import rank_destination_pois

router = APIRouter(prefix="/recommendations", tags=["destinations"])


@router.post(
    "/pois",
    response_model=POIRecommendationsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Generate personalized POI ranking and diverse Top 15 highlights",
)
def recommend_pois(
    payload: POIRecommendationRequest,
    user: CurrentUser,
    profile_repo: ProfileRepo,
    dest_repo: DestinationRepo,
    poi_repo: POIRepo,
    trip_repo: TripRepo,
) -> POIRecommendationsResponse:
    """Rank stored destination POIs with 50/20/15/15 weights and diversity-aware Top-N selection."""
    trip_days: int | None = None
    if payload.trip_id is not None:
        trip = trip_repo.get_trip(payload.trip_id, user.id)
        if trip is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trip not found.",
            )
        if trip.destination_id is None or trip.destination is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Associate an eligible destination with this trip "
                    "before requesting POI recommendations."
                ),
            )
        destination_slug = trip.destination.slug
        start_date = payload.start_date or trip.start_date
        end_date = payload.end_date or trip.end_date
        budget_per_person_eur = (
            payload.budget_per_person_eur
            if payload.budget_per_person_eur is not None
            else float(trip.budget_per_person_eur)
        )
        trip_days = trip.trip_days
        interests = trip.effective_preferences.interest_scores
        comfort_preference = trip.effective_preferences.comfort_preference
    else:
        assert payload.destination_slug is not None
        destination_slug = payload.destination_slug.strip().lower()
        profile = profile_repo.get_profile(user.id)
        if (
            not profile.onboarding_completed
            or profile.interest_scores is None
            or profile.travel_preferences is None
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Complete your travel preferences onboarding "
                    "before requesting personalized POI recommendations."
                ),
            )
        start_date = payload.start_date
        end_date = payload.end_date
        budget_per_person_eur = payload.budget_per_person_eur
        interests = profile.interest_scores
        comfort_preference = profile.travel_preferences.comfort_preference

    destination_detail = dest_repo.get_destination_by_slug(destination_slug)
    if destination_detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{destination_slug}' was not found.",
        )

    categories = list(payload.categories) if payload.categories else None
    try:
        poi_page = poi_repo.get_destination_pois(
            destination_slug,
            categories=categories,
            limit=1000,
            offset=0,
        )
    except POIRepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if poi_page is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{destination_slug}' was not found.",
        )

    return rank_destination_pois(
        poi_page.items,
        destination_slug=destination_slug,
        interests=interests,
        comfort_preference=comfort_preference,
        budget_per_person_eur=budget_per_person_eur,
        trip_days=trip_days,
        start_date=start_date,
        end_date=end_date,
        monthly_climate=destination_detail.monthly_climate,
        top_n=payload.top_n,
        limit=payload.limit,
        trip_id=payload.trip_id,
        source_attribution=poi_page.source_attribution,
    )
