from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.repositories.destination_repository import (
    DestinationRepository,
    SQLAlchemyDestinationRepository,
)
from app.repositories.poi_repository import (
    POIRepository,
    POIRepositoryError,
    SQLAlchemyPOIRepository,
)
from app.schemas.common import ErrorResponse
from app.schemas.destination import (
    DestinationDetail,
    DestinationListResponse,
    DestinationPrimaryCategory,
)
from app.schemas.poi import (
    VALID_POI_CATEGORIES,
    DestinationPOIsResponse,
    IndoorOutdoor,
)

router = APIRouter(prefix="/destinations", tags=["destinations"])


def get_destination_repository(
    db: Annotated[Session, Depends(get_db)],
) -> DestinationRepository:
    """Provide the destination catalog repository for request handlers."""
    return SQLAlchemyDestinationRepository(db)


def get_poi_repository(
    db: Annotated[Session, Depends(get_db)],
) -> POIRepository:
    """Provide the POI catalog repository for destination endpoints."""
    return SQLAlchemyPOIRepository(db)


DestinationRepo = Annotated[DestinationRepository, Depends(get_destination_repository)]
POIRepo = Annotated[POIRepository, Depends(get_poi_repository)]


def _parse_categories(raw_categories: list[str] | None) -> list[str] | None:
    if raw_categories is None:
        return None

    parsed: list[str] = []
    seen: set[str] = set()
    invalid: list[str] = []

    for raw in raw_categories:
        for token in raw.split(","):
            cleaned = token.strip().lower()
            if not cleaned:
                continue
            if cleaned not in VALID_POI_CATEGORIES:
                invalid.append(cleaned)
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                parsed.append(cleaned)

    if invalid:
        allowed = ", ".join(VALID_POI_CATEGORIES)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported category filter: {', '.join(invalid)}. Allowed: {allowed}.",
        )

    if not parsed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Category filter cannot be empty.",
        )

    return parsed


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


@router.get(
    "/{slug}/pois",
    response_model=DestinationPOIsResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="List stored points of interest for a destination",
)
def list_destination_pois(
    slug: str,
    repo: POIRepo,
    category: Annotated[
        list[str] | None,
        Query(
            description=(
                "Filter by one or more primary categories "
                "(repeatable or comma-separated)."
            ),
        ),
    ] = None,
    search: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=100,
            description="Case-insensitive substring filter applied to POI names.",
        ),
    ] = None,
    indoor_outdoor: Annotated[
        IndoorOutdoor | None,
        Query(description="Filter by indoor/outdoor classification."),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DestinationPOIsResponse:
    """Return stored POIs for a confirmed destination from the database."""
    normalized_slug = slug.strip().lower()
    categories = _parse_categories(category)

    try:
        result = repo.get_destination_pois(
            normalized_slug,
            categories=categories,
            search=search.strip() if search else None,
            indoor_outdoor=indoor_outdoor,
            limit=limit,
            offset=offset,
        )
    except POIRepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Destination '{normalized_slug}' was not found.",
        )

    return result
