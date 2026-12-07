"""Validation, constraint computation, and preference merging for trip drafts (VOY-58, VOY-59)."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.schemas.common import ErrorDetail
from app.schemas.destination import DestinationPrimaryCategory
from app.schemas.profile import InterestScores, UserProfileResponse
from app.schemas.trip import EffectiveTripPreferences, TravelGroup, TripPreferenceOverrides

_CATEGORICAL_PREFERENCE_KEYS: tuple[str, ...] = (
    "travel_pace",
    "climate_preference",
    "crowd_tolerance",
    "comfort_preference",
)

_INTEREST_KEYS: tuple[str, ...] = (
    "culture",
    "nature",
    "adventure",
    "relaxation",
    "gastronomy",
    "nightlife",
    "beach",
    "winter_sports",
)


class TripValidationError(ValueError):
    """Raised when trip draft inputs violate date, duration, budget, or destination rules."""

    def __init__(self, message: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class TripProfileIncompleteError(RuntimeError):
    """Raised when a user tries to create or update a trip before completing onboarding."""


@dataclass(frozen=True)
class DestinationCandidate:
    """Destination record and POI coverage eligibility used when associating a city."""

    id: UUID
    slug: str
    city: str
    country: str
    primary_category: DestinationPrimaryCategory
    latitude: float
    longitude: float
    timezone: str
    active: bool
    eligible_for_full_planning: bool
    usable_poi_count: int


def validate_destination_candidate(
    candidate: DestinationCandidate | None,
    *,
    field_name: str = "destination_id",
) -> DestinationCandidate:
    """Ensure the chosen destination exists, is active, and meets full-planning POI coverage."""
    if candidate is None or not candidate.active:
        raise TripValidationError(
            "Trip draft validation failed.",
            details=[
                ErrorDetail(
                    field=field_name,
                    message="Selected destination was not found or is inactive.",
                    type="invalid_destination",
                ),
            ],
        )

    if not candidate.eligible_for_full_planning:
        raise TripValidationError(
            "Trip draft validation failed.",
            details=[
                ErrorDetail(
                    field=field_name,
                    message=(
                        f"Destination '{candidate.city}' does not have sufficient POI coverage "
                        f"for full itinerary planning ({candidate.usable_poi_count} usable POIs)."
                    ),
                    type="destination_ineligible",
                ),
            ],
        )

    return candidate


@dataclass(frozen=True)
class ComputedTripDraft:
    """Validated and derived fields ready to persist as an owner-scoped trip draft."""

    start_date: date
    end_date: date
    trip_days: int
    total_budget_eur: Decimal
    traveler_count: int
    budget_per_person_eur: Decimal
    destination_id: UUID | None
    preference_overrides: dict[str, Any]
    effective_preferences: EffectiveTripPreferences
    profile_revision: int
    travel_group: TravelGroup | None = None
    children_count: int = 0


def validate_travel_party(
    *,
    traveler_count: int,
    travel_group: TravelGroup | None,
    children_count: int,
) -> None:
    """Check that the group type and the number of children agree with the traveler count."""
    details: list[ErrorDetail] = []

    if travel_group == "solo" and traveler_count != 1:
        details.append(
            ErrorDetail(
                field="travel_group",
                message="A solo trip has exactly one traveler.",
                type="travel_group_mismatch",
            ),
        )
    elif travel_group == "couple" and traveler_count != 2:
        details.append(
            ErrorDetail(
                field="travel_group",
                message="A couple trip has exactly two travelers.",
                type="travel_group_mismatch",
            ),
        )
    elif travel_group in ("family", "friends") and traveler_count < 2:
        details.append(
            ErrorDetail(
                field="travel_group",
                message=f"A {travel_group} trip needs at least two travelers.",
                type="travel_group_mismatch",
            ),
        )

    if children_count < 0:
        details.append(
            ErrorDetail(
                field="children_count",
                message="Children count cannot be negative.",
                type="invalid_children_count",
            ),
        )
    elif children_count > 0 and travel_group in ("solo", "couple"):
        details.append(
            ErrorDetail(
                field="children_count",
                message="Children travel with a family or friends group.",
                type="invalid_children_count",
            ),
        )
    elif children_count >= traveler_count:
        details.append(
            ErrorDetail(
                field="children_count",
                message="At least one traveler must be an adult.",
                type="invalid_children_count",
            ),
        )

    if details:
        raise TripValidationError("Trip draft validation failed.", details=details)


def validate_and_compute_constraints(
    *,
    start_date: date,
    end_date: date,
    total_budget_eur: Decimal,
    traveler_count: int,
    max_duration_days: int | None = None,
) -> tuple[int, Decimal, Decimal]:
    """Validate date window, duration limit, budget, and travelers, returning derived values."""
    effective_max = (
        settings.trip_max_duration_days if max_duration_days is None else max_duration_days
    )
    if effective_max < 1:
        raise ValueError("Configured trip_max_duration_days must be at least 1.")

    details: list[ErrorDetail] = []
    trip_days = 0

    if end_date < start_date:
        details.append(
            ErrorDetail(
                field="end_date",
                message="End date must be on or after start date.",
                type="invalid_date_range",
            ),
        )
    else:
        trip_days = (end_date - start_date).days + 1
        if trip_days > effective_max:
            details.append(
                ErrorDetail(
                    field="end_date",
                    message=(
                        f"Trip duration cannot exceed {effective_max} calendar days "
                        f"(received {trip_days} days)."
                    ),
                    type="duration_limit_exceeded",
                ),
            )

    normalized_budget = total_budget_eur.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if normalized_budget <= Decimal("0"):
        details.append(
            ErrorDetail(
                field="total_budget_eur",
                message="Total budget must be greater than 0 EUR.",
                type="invalid_budget",
            ),
        )

    if traveler_count < 1:
        details.append(
            ErrorDetail(
                field="traveler_count",
                message="Traveler count must be at least 1.",
                type="invalid_traveler_count",
            ),
        )

    budget_per_person_eur = Decimal("0.00")
    if normalized_budget > Decimal("0") and traveler_count >= 1:
        budget_per_person_eur = (normalized_budget / Decimal(traveler_count)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if budget_per_person_eur < Decimal("0.01"):
            details.append(
                ErrorDetail(
                    field="total_budget_eur",
                    message=(
                        "Total budget is too small to allocate at least 0.01 EUR per traveler."
                    ),
                    type="budget_too_low",
                ),
            )

    if details:
        raise TripValidationError("Trip draft validation failed.", details=details)

    return trip_days, normalized_budget, budget_per_person_eur


def resolve_effective_preferences(
    profile: UserProfileResponse,
    overrides: TripPreferenceOverrides | None,
) -> tuple[dict[str, Any], EffectiveTripPreferences]:
    """Merge trip-scoped overrides onto the user's completed profile without mutating it."""
    if (
        not profile.onboarding_completed
        or profile.interest_scores is None
        or profile.travel_preferences is None
    ):
        raise TripProfileIncompleteError(
            "Complete the onboarding questionnaire before creating a trip draft.",
        )

    clean_overrides = overrides.to_clean_dict() if overrides is not None else {}
    overridden_fields: list[str] = []

    merged_preferences: dict[str, Any] = {}
    for key in _CATEGORICAL_PREFERENCE_KEYS:
        if key in clean_overrides:
            merged_preferences[key] = clean_overrides[key]
            overridden_fields.append(key)
        else:
            merged_preferences[key] = getattr(profile.travel_preferences, key)

    override_scores = clean_overrides.get("interest_scores", {})
    merged_scores: dict[str, float] = {}
    for key in _INTEREST_KEYS:
        if key in override_scores:
            merged_scores[key] = float(override_scores[key])
            overridden_fields.append(f"interest_scores.{key}")
        else:
            merged_scores[key] = float(getattr(profile.interest_scores, key))

    effective = EffectiveTripPreferences(
        travel_pace=merged_preferences["travel_pace"],
        climate_preference=merged_preferences["climate_preference"],
        crowd_tolerance=merged_preferences["crowd_tolerance"],
        comfort_preference=merged_preferences["comfort_preference"],
        interest_scores=InterestScores(**merged_scores),
        overridden_fields=sorted(overridden_fields),
    )
    return clean_overrides, effective


def build_trip_draft(
    *,
    profile: UserProfileResponse,
    start_date: date,
    end_date: date,
    total_budget_eur: Decimal,
    traveler_count: int,
    travel_group: TravelGroup | None = None,
    children_count: int = 0,
    destination_id: UUID | None = None,
    preference_overrides: TripPreferenceOverrides | None = None,
    max_duration_days: int | None = None,
) -> ComputedTripDraft:
    """Validate trip constraints and resolve effective trip preferences."""
    trip_days, normalized_budget, budget_per_person_eur = validate_and_compute_constraints(
        start_date=start_date,
        end_date=end_date,
        total_budget_eur=total_budget_eur,
        traveler_count=traveler_count,
        max_duration_days=max_duration_days,
    )
    validate_travel_party(
        traveler_count=traveler_count,
        travel_group=travel_group,
        children_count=children_count,
    )
    clean_overrides, effective_preferences = resolve_effective_preferences(
        profile,
        preference_overrides,
    )
    return ComputedTripDraft(
        start_date=start_date,
        end_date=end_date,
        trip_days=trip_days,
        total_budget_eur=normalized_budget,
        traveler_count=traveler_count,
        budget_per_person_eur=budget_per_person_eur,
        destination_id=destination_id,
        preference_overrides=clean_overrides,
        effective_preferences=effective_preferences,
        profile_revision=profile.profile_revision,
        travel_group=travel_group,
        children_count=children_count,
    )
