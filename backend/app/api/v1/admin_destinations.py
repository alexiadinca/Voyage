from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.database import get_db
from app.repositories.admin_destination_repository import (
    AdminDestinationRepository,
    SQLAlchemyAdminDestinationRepository,
)
from app.schemas.admin_destinations import (
    DestinationFeatureChangeListResponse,
    DestinationFeaturesPatchRequest,
    DestinationFeaturesUpdateResponse,
)
from app.schemas.common import ErrorResponse

router = APIRouter(prefix="/admin/destinations", tags=["admin"])


def get_admin_destination_repository(
    db: Annotated[Session, Depends(get_db)],
) -> AdminDestinationRepository:
    """Provide the admin destination review repository for request handlers."""
    return SQLAlchemyAdminDestinationRepository(db)


AdminDestinationRepo = Annotated[
    AdminDestinationRepository, Depends(get_admin_destination_repository)
]


@router.patch(
    "/{slug}/features",
    response_model=DestinationFeaturesUpdateResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Update destination review scores and EUR cost inputs",
)
def patch_destination_features(
    slug: str,
    payload: DestinationFeaturesPatchRequest,
    # When VOY-133 merges, switch CurrentUser to require_admin.
    user: CurrentUser,
    repo: AdminDestinationRepo,
) -> DestinationFeaturesUpdateResponse:
    """Partially update editable destination features, recalculate daily cost, and log changes."""
    result = repo.update_destination_features(
        slug,
        payload,
        changed_by=user.id,
        changed_by_email=user.email,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{slug.strip().lower()}' was not found.",
        )
    return result


@router.get(
    "/changes",
    response_model=DestinationFeatureChangeListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="List logged destination feature changes newest first",
)
def list_destination_feature_changes(
    # When VOY-133 merges, switch CurrentUser to require_admin.
    _user: CurrentUser,
    repo: AdminDestinationRepo,
    slug: Annotated[
        str | None,
        Query(description="Optional destination slug filter."),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=500, description="Maximum number of log entries to return."),
    ] = 200,
) -> DestinationFeatureChangeListResponse:
    """Return audit history of destination score and cost corrections."""
    return repo.list_feature_changes(slug=slug, limit=limit)
