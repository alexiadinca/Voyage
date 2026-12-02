"""Shared itinerary item editing service with validation and cost recalculation (VOY-116)."""

from datetime import date, time
from uuid import UUID

from app.repositories.trip_repository import TripRepository
from app.repositories.trip_save_repository import TripSaveRepository
from app.schemas.common import ErrorDetail
from app.schemas.trip_save import (
    ItineraryItemInput,
    ItineraryItemPatchRequest,
    OpeningHoursStatus,
    SavedTripDetailResponse,
)
from app.services.itinerary_scheduler import evaluate_opening_hours_for_date
from app.services.trip_draft import TripValidationError
from app.services.trip_schedule import (
    PersistedItineraryItemRecord,
    PoiScheduleRecord,
    compute_default_cost_estimate,
    validate_and_normalize_schedule,
)

_NON_NULLABLE_PATCH_FIELDS: tuple[str, ...] = (
    "poi_id",
    "scheduled_date",
    "start_time",
    "end_time",
    "opening_hours_status",
)
_UNCONFIRMED_HOURS_WARNING = "Opening hours are not confirmed; verify locally before visiting."


class TripNotFoundError(Exception):
    """Raised when the requested trip does not exist or is not owned by the user."""


class ItineraryItemNotFoundError(Exception):
    """Raised when the target itinerary item does not belong to the trip."""


class TripEditConflictError(Exception):
    """Raised when trip state prevents editing an itinerary item."""


def _to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _fits_any_interval(
    start_time: time,
    end_time: time,
    intervals: list[tuple[int, int]],
) -> bool:
    start_mins = _to_minutes(start_time)
    end_mins = _to_minutes(end_time)
    return any(iv_start <= start_mins and end_mins <= iv_end for iv_start, iv_end in intervals)


def _resolve_opening_hours(
    *,
    target: PersistedItineraryItemRecord,
    new_poi_id: UUID,
    new_date: date,
    new_start: time,
    new_end: time,
    fields_set: set[str],
    payload: ItineraryItemPatchRequest,
    pois_by_id: dict[UUID, PoiScheduleRecord],
) -> tuple[OpeningHoursStatus, str | None]:
    oh_status: OpeningHoursStatus = target.opening_hours_status
    oh_warning: str | None = target.opening_hours_warning

    poi_or_date_changed = new_poi_id != target.poi_id or new_date != target.scheduled_date
    if poi_or_date_changed and new_poi_id in pois_by_id:
        poi_record = pois_by_id[new_poi_id]
        evaluated_status, intervals = evaluate_opening_hours_for_date(
            poi_record.opening_hours,
            new_date,
        )
        if "opening_hours_status" not in fields_set:
            oh_status = evaluated_status
        if "opening_hours_warning" not in fields_set:
            if evaluated_status != "known":
                oh_warning = _UNCONFIRMED_HOURS_WARNING
            elif not _fits_any_interval(new_start, new_end, intervals):
                oh_warning = (
                    "Scheduled visit may fall outside known opening hours "
                    f"({poi_record.opening_hours}); verify locally."
                )
            else:
                oh_warning = None

    if "opening_hours_status" in fields_set and payload.opening_hours_status is not None:
        oh_status = payload.opening_hours_status
    if "opening_hours_warning" in fields_set:
        oh_warning = payload.opening_hours_warning

    return oh_status, oh_warning


def edit_itinerary_item(
    *,
    trip_id: UUID,
    item_id: UUID,
    user_id: UUID,
    payload: ItineraryItemPatchRequest,
    trip_repo: TripRepository,
    trip_save_repo: TripSaveRepository,
) -> SavedTripDetailResponse:
    """Validate a single itinerary item edit, recompute schedule/costs, and save atomically."""
    trip = trip_repo.get_trip(trip_id, user_id)
    if trip is None:
        raise TripNotFoundError("Trip not found.")
    if trip.status == "archived":
        raise TripEditConflictError("Archived trips cannot be edited.")
    if trip.destination_id is None or trip.destination is None:
        raise TripEditConflictError("Trip has no associated destination.")

    fields_set = set(payload.model_fields_set)
    if not fields_set:
        raise TripValidationError(
            "Itinerary item update validation failed.",
            details=[
                ErrorDetail(
                    field="body",
                    message="At least one editable field must be provided.",
                    type="empty_patch",
                ),
            ],
        )

    null_errors = [
        ErrorDetail(
            field=field_name,
            message=f"{field_name} cannot be null.",
            type="null_not_allowed",
        )
        for field_name in _NON_NULLABLE_PATCH_FIELDS
        if field_name in fields_set and getattr(payload, field_name) is None
    ]
    if null_errors:
        raise TripValidationError("Itinerary item update validation failed.", details=null_errors)

    existing_items = trip_save_repo.list_itinerary_items_for_edit(trip_id)
    target = next((item for item in existing_items if item.id == item_id), None)
    if target is None:
        raise ItineraryItemNotFoundError("Itinerary item not found.")

    new_poi_id = (
        payload.poi_id if "poi_id" in fields_set and payload.poi_id is not None else target.poi_id
    )
    new_date = (
        payload.scheduled_date
        if "scheduled_date" in fields_set and payload.scheduled_date is not None
        else target.scheduled_date
    )
    new_start = (
        payload.start_time
        if "start_time" in fields_set and payload.start_time is not None
        else target.start_time
    )
    new_end = (
        payload.end_time
        if "end_time" in fields_set and payload.end_time is not None
        else target.end_time
    )
    if new_end <= new_start:
        raise TripValidationError(
            "Trip itinerary validation failed.",
            details=[
                ErrorDetail(
                    field="end_time",
                    message="end_time must be strictly after start_time.",
                    type="invalid_time_range",
                ),
            ],
        )

    if "time_slot" in fields_set:
        new_slot = payload.time_slot
    elif "start_time" in fields_set and new_start != target.start_time:
        new_slot = None
    else:
        new_slot = target.time_slot

    new_notes = payload.notes if "notes" in fields_set else target.notes

    pois_by_id = trip_save_repo.get_pois_for_schedule(
        [new_poi_id if row.id == item_id else row.poi_id for row in existing_items],
    )
    new_oh_status, new_oh_warning = _resolve_opening_hours(
        target=target,
        new_poi_id=new_poi_id,
        new_date=new_date,
        new_start=new_start,
        new_end=new_end,
        fields_set=fields_set,
        payload=payload,
        pois_by_id=pois_by_id,
    )

    merged_inputs: list[ItineraryItemInput] = []
    item_ids: list[UUID] = []
    created_at_by_item_id = {row.id: row.created_at for row in existing_items}

    for row in existing_items:
        item_ids.append(row.id)
        if row.id == item_id:
            merged_inputs.append(
                ItineraryItemInput(
                    poi_id=new_poi_id,
                    scheduled_date=new_date,
                    start_time=new_start,
                    end_time=new_end,
                    time_slot=new_slot,
                    opening_hours_status=new_oh_status,
                    opening_hours_warning=new_oh_warning,
                    notes=new_notes,
                ),
            )
        else:
            merged_inputs.append(
                ItineraryItemInput(
                    poi_id=row.poi_id,
                    scheduled_date=row.scheduled_date,
                    start_time=row.start_time,
                    end_time=row.end_time,
                    time_slot=row.time_slot,
                    opening_hours_status=row.opening_hours_status,
                    opening_hours_warning=row.opening_hours_warning,
                    notes=row.notes,
                ),
            )

    normalized_items = validate_and_normalize_schedule(
        items=merged_inputs,
        item_ids=item_ids,
        start_date=trip.start_date,
        end_date=trip.end_date,
        destination_id=trip.destination_id,
        destination_slug=trip.destination.slug,
        pois_by_id=pois_by_id,
    )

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

    updated = trip_save_repo.update_itinerary_items_transactionally(
        trip_id=trip_id,
        user_id=user_id,
        items=normalized_items,
        created_at_by_item_id=created_at_by_item_id,
        cost_estimate=cost_estimate,
    )
    if updated is None:
        raise TripEditConflictError("Trip cannot be edited in its current state.")
    return updated
