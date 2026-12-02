from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.v1.destinations import DestinationRepo, POIRepo
from app.api.v1.profile import ProfileRepo
from app.core.database import get_db
from app.repositories.poi_repository import POIRepositoryError
from app.repositories.shortlist_repository import ShortlistRepository, SQLAlchemyShortlistRepository
from app.repositories.trip_repository import SQLAlchemyTripRepository, TripRepository
from app.repositories.trip_save_repository import SQLAlchemyTripSaveRepository, TripSaveRepository
from app.schemas.common import ErrorDetail, ErrorResponse
from app.schemas.itinerary import (
    GeneratedItinerary,
    GenerateItineraryRequest,
    ItineraryCandidate,
)
from app.schemas.shortlist import (
    TripShortlistItem,
    TripShortlistItemInput,
    TripShortlistResponse,
    TripShortlistUpdateRequest,
)
from app.schemas.trip import (
    TripDestinationAssignRequest,
    TripDraftCreateRequest,
    TripDraftResponse,
    TripDraftUpdateRequest,
    TripListFilter,
    TripListResponse,
)
from app.schemas.trip_save import (
    ItineraryItemPatchRequest,
    SavedTripDetailResponse,
    TripSaveRequest,
)
from app.services.itinerary_scheduler import allocate_itinerary
from app.services.poi_recommender import rank_destination_pois
from app.services.trip_draft import (
    TripProfileIncompleteError,
    TripValidationError,
    build_trip_draft,
    validate_destination_candidate,
)
from app.services.trip_edit import (
    ItineraryItemNotFoundError,
    TripEditConflictError,
    TripNotFoundError,
    edit_itinerary_item,
)
from app.services.trip_schedule import (
    compute_default_cost_estimate,
    normalize_cost_estimate_input,
    validate_and_normalize_schedule,
)

router = APIRouter(prefix="/trips", tags=["trips"])


def get_trip_repository(
    db: Annotated[Session, Depends(get_db)],
) -> TripRepository:
    """Provide the trip persistence implementation for request handlers."""
    return SQLAlchemyTripRepository(db)


TripRepo = Annotated[TripRepository, Depends(get_trip_repository)]


def get_shortlist_repository(
    db: Annotated[Session, Depends(get_db)],
) -> ShortlistRepository:
    """Provide the trip POI shortlist persistence implementation for request handlers."""
    return SQLAlchemyShortlistRepository(db)


ShortlistRepo = Annotated[ShortlistRepository, Depends(get_shortlist_repository)]


def get_trip_save_repository(
    db: Annotated[Session, Depends(get_db)],
) -> TripSaveRepository:
    """Provide transactional trip save and itinerary persistence for request handlers."""
    return SQLAlchemyTripSaveRepository(db)


TripSaveRepo = Annotated[TripSaveRepository, Depends(get_trip_save_repository)]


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


@router.get(
    "",
    response_model=TripListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="List the authenticated traveler's trips",
)
def list_trips(
    user: CurrentUser,
    trip_repo: TripRepo,
    status_filter: Annotated[
        TripListFilter,
        Query(alias="status", description="Trip lifecycle filter; defaults to 'saved'."),
    ] = "saved",
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Maximum number of trips to return."),
    ] = 20,
    offset: Annotated[
        int,
        Query(ge=0, description="Zero-based pagination offset."),
    ] = 0,
) -> TripListResponse:
    """Return owner-scoped trips ordered most recently saved or updated first."""
    items, total = trip_repo.list_trips(
        user.id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return TripListResponse(items=items, total=total, limit=limit, offset=offset)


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


def _validate_shortlist_items(
    *,
    items: list[TripShortlistItemInput],
    destination_id: UUID,
    destination_slug: str,
    shortlist_repo: ShortlistRepository,
) -> None:
    if not items:
        return

    details: list[ErrorDetail] = []
    seen_ids: set[UUID] = set()
    for idx, item in enumerate(items):
        if item.poi_id in seen_ids:
            details.append(
                ErrorDetail(
                    field=f"items.{idx}.poi_id",
                    message=f"Duplicate POI '{item.poi_id}' in shortlist.",
                    type="duplicate_poi",
                ),
            )
        seen_ids.add(item.poi_id)

    pois_by_id = shortlist_repo.get_pois_by_ids([item.poi_id for item in items])
    normalized_dest_slug = destination_slug.strip().lower()

    for idx, item in enumerate(items):
        poi = pois_by_id.get(item.poi_id)
        if poi is None:
            details.append(
                ErrorDetail(
                    field=f"items.{idx}.poi_id",
                    message=f"POI '{item.poi_id}' was not found.",
                    type="poi_not_found",
                ),
            )
            continue

        belongs = (
            poi.destination_id == destination_id
            if poi.destination_id is not None
            else poi.destination_slug == normalized_dest_slug
        )
        if not belongs:
            details.append(
                ErrorDetail(
                    field=f"items.{idx}.poi_id",
                    message=(
                        f"POI '{item.poi_id}' does not belong to the trip's selected destination."
                    ),
                    type="poi_destination_mismatch",
                ),
            )

    if details:
        raise TripValidationError("Trip shortlist validation failed.", details=details)


def _build_shortlist_response(
    trip_id: UUID,
    destination_id: UUID | None,
    items: list[TripShortlistItem],
) -> TripShortlistResponse:
    return TripShortlistResponse(
        trip_id=trip_id,
        destination_id=destination_id,
        items=items,
        total=len(items),
        pinned_count=sum(1 for item in items if item.pinned),
        selected_count=sum(1 for item in items if item.selected_by_user),
    )


@router.get(
    "/{trip_id}/shortlist",
    response_model=TripShortlistResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get the owner-scoped POI shortlist for a trip",
)
def read_trip_shortlist(
    trip_id: UUID,
    user: CurrentUser,
    trip_repo: TripRepo,
    shortlist_repo: ShortlistRepo,
) -> TripShortlistResponse:
    """Return saved POI selections and pins for a trip owned by the authenticated user."""
    trip = trip_repo.get_trip(trip_id, user.id)
    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    items = shortlist_repo.list_shortlist(trip_id)
    return _build_shortlist_response(trip_id, trip.destination_id, items)


@router.put(
    "/{trip_id}/shortlist",
    response_model=TripShortlistResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Replace the POI shortlist for a trip draft",
)
def replace_trip_shortlist(
    trip_id: UUID,
    payload: TripShortlistUpdateRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
    shortlist_repo: ShortlistRepo,
) -> TripShortlistResponse:
    """Validate destination ownership for every POI and replace the shortlist transactionally."""
    trip = trip_repo.get_trip(trip_id, user.id)
    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    if trip.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft trips can modify their POI shortlist.",
        )
    if trip.destination_id is None or trip.destination is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Associate an eligible destination with this trip draft "
                "before saving a POI shortlist."
            ),
        )

    _validate_shortlist_items(
        items=payload.items,
        destination_id=trip.destination_id,
        destination_slug=trip.destination.slug,
        shortlist_repo=shortlist_repo,
    )
    saved_items = shortlist_repo.replace_shortlist(trip_id, payload.items)
    return _build_shortlist_response(trip_id, trip.destination_id, saved_items)


@router.post(
    "/{trip_id}/save",
    response_model=SavedTripDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Save a trip itinerary and cost breakdown transactionally",
)
def save_trip_itinerary(
    trip_id: UUID,
    payload: TripSaveRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
    shortlist_repo: ShortlistRepo,
    trip_save_repo: TripSaveRepo,
) -> SavedTripDetailResponse:
    """Validate schedule and destination ownership, then persist the full trip atomically."""
    trip = trip_repo.get_trip(trip_id, user.id)
    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    if trip.status == "archived":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived trips cannot be saved.",
        )
    if trip.destination_id is None or trip.destination is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Associate an eligible destination with this trip before saving an itinerary.",
        )

    if payload.shortlist is not None:
        _validate_shortlist_items(
            items=payload.shortlist,
            destination_id=trip.destination_id,
            destination_slug=trip.destination.slug,
            shortlist_repo=shortlist_repo,
        )

    pois_by_id = trip_save_repo.get_pois_for_schedule([item.poi_id for item in payload.items])
    normalized_items = validate_and_normalize_schedule(
        items=payload.items,
        start_date=trip.start_date,
        end_date=trip.end_date,
        destination_id=trip.destination_id,
        destination_slug=trip.destination.slug,
        pois_by_id=pois_by_id,
    )

    if payload.cost_estimate is not None:
        cost_estimate = normalize_cost_estimate_input(payload.cost_estimate)
    else:
        affordability = trip_save_repo.get_destination_cost_reference(trip.destination_id)
        scheduled_pois = [pois_by_id[item.poi_id] for item in normalized_items]
        cost_estimate = compute_default_cost_estimate(
            trip_days=trip.trip_days,
            traveler_count=trip.traveler_count,
            total_budget_eur=trip.total_budget_eur,
            comfort_preference=trip.effective_preferences.comfort_preference,
            affordability=affordability,
            scheduled_pois=scheduled_pois,
        )

    saved = trip_save_repo.save_trip_transactionally(
        trip_id=trip_id,
        user_id=user.id,
        items=normalized_items,
        shortlist=payload.shortlist,
        cost_estimate=cost_estimate,
    )
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Trip cannot be saved in its current state.",
        )
    return saved


@router.get(
    "/{trip_id}/itinerary",
    response_model=SavedTripDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Reopen an owner-scoped trip with shortlist, ordered visits, and cost breakdown",
)
def read_saved_trip_itinerary(
    trip_id: UUID,
    user: CurrentUser,
    trip_save_repo: TripSaveRepo,
) -> SavedTripDetailResponse:
    """Restore trip dates, shortlist, ordered itinerary items, and cost breakdown."""
    detail = trip_save_repo.get_saved_trip_detail(trip_id, user.id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    return detail


@router.patch(
    "/{trip_id}/items/{item_id}",
    response_model=SavedTripDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Edit a saved itinerary activity with shared validation and cost recalculation",
)
def patch_saved_itinerary_item(
    trip_id: UUID,
    item_id: UUID,
    payload: ItineraryItemPatchRequest,
    user: CurrentUser,
    trip_repo: TripRepo,
    trip_save_repo: TripSaveRepo,
) -> SavedTripDetailResponse:
    """Validate and atomically update a scheduled item, re-indexing days and cost breakdown."""
    try:
        return edit_itinerary_item(
            trip_id=trip_id,
            item_id=item_id,
            user_id=user.id,
            payload=payload,
            trip_repo=trip_repo,
            trip_save_repo=trip_save_repo,
        )
    except (TripNotFoundError, ItineraryItemNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except TripEditConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/{trip_id}/generate",
    response_model=GeneratedItinerary,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Generate a deterministic day-by-day itinerary for a trip",
)
def generate_trip_itinerary(
    trip_id: UUID,
    user: CurrentUser,
    trip_repo: TripRepo,
    shortlist_repo: ShortlistRepo,
    dest_repo: DestinationRepo,
    poi_repo: POIRepo,
    payload: Annotated[GenerateItineraryRequest | None, Body()] = None,
) -> GeneratedItinerary:
    """Group shortlisted and ranked destination POIs into feasible local daily time slots."""
    opts = payload or GenerateItineraryRequest()
    trip = trip_repo.get_trip(trip_id, user.id)
    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found.",
        )
    if trip.destination_id is None or trip.destination is None:
        msg = "Associate an eligible destination with this trip before generating an itinerary."
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg,
        )

    shortlist = shortlist_repo.list_shortlist(trip_id)
    destination_detail = dest_repo.get_destination_by_slug(trip.destination.slug)
    timezone = (
        destination_detail.timezone if destination_detail is not None else trip.destination.timezone
    )
    monthly_climate = destination_detail.monthly_climate if destination_detail is not None else None

    try:
        poi_page = poi_repo.get_destination_pois(
            trip.destination.slug,
            limit=500,
            offset=0,
        )
    except POIRepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    poi_items = poi_page.items if poi_page is not None else []
    poi_by_id = {poi.id: poi for poi in poi_items}

    ranked = rank_destination_pois(
        poi_items,
        destination_slug=trip.destination.slug,
        interests=trip.effective_preferences.interest_scores,
        comfort_preference=trip.effective_preferences.comfort_preference,
        budget_per_person_eur=float(trip.budget_per_person_eur),
        trip_days=trip.trip_days,
        start_date=trip.start_date,
        end_date=trip.end_date,
        monthly_climate=monthly_climate,
        top_n=15,
        limit=max(1, len(poi_items)),
        trip_id=trip.id,
    )
    score_by_poi_id = {item.poi_id: item.recommendation_score for item in ranked.items}

    candidates: list[ItineraryCandidate] = []
    seen_ids: set[str] = set()
    for item in shortlist:
        poi_id_str = str(item.poi_id)
        if poi_id_str in seen_ids:
            continue
        seen_ids.add(poi_id_str)
        poi_meta = poi_by_id.get(poi_id_str)
        candidates.append(
            ItineraryCandidate(
                poi_id=poi_id_str,
                name=item.name,
                category=item.category,
                latitude=item.latitude,
                longitude=item.longitude,
                visit_duration_minutes=item.visit_duration_minutes,
                recommendation_score=score_by_poi_id.get(poi_id_str, 50.0),
                pinned=item.pinned,
                selected_by_user=item.selected_by_user,
                opening_hours=item.opening_hours,
                admission_cost_eur=item.admission_cost_eur,
                admission_fee_status=item.admission_fee_status,
                indoor_outdoor=item.indoor_outdoor,
                interest_tags=poi_meta.interest_tags if poi_meta is not None else [],
                website=item.website,
            )
        )

    if opts.include_ranked_alternatives:
        ordered_ranked = [*ranked.top_recommendations, *ranked.items]
        for rec in ordered_ranked:
            if len(candidates) >= opts.max_candidates:
                break
            if rec.poi_id in seen_ids:
                continue
            poi_meta = poi_by_id.get(rec.poi_id)
            if poi_meta is None:
                continue
            seen_ids.add(rec.poi_id)
            candidates.append(
                ItineraryCandidate(
                    poi_id=rec.poi_id,
                    name=poi_meta.name,
                    category=poi_meta.category,
                    latitude=poi_meta.latitude,
                    longitude=poi_meta.longitude,
                    visit_duration_minutes=poi_meta.visit_duration_minutes,
                    recommendation_score=rec.recommendation_score,
                    pinned=False,
                    selected_by_user=False,
                    opening_hours=poi_meta.opening_hours,
                    admission_cost_eur=poi_meta.admission_cost_eur,
                    admission_fee_status=poi_meta.admission_fee_status,
                    indoor_outdoor=poi_meta.indoor_outdoor,
                    interest_tags=poi_meta.interest_tags,
                    website=poi_meta.website,
                )
            )

    return allocate_itinerary(
        candidates,
        start_date=trip.start_date,
        end_date=trip.end_date,
        timezone=timezone,
        destination_slug=trip.destination.slug,
        transition_minutes=opts.transition_minutes,
    )
