from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.repositories.destination_repository import (
    DestinationRepository,
    SQLAlchemyDestinationRepository,
)
from app.schemas.common import ErrorResponse
from app.schemas.destination import (
    DestinationDetail,
    DestinationListResponse,
    DestinationPrimaryCategory,
)

router = APIRouter(prefix="/destinations", tags=["destinations"])


def get_destination_repository(
    db: Annotated[Session, Depends(get_db)],
) -> DestinationRepository:
    """Provide the destination catalog repository for request handlers."""
    return SQLAlchemyDestinationRepository(db)


DestinationRepo = Annotated[DestinationRepository, Depends(get_destination_repository)]


@router.get(
    "",
    response_model=DestinationListResponse,
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="List supported Voyage destinations",
)
def list_destinations(
    repo: DestinationRepo,
    category: Annotated[
        DestinationPrimaryCategory | None,
        Query(description="Optional primary tourism category filter."),
    ] = None,
    eligible_only: Annotated[
        bool,
        Query(description="When true, return only active destinations eligible for full planning."),
    ] = False,
    search: Annotated[
        str | None,
        Query(description="Optional case-insensitive search against city, country, or slug."),
    ] = None,
) -> DestinationListResponse:
    """Return supported catalog destinations with feature scores and planning eligibility."""
    items = repo.list_destinations(
        category=category,
        eligible_only=eligible_only,
        search=search,
    )
    return DestinationListResponse(items=items, total=len(items))


@router.get(
    "/{slug}",
    response_model=DestinationDetail,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get one destination by slug",
)
def read_destination(slug: str, repo: DestinationRepo) -> DestinationDetail:
    """Return full destination metadata, feature scores, eligibility, and monthly climate."""
    destination = repo.get_destination_by_slug(slug)
    if destination is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{slug}' was not found.",
        )
    return destination
