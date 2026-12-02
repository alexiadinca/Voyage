from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.v1.profile import ProfileRepo
from app.core.database import get_db
from app.repositories.trip_repository import SQLAlchemyTripRepository, TripRepository
from app.schemas.common import ErrorDetail, ErrorResponse
from app.schemas.trip import (
    TripDestinationAssignRequest,
    TripDraftCreateRequest,
    TripDraftResponse,
    TripDraftUpdateRequest,
)
from app.services.trip_draft import (
    TripProfileIncompleteError,
    TripValidationError,
    build_trip_draft,
    validate_destination_candidate,
)

router = APIRouter(prefix="/trips", tags=["trips"])


def get_trip_repository(
    db: Annotated[Session, Depends(get_db)],
) -> TripRepository:
    """Provide the trip persistence implementation for request handlers."""
    return SQLAlchemyTripRepository(db)


TripRepo = Annotated[TripRepository, Depends(get_trip_repository)]


def _build_draft_for_user(
    *,
    user_id: UUID,
    trip_repo: TripRepository,
    profile_repo: ProfileRepo,
    start_date,
    end_date,
    total_budget_eur,
    traveler_count,
    destination_id: UUID | None,
    preference_overrides,
):
    if destination_id is not None:
        candidate = trip_repo.get_destination_candidate(destination_id=destination_id)
        validate_destination_candidate(candidate, field_name="destination_id")

    profile = profile_repo.get_profile(user_id)
    try:
        return build_trip_draft(
            profile=profile,
            start_date=start_date,
            end_date=end_date,
            total_budget_eur=total_budget_eur,
            traveler_count=traveler_count,
            destination_id=destination_id,
            preference_overrides=preference_overrides,
        )
    except TripProfileIncompleteError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=TripDraftResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Create a private trip draft",
)
def create_trip_draft(
    payload: TripDraftCreateRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
    profile_repo: ProfileRepo,
) -> TripDraftResponse:
    """Validate trip constraints, merge optional overrides, and persist a private draft."""
    computed = _build_draft_for_user(
        user_id=user.id,
        trip_repo=trip_repo,
        profile_repo=profile_repo,
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_budget_eur=payload.total_budget_eur,
        traveler_count=payload.traveler_count,
        destination_id=payload.destination_id,
        preference_overrides=payload.preference_overrides,
    )
    return trip_repo.create_trip(user.id, computed)


@router.get(
    "/{trip_id}",
    response_model=TripDraftResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get an owner-scoped trip by ID",
)
def read_trip_draft(
    trip_id: UUID,
    user: CurrentUser,
    trip_repo: TripRepo,
) -> TripDraftResponse:
    """Return one trip belonging to the authenticated user, or 404 if missing."""
    trip = trip_repo.get_trip(trip_id, user.id)
    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    return trip


@router.patch(
    "/{trip_id}",
    response_model=TripDraftResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Update a private trip draft",
)
def update_trip_draft(
    trip_id: UUID,
    payload: TripDraftUpdateRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
    profile_repo: ProfileRepo,
) -> TripDraftResponse:
    """Partially update a private trip draft and recompute duration, budget, and preferences."""
    existing = trip_repo.get_trip(trip_id, user.id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    if existing.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft trips can be updated.",
        )

    fields_set = payload.model_fields_set
    null_errors: list[ErrorDetail] = []
    for required_field in ("start_date", "end_date", "total_budget_eur", "traveler_count"):
        if required_field in fields_set and getattr(payload, required_field) is None:
            null_errors.append(
                ErrorDetail(
                    field=required_field,
                    message=f"{required_field} cannot be null.",
                    type="null_not_allowed",
                ),
            )
    if null_errors:
        raise TripValidationError("Trip draft validation failed.", details=null_errors)

    start_date = (
        payload.start_date
        if "start_date" in fields_set and payload.start_date is not None
        else existing.start_date
    )
    end_date = (
        payload.end_date
        if "end_date" in fields_set and payload.end_date is not None
        else existing.end_date
    )
    total_budget_eur = (
        payload.total_budget_eur
        if "total_budget_eur" in fields_set and payload.total_budget_eur is not None
        else existing.total_budget_eur
    )
    traveler_count = (
        payload.traveler_count
        if "traveler_count" in fields_set and payload.traveler_count is not None
        else existing.traveler_count
    )
    destination_id = (
        payload.destination_id if "destination_id" in fields_set else existing.destination_id
    )
    preference_overrides = (
        payload.preference_overrides
        if "preference_overrides" in fields_set
        else existing.preference_overrides
    )

    computed = _build_draft_for_user(
        user_id=user.id,
        trip_repo=trip_repo,
        profile_repo=profile_repo,
        start_date=start_date,
        end_date=end_date,
        total_budget_eur=total_budget_eur,
        traveler_count=traveler_count,
        destination_id=destination_id,
        preference_overrides=preference_overrides,
    )

    updated = trip_repo.update_trip_draft(trip_id, user.id, computed)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft trips can be updated.",
        )
    return updated


@router.put(
    "/{trip_id}/destination",
    response_model=TripDraftResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Associate an eligible destination with a trip draft",
)
def assign_trip_destination(
    trip_id: UUID,
    payload: TripDestinationAssignRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
) -> TripDraftResponse:
    """Validate destination eligibility and attach the chosen city to an owner-scoped draft."""
    existing = trip_repo.get_trip(trip_id, user.id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    if existing.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft trips can change their destination.",
        )

    field_name = "destination_id" if payload.destination_id is not None else "destination_slug"
    candidate = trip_repo.get_destination_candidate(
        destination_id=payload.destination_id,
        destination_slug=payload.destination_slug,
    )
    validated = validate_destination_candidate(candidate, field_name=field_name)

    updated = trip_repo.set_trip_destination(trip_id, user.id, validated.id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft trips can change their destination.",
        )
    return updated
