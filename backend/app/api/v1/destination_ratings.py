from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.database import get_db
from app.repositories.destination_rating_repository import (
    DestinationRatingRepository,
    SQLAlchemyDestinationRatingRepository,
)
from app.schemas.common import ErrorResponse
from app.schemas.destination_rating import (
    DestinationRatingsResponse,
    DestinationRatingUpdateRequest,
    TopDestinationsUpdateRequest,
)

router = APIRouter(prefix="/profile/destination-ratings", tags=["profiles"])


def get_destination_rating_repository(
    db: Annotated[Session, Depends(get_db)],
) -> DestinationRatingRepository:
    """Provide the destination rating persistence implementation for request handlers."""
    return SQLAlchemyDestinationRatingRepository(db)


DestinationRatingRepo = Annotated[
    DestinationRatingRepository, Depends(get_destination_rating_repository)
]


@router.get(
    "",
    response_model=DestinationRatingsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get the traveler's destination ratings and top five",
)
def read_destination_ratings(
    user: CurrentUser,
    repo: DestinationRatingRepo,
) -> DestinationRatingsResponse:
    """Return every current answer and the ordered top list. Requires a completed questionnaire."""
    return repo.get_ratings(user.id)


# Declared before the {destination_id} route so that "top" is not read as a destination ID.
@router.put(
    "/top",
    response_model=DestinationRatingsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Replace the traveler's ordered top five destinations",
)
def replace_top_destinations(
    payload: TopDestinationsUpdateRequest,
    user: CurrentUser,
    repo: DestinationRatingRepo,
) -> DestinationRatingsResponse:
    """Store zero to five visited or wanted destinations, favorite first."""
    return repo.replace_top(user.id, payload.destination_ids)


@router.put(
    "/{destination_id}",
    response_model=DestinationRatingsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Save the traveler's answer for one destination",
)
def save_destination_rating(
    destination_id: UUID,
    payload: DestinationRatingUpdateRequest,
    user: CurrentUser,
    repo: DestinationRatingRepo,
) -> DestinationRatingsResponse:
    """Replace the answer; an answer that cannot be ranked also leaves the top five."""
    return repo.save_rating(user.id, destination_id, payload)
