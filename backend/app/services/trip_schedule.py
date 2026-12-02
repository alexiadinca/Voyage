"""Shared itinerary schedule validation and indicative cost calculation (VOY-89, VOY-116)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from app.schemas.common import ErrorDetail
from app.schemas.profile import ComfortPreference
from app.schemas.trip_save import (
    ItineraryItemInput,
    OpeningHoursStatus,
    TimeSlotName,
    TripCostBreakdown,
    TripCostEstimateInput,
)
from app.services.trip_draft import TripValidationError

DEFAULT_COST_EXCLUSIONS: tuple[str, ...] = (
    "Flights and intercity transportation",
    "Travel insurance",
    "Visas and administrative fees",
    "Shopping and discretionary spending",
)

_FOOD_VENUE_CATEGORIES: frozenset[str] = frozenset({"restaurant", "cafe"})


@dataclass(frozen=True)
class PoiScheduleRecord:
    """POI ownership and fee metadata needed for schedule validation and cost estimation."""

    id: UUID
    destination_id: UUID | None
    destination_slug: str
    category: str
    admission_cost_eur: Decimal | None
    admission_fee_status: str
    opening_hours: str | None = None


@dataclass(frozen=True)
class DestinationCostReference:
    """Destination daily cost allowances from public.destination_features."""

    accommodation_economy_eur: Decimal
    accommodation_standard_eur: Decimal
    accommodation_premium_eur: Decimal
    daily_food_eur: Decimal
    daily_local_transport_eur: Decimal


@dataclass(frozen=True)
class NormalizedItineraryItem:
    """Validated itinerary item ready for transactional persistence."""

    poi_id: UUID
    scheduled_date: date
    time_slot: TimeSlotName
    start_time: time
    end_time: time
    position: int
    opening_hours_status: OpeningHoursStatus
    opening_hours_warning: str | None
    notes: str | None
    item_id: UUID | None = None


@dataclass(frozen=True)
class PersistedItineraryItemRecord:
    """Persisted itinerary row loaded before applying a partial edit."""

    id: UUID
    poi_id: UUID
    scheduled_date: date
    time_slot: TimeSlotName
    start_time: time
    end_time: time
    position: int
    opening_hours_status: OpeningHoursStatus
    opening_hours_warning: str | None
    notes: str | None
    created_at: datetime


@dataclass(frozen=True)
class NormalizedCostEstimate:
    """Validated cost estimate ready for transactional persistence."""

    estimated_total_eur: Decimal
    cost_breakdown: dict[str, Any]
    warnings: list[str]
    exclusions: list[str]
    is_indicative: bool


def _round_eur(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _derive_time_slot(start_time: time) -> TimeSlotName:
    if start_time < time(12, 0):
        return "morning"
    if start_time < time(18, 0):
        return "afternoon"
    return "evening"


def validate_and_normalize_schedule(
    *,
    items: list[ItineraryItemInput],
    start_date: date,
    end_date: date,
    destination_id: UUID,
    destination_slug: str,
    pois_by_id: dict[UUID, PoiScheduleRecord],
    item_ids: list[UUID] | None = None,
) -> list[NormalizedItineraryItem]:
    """Validate POI membership, trip date bounds, time order, and non-overlapping slots."""
    if item_ids is not None and len(item_ids) != len(items):
        raise ValueError("item_ids must match items length.")

    details: list[ErrorDetail] = []
    normalized_slug = destination_slug.strip().lower()
    items_by_day: dict[date, list[tuple[int, ItineraryItemInput]]] = defaultdict(list)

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
        else:
            belongs = (
                poi.destination_id == destination_id
                if poi.destination_id is not None
                else poi.destination_slug == normalized_slug
            )
            if not belongs:
                details.append(
                    ErrorDetail(
                        field=f"items.{idx}.poi_id",
                        message=(
                            f"POI '{item.poi_id}' does not belong to the trip's "
                            "selected destination."
                        ),
                        type="poi_destination_mismatch",
                    ),
                )

        if item.scheduled_date < start_date or item.scheduled_date > end_date:
            details.append(
                ErrorDetail(
                    field=f"items.{idx}.scheduled_date",
                    message=(
                        f"Scheduled date {item.scheduled_date.isoformat()} must be within "
                        f"{start_date.isoformat()} and {end_date.isoformat()}."
                    ),
                    type="date_out_of_range",
                ),
            )
        elif item.end_time <= item.start_time:
            details.append(
                ErrorDetail(
                    field=f"items.{idx}.end_time",
                    message="end_time must be strictly after start_time.",
                    type="invalid_time_range",
                ),
            )
        else:
            items_by_day[item.scheduled_date].append((idx, item))

    normalized: list[NormalizedItineraryItem] = []
    for day in sorted(items_by_day):
        day_entries = sorted(
            items_by_day[day],
            key=lambda pair: (pair[1].start_time, pair[1].end_time, pair[0]),
        )
        prev_end: time | None = None
        for pos, (orig_idx, item) in enumerate(day_entries, start=1):
            if prev_end is not None and item.start_time < prev_end:
                details.append(
                    ErrorDetail(
                        field=f"items.{orig_idx}.start_time",
                        message=(
                            f"Activity on {day.isoformat()} starting at "
                            f"{item.start_time.strftime('%H:%M')} overlaps an earlier visit "
                            f"ending at {prev_end.strftime('%H:%M')}."
                        ),
                        type="overlapping_activity",
                    ),
                )
            else:
                prev_end = item.end_time

            slot = item.time_slot or _derive_time_slot(item.start_time)
            normalized.append(
                NormalizedItineraryItem(
                    poi_id=item.poi_id,
                    scheduled_date=item.scheduled_date,
                    time_slot=slot,
                    start_time=item.start_time,
                    end_time=item.end_time,
                    position=pos,
                    opening_hours_status=item.opening_hours_status,
                    opening_hours_warning=item.opening_hours_warning,
                    notes=item.notes,
                    item_id=item_ids[orig_idx] if item_ids is not None else None,
                ),
            )

    if details:
        raise TripValidationError("Trip itinerary validation failed.", details=details)

    return normalized


def normalize_cost_estimate_input(payload: TripCostEstimateInput) -> NormalizedCostEstimate:
    """Normalize an explicit client/generator cost estimate payload for persistence."""
    breakdown = TripCostBreakdown(
        accommodation_eur=_round_eur(payload.cost_breakdown.accommodation_eur),
        food_eur=_round_eur(payload.cost_breakdown.food_eur),
        local_transport_eur=_round_eur(payload.cost_breakdown.local_transport_eur),
        attractions_eur=_round_eur(payload.cost_breakdown.attractions_eur),
        unknown_admission_count=payload.cost_breakdown.unknown_admission_count,
    )
    exclusions = payload.exclusions or list(DEFAULT_COST_EXCLUSIONS)
    return NormalizedCostEstimate(
        estimated_total_eur=_round_eur(payload.estimated_total_eur),
        cost_breakdown=breakdown.model_dump(mode="json"),
        warnings=list(payload.warnings),
        exclusions=exclusions,
        is_indicative=payload.is_indicative,
    )


def compute_default_cost_estimate(
    *,
    trip_days: int,
    traveler_count: int,
    total_budget_eur: Decimal,
    comfort_preference: ComfortPreference,
    affordability: DestinationCostReference | None,
    scheduled_pois: list[PoiScheduleRecord],
) -> NormalizedCostEstimate:
    """Compute an indicative EUR breakdown using destination allowances and known POI fees."""
    nights = max(trip_days - 1, 0)
    travelers = Decimal(traveler_count)
    days = Decimal(trip_days)

    if affordability is not None:
        if comfort_preference == "economy":
            nightly_rate = affordability.accommodation_economy_eur
        elif comfort_preference == "premium":
            nightly_rate = affordability.accommodation_premium_eur
        else:
            nightly_rate = affordability.accommodation_standard_eur
        daily_food = affordability.daily_food_eur
        daily_transport = affordability.daily_local_transport_eur
    else:
        nightly_rate = Decimal("0.00")
        daily_food = Decimal("0.00")
        daily_transport = Decimal("0.00")

    accommodation_eur = _round_eur(nightly_rate * Decimal(nights) * travelers)
    food_eur = _round_eur(daily_food * days * travelers)
    local_transport_eur = _round_eur(daily_transport * days * travelers)

    attractions_total = Decimal("0.00")
    unknown_admission_count = 0
    for poi in scheduled_pois:
        if poi.category in _FOOD_VENUE_CATEGORIES:
            continue
        if poi.admission_cost_eur is not None:
            attractions_total += poi.admission_cost_eur * travelers
        elif poi.admission_fee_status != "free":
            unknown_admission_count += 1

    attractions_eur = _round_eur(attractions_total)
    estimated_total = _round_eur(
        accommodation_eur + food_eur + local_transport_eur + attractions_eur,
    )

    warnings: list[str] = []
    if affordability is None:
        warnings.append(
            "Destination reference allowances were unavailable; "
            "accommodation, food, and transport show 0.00 EUR.",
        )
    if unknown_admission_count > 0:
        warnings.append(
            f"{unknown_admission_count} scheduled attraction(s) have unavailable admission prices "
            "and are excluded rather than treated as free.",
        )
    if estimated_total > total_budget_eur:
        warnings.append(
            f"Indicative estimated total ({estimated_total:.2f} EUR) exceeds the group budget "
            f"({total_budget_eur:.2f} EUR).",
        )

    breakdown = TripCostBreakdown(
        accommodation_eur=accommodation_eur,
        food_eur=food_eur,
        local_transport_eur=local_transport_eur,
        attractions_eur=attractions_eur,
        unknown_admission_count=unknown_admission_count,
    )
    return NormalizedCostEstimate(
        estimated_total_eur=estimated_total,
        cost_breakdown=breakdown.model_dump(mode="json"),
        warnings=warnings,
        exclusions=list(DEFAULT_COST_EXCLUSIONS),
        is_indicative=True,
    )
