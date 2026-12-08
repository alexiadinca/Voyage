"""Deterministic daily window and variable-duration itinerary scheduler (VOY-80)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.schemas.itinerary import (
    GeneratedItinerary,
    InfeasibilityReasonCode,
    InfeasibleSelection,
    ItineraryCandidate,
    ItineraryDay,
    OpeningHoursStatus,
    ScheduledItineraryItem,
    TimeSlotName,
    TimeWindowSpec,
)
from app.services.itinerary_candidates import (
    DEFAULT_CLUSTER_RADIUS_KM,
    MAX_TRIP_DAYS,
    MIN_TRIP_DAYS,
    group_candidates_for_trip,
    priority_rank,
)

DEFAULT_TIME_WINDOWS: tuple[TimeWindowSpec, ...] = (
    TimeWindowSpec(slot="morning", start_time=time(9, 0), end_time=time(12, 0)),
    TimeWindowSpec(slot="afternoon", start_time=time(13, 0), end_time=time(17, 0)),
    TimeWindowSpec(slot="evening", start_time=time(18, 0), end_time=time(21, 0)),
)
DEFAULT_TRANSITION_MINUTES = 15

_WEEKDAY_MAP: dict[str, int] = {
    "mo": 0,
    "tu": 1,
    "we": 2,
    "th": 3,
    "fr": 4,
    "sa": 5,
    "su": 6,
}

_DAY_SELECTOR_RE = re.compile(
    r"^(?:(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?)"
    r"(?:\s*,\s*(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?)*$",
    re.I,
)
_TIME_SPAN_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$")

_CATEGORY_WINDOW_ORDER: dict[str, tuple[TimeSlotName, ...]] = {
    "nightlife": ("evening", "afternoon", "morning"),
    "entertainment": ("evening", "afternoon", "morning"),
}

# Meals: a restaurant is either lunch/brunch from 12:00 or dinner when the evening starts, at
# most one of each per day, and two restaurants never follow each other in a day: something
# to visit (museum, landmark, park...) always sits between lunch and dinner.
RESTAURANT_CATEGORY = "restaurant"
CAFE_CATEGORY = "cafe"
LUNCH_START = time(12, 0)
LUNCH_LATEST_END = time(14, 30)
# Coffee stops belong to the morning, start before 13:00, and there is one per day at most.
CAFE_LATEST_START = time(13, 0)
# Places that make a sensible visit between two meals (not food, coffee or nightlife).
SIGHTSEEING_CATEGORIES = frozenset(
    {"museum", "landmark", "park", "nature", "adventure", "entertainment", "other"}
)

_DEFAULT_WINDOW_ORDER: tuple[TimeSlotName, ...] = ("morning", "afternoon", "evening")

_UNCONFIRMED_HOURS_WARNING = (
    "Opening hours are not confirmed; verify locally before visiting."
)


def _to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _from_minutes(total_minutes: int) -> time:
    return time(total_minutes // 60, total_minutes % 60)


def _expand_weekday_selector(selector: str) -> set[int]:
    days: set[int] = set()
    for part in selector.split(","):
        token = part.strip().lower()
        if "-" in token:
            start_tok, end_tok = [side.strip() for side in token.split("-", 1)]
            start_idx = _WEEKDAY_MAP[start_tok]
            end_idx = _WEEKDAY_MAP[end_tok]
            if start_idx <= end_idx:
                days.update(range(start_idx, end_idx + 1))
            else:
                days.update(range(start_idx, 7))
                days.update(range(0, end_idx + 1))
        else:
            days.add(_WEEKDAY_MAP[token])
    return days


def _parse_hhmm(hour_str: str, min_str: str) -> int | None:
    hour = int(hour_str)
    minute = int(min_str)
    if hour == 24 and minute == 0:
        return 1440
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour * 60 + minute
    return None


def _parse_time_spans(expr: str) -> list[tuple[int, int]] | None:
    cleaned = expr.strip().lower()
    if cleaned in {"off", "closed"}:
        return []

    spans: list[tuple[int, int]] = []
    for raw_span in cleaned.split(","):
        match = _TIME_SPAN_RE.match(raw_span.strip())
        if not match:
            return None
        start_min = _parse_hhmm(match.group(1), match.group(2))
        end_min = _parse_hhmm(match.group(3), match.group(4))
        if start_min is None or end_min is None:
            return None
        if end_min <= start_min:
            end_min = 1440
        spans.append((start_min, end_min))
    return spans


def evaluate_opening_hours_for_date(
    opening_hours: str | None,
    target_date: date,
) -> tuple[OpeningHoursStatus, list[tuple[int, int]]]:
    """Parse common OSM opening_hours rules for a specific calendar date."""
    if opening_hours is None or not opening_hours.strip():
        return "unknown", []

    normalized = " ".join(opening_hours.strip().split())
    if normalized.lower() == "24/7":
        return "known", [(0, 1440)]

    target_weekday = target_date.weekday()
    matched_intervals: list[tuple[int, int]] = []
    parsed_any_rule = False

    for raw_rule in normalized.split(";"):
        rule = raw_rule.strip()
        if not rule:
            continue

        day_match = re.match(
            r"^([A-Za-z,\s-]+?)\s+(off|closed|\d{1,2}:\d{2}.*)$",
            rule,
            re.I,
        )
        if day_match and _DAY_SELECTOR_RE.match(day_match.group(1).strip()):
            rule_days = _expand_weekday_selector(day_match.group(1).strip())
            spans = _parse_time_spans(day_match.group(2))
            if spans is None:
                return "unverified", []
            parsed_any_rule = True
            if target_weekday in rule_days:
                matched_intervals = spans
            continue

        spans = _parse_time_spans(rule)
        if spans is not None:
            parsed_any_rule = True
            matched_intervals = spans
            continue

        return "unverified", []

    if not parsed_any_rule:
        return "unverified", []
    return "known", matched_intervals


def _intersect_intervals(
    base: list[tuple[int, int]],
    allowed: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    for b_start, b_end in base:
        for a_start, a_end in allowed:
            start = max(b_start, a_start)
            end = min(b_end, a_end)
            if end > start:
                result.append((start, end))
    result.sort()
    return result


def _subtract_interval(
    segments: list[tuple[int, int]],
    block_start: int,
    block_end: int,
) -> list[tuple[int, int]]:
    remaining: list[tuple[int, int]] = []
    for seg_start, seg_end in segments:
        if block_end <= seg_start or block_start >= seg_end:
            remaining.append((seg_start, seg_end))
            continue
        if block_start > seg_start:
            remaining.append((seg_start, block_start))
        if block_end < seg_end:
            remaining.append((block_end, seg_end))
    return remaining


def _find_earliest_fit(
    window_start: int,
    window_end: int,
    occupied: list[tuple[int, int]],
    duration: int,
    transition_minutes: int,
    allowed_intervals: list[tuple[int, int]] | None,
) -> tuple[int, int] | None:
    segments: list[tuple[int, int]] = [(window_start, window_end)]
    if allowed_intervals is not None:
        segments = _intersect_intervals(segments, allowed_intervals)

    for occ_start, occ_end in sorted(occupied):
        segments = _subtract_interval(
            segments,
            occ_start - transition_minutes,
            occ_end + transition_minutes,
        )

    for seg_start, seg_end in segments:
        if seg_end - seg_start >= duration:
            return seg_start, seg_start + duration
    return None


def _diagnose_infeasibility(
    candidate: ItineraryCandidate,
    trip_dates: Sequence[date],
    windows: Sequence[TimeWindowSpec],
    placements: Sequence[_PlacementWindow] | None = None,
) -> tuple[InfeasibilityReasonCode, str]:
    """Explain why ``candidate`` found no time, judged by the ranges it may be placed in."""
    ranges = (
        [(p.start_min, p.end_min) for p in placements]
        if placements
        else [(_to_minutes(w.start_time), _to_minutes(w.end_time)) for w in windows]
    )
    max_window_minutes = max(end - start for start, end in ranges)
    if candidate.visit_duration_minutes > max_window_minutes:
        return (
            "exceeds_max_window_duration",
            f"{candidate.name} requires {candidate.visit_duration_minutes} minutes, "
            f"exceeding the longest daily window ({max_window_minutes} minutes).",
        )

    day_evaluations = [
        evaluate_opening_hours_for_date(candidate.opening_hours, visit_date)
        for visit_date in trip_dates
    ]
    if all(status == "known" and not intervals for status, intervals in day_evaluations):
        return (
            "closed_during_trip_dates",
            f"{candidate.name} is closed on all trip dates "
            f"({trip_dates[0].isoformat()} to {trip_dates[-1].isoformat()}) "
            f"according to known opening hours ({candidate.opening_hours}).",
        )

    any_window_fits = False
    for status, intervals in day_evaluations:
        if status == "known" and not intervals:
            continue
        allowed = intervals if status == "known" else None
        for range_start, range_end in ranges:
            fit = _find_earliest_fit(
                range_start,
                range_end,
                [],
                candidate.visit_duration_minutes,
                0,
                allowed,
            )
            if fit is not None:
                any_window_fits = True
                break
        if any_window_fits:
            break

    if not any_window_fits:
        return (
            "outside_scheduling_windows",
            f"{candidate.name} ({candidate.visit_duration_minutes} min, "
            f"opening hours: {candidate.opening_hours}) does not fit inside "
            "any daily scheduling window.",
        )

    if candidate.category == RESTAURANT_CATEGORY:
        return (
            "insufficient_time_capacity",
            f"{candidate.name} could not be scheduled because each day already has "
            "a lunch and a dinner restaurant.",
        )
    if candidate.category == CAFE_CATEGORY:
        return (
            "insufficient_time_capacity",
            f"{candidate.name} could not be scheduled because there is one coffee stop "
            "per day, before 13:00, and every day already has one.",
        )
    return (
        "insufficient_time_capacity",
        f"{candidate.name} could not be scheduled because higher-priority visits "
        "filled all compatible time windows.",
    )


@dataclass(frozen=True)
class _PlacementWindow:
    """A time range one candidate may be placed in, with the meal it stands for (if any)."""

    slot: TimeSlotName
    start_min: int
    end_min: int
    meal: str | None = None


@dataclass
class _PlacedVisit:
    candidate: ItineraryCandidate
    day_idx: int
    slot: TimeSlotName
    start_min: int
    end_min: int
    meal: str | None
    oh_status: OpeningHoursStatus


def _slot_for_start(start_min: int) -> TimeSlotName:
    """Same boundaries the trip editor and save endpoint use to label a start time."""
    if start_min < 12 * 60:
        return "morning"
    if start_min < 18 * 60:
        return "afternoon"
    return "evening"


def _placement_windows(
    category: str,
    windows: Sequence[TimeWindowSpec],
    windows_by_slot: dict[TimeSlotName, TimeWindowSpec],
) -> list[_PlacementWindow]:
    """Where a candidate of ``category`` may go, in order of preference."""
    if category == RESTAURANT_CATEGORY:
        placements = [
            _PlacementWindow(
                "afternoon", _to_minutes(LUNCH_START), _to_minutes(LUNCH_LATEST_END), "lunch"
            )
        ]
        evening = windows_by_slot.get("evening")
        if evening is not None:
            placements.append(
                _PlacementWindow(
                    "evening",
                    _to_minutes(evening.start_time),
                    _to_minutes(evening.end_time),
                    "dinner",
                )
            )
        return placements

    if category == CAFE_CATEGORY:
        morning = windows_by_slot.get("morning")
        if morning is not None and morning.start_time < CAFE_LATEST_START:
            return [
                _PlacementWindow(
                    "morning", _to_minutes(morning.start_time), _to_minutes(morning.end_time)
                )
            ]

    slot_order = _CATEGORY_WINDOW_ORDER.get(category, _DEFAULT_WINDOW_ORDER)
    ordered = [windows_by_slot[slot] for slot in slot_order if slot in windows_by_slot]
    ordered += [window for window in windows if window not in ordered]
    return [
        _PlacementWindow(w.slot, _to_minutes(w.start_time), _to_minutes(w.end_time))
        for w in ordered
    ]


def _in_time_order(visits: Sequence[_PlacedVisit]) -> list[_PlacedVisit]:
    return sorted(visits, key=lambda v: (v.start_min, v.end_min, v.candidate.poi_id))


def _adjacent_restaurants(visits: Sequence[_PlacedVisit]) -> tuple[_PlacedVisit, ...] | None:
    """The first two restaurants of a day with no sight to visit between them, if any.

    A café or bar between two meals does not count: travelers who just ate want to see
    something (a museum, landmark, park...) before the next meal.
    """
    previous_meal: _PlacedVisit | None = None
    for visit in _in_time_order(visits):
        category = visit.candidate.category
        if category in SIGHTSEEING_CATEGORIES:
            previous_meal = None
        elif category == RESTAURANT_CATEGORY:
            if previous_meal is not None:
                return previous_meal, visit
            previous_meal = visit
    return None


def allocate_itinerary(
    candidates: Sequence[ItineraryCandidate],
    *,
    start_date: date,
    end_date: date,
    timezone: str,
    destination_slug: str = "unknown",
    windows: Sequence[TimeWindowSpec] = DEFAULT_TIME_WINDOWS,
    transition_minutes: int = DEFAULT_TRANSITION_MINUTES,
    max_cluster_radius_km: float = DEFAULT_CLUSTER_RADIUS_KM,
) -> GeneratedItinerary:
    """Schedule grouped candidates into non-overlapping local morning/afternoon/evening windows."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")

    day_count = (end_date - start_date).days + 1
    if not (MIN_TRIP_DAYS <= day_count <= MAX_TRIP_DAYS):
        raise ValueError(
            f"Trip duration must be between {MIN_TRIP_DAYS} and {MAX_TRIP_DAYS} days "
            f"(got {day_count})."
        )

    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Unsupported IANA timezone '{timezone}'.") from exc

    if transition_minutes < 0:
        raise ValueError("transition_minutes cannot be negative.")
    if not windows:
        raise ValueError("At least one scheduling window is required.")
    for window in windows:
        if window.end_time <= window.start_time:
            raise ValueError(f"Window '{window.slot}' must have end_time > start_time.")

    windows_by_slot: dict[TimeSlotName, TimeWindowSpec] = {
        window.slot: window for window in windows
    }
    total_window_minutes = sum(
        _to_minutes(w.end_time) - _to_minutes(w.start_time) for w in windows
    )

    grouping = group_candidates_for_trip(
        candidates,
        day_count=day_count,
        max_cluster_radius_km=max_cluster_radius_km,
        target_day_minutes=total_window_minutes,
    )

    trip_dates = [start_date + timedelta(days=offset) for offset in range(day_count)]
    placed: list[list[_PlacedVisit]] = [[] for _ in range(day_count)]
    # Kept in step: unscheduled[i] is the candidate infeasible_selections[i] explains.
    unscheduled: list[ItineraryCandidate] = []
    infeasible_selections: list[InfeasibleSelection] = []
    scheduled_poi_ids: set[str] = set()
    scheduled_days_by_poi: dict[str, set[int]] = {}

    def record_infeasible(
        cand: ItineraryCandidate,
        reason_code: InfeasibilityReasonCode,
        explanation: str,
    ) -> None:
        unscheduled.append(cand)
        infeasible_selections.append(
            InfeasibleSelection(
                poi_id=cand.poi_id,
                name=cand.name,
                category=cand.category,
                priority_tier=cand.priority_tier,
                pinned=cand.pinned,
                selected_by_user=cand.selected_by_user,
                reason_code=reason_code,
                explanation=explanation,
            )
        )

    def opening_hours_on(cand: ItineraryCandidate, day_idx: int):
        """``(status, allowed intervals or None)``; ``None`` status when closed that day."""
        oh_status, oh_intervals = evaluate_opening_hours_for_date(
            cand.opening_hours, trip_dates[day_idx]
        )
        if oh_status == "known" and not oh_intervals:
            return None, None
        return oh_status, (oh_intervals if oh_status == "known" else None)

    def mark_scheduled(cand: ItineraryCandidate, day_idx: int) -> None:
        scheduled_poi_ids.add(cand.poi_id)
        scheduled_days_by_poi.setdefault(cand.poi_id, set()).add(day_idx)

    def mark_removed(cand: ItineraryCandidate, day_idx: int) -> None:
        poi_days = scheduled_days_by_poi.get(cand.poi_id, set())
        poi_days.discard(day_idx)
        if not poi_days:
            scheduled_poi_ids.discard(cand.poi_id)

    def try_place(
        cand: ItineraryCandidate,
        day_order: Sequence[int],
        *,
        avoid_adjacent_restaurants: bool = False,
    ) -> _PlacedVisit | None:
        """Place ``cand`` at the earliest fitting time on the first day that has room."""
        placements = _placement_windows(cand.category, windows, windows_by_slot)
        for day_idx in day_order:
            oh_status, allowed_intervals = opening_hours_on(cand, day_idx)
            if oh_status is None:
                continue
            day_visits = placed[day_idx]
            if cand.category == CAFE_CATEGORY and any(
                visit.candidate.category == CAFE_CATEGORY for visit in day_visits
            ):
                continue
            used_meals = {visit.meal for visit in day_visits if visit.meal}
            occupied = [(visit.start_min, visit.end_min) for visit in day_visits]

            for placement in placements:
                if placement.meal and placement.meal in used_meals:
                    continue
                window_end = placement.end_min
                if cand.category == CAFE_CATEGORY:
                    # Starting before 13:00 means ending by 12:59 + the visit itself.
                    window_end = min(
                        window_end,
                        _to_minutes(CAFE_LATEST_START) - 1 + cand.visit_duration_minutes,
                    )
                fit = _find_earliest_fit(
                    placement.start_min,
                    window_end,
                    occupied,
                    cand.visit_duration_minutes,
                    transition_minutes,
                    allowed_intervals,
                )
                if fit is None:
                    continue
                visit = _PlacedVisit(
                    candidate=cand,
                    day_idx=day_idx,
                    slot=placement.slot,
                    start_min=fit[0],
                    end_min=fit[1],
                    meal=placement.meal,
                    oh_status=oh_status,
                )
                if avoid_adjacent_restaurants and _adjacent_restaurants([*day_visits, visit]):
                    continue
                day_visits.append(visit)
                mark_scheduled(cand, day_idx)
                return visit
        return None

    def fit_between(
        cand: ItineraryCandidate,
        day_idx: int,
        gap_start: int,
        gap_end: int,
        ignore: _PlacedVisit | None = None,
    ) -> tuple[OpeningHoursStatus, int, int] | None:
        oh_status, allowed_intervals = opening_hours_on(cand, day_idx)
        if oh_status is None:
            return None
        occupied = [(v.start_min, v.end_min) for v in placed[day_idx] if v is not ignore]
        fit = _find_earliest_fit(
            gap_start,
            gap_end,
            occupied,
            cand.visit_duration_minutes,
            transition_minutes,
            allowed_intervals,
        )
        return None if fit is None else (oh_status, fit[0], fit[1])

    def fill_gap(day_idx: int, lunch: _PlacedVisit, dinner: _PlacedVisit) -> bool:
        """Put something to visit between two restaurants that would follow each other."""
        gap_start, gap_end = lunch.end_min, dinner.start_min

        # 1. A sight, park or museum that did not fit anywhere yet.
        waiting = sorted(
            (
                index
                for index, cand in enumerate(unscheduled)
                if cand.category in SIGHTSEEING_CATEGORIES
                and (cand.poi_id not in scheduled_poi_ids or cand.allow_repeat)
            ),
            key=lambda index: (
                priority_rank(unscheduled[index]),
                -unscheduled[index].recommendation_score,
                unscheduled[index].poi_id,
            ),
        )
        for index in waiting:
            cand = unscheduled[index]
            fit = fit_between(cand, day_idx, gap_start, gap_end)
            if fit is None:
                continue
            oh_status, start_min, end_min = fit
            placed[day_idx].append(
                _PlacedVisit(
                    candidate=cand,
                    day_idx=day_idx,
                    slot=_slot_for_start(start_min),
                    start_min=start_min,
                    end_min=end_min,
                    meal=None,
                    oh_status=oh_status,
                )
            )
            mark_scheduled(cand, day_idx)
            del unscheduled[index]
            del infeasible_selections[index]
            return True

        # 2. A sight already planned for this day, moved from the morning to after lunch.
        for visit in _in_time_order(placed[day_idx]):
            if visit.candidate.category not in SIGHTSEEING_CATEGORIES:
                continue
            if visit.end_min > gap_start:
                break
            fit = fit_between(visit.candidate, day_idx, gap_start, gap_end, ignore=visit)
            if fit is None:
                continue
            visit.oh_status, visit.start_min, visit.end_min = fit
            visit.slot = _slot_for_start(visit.start_min)
            return True

        # 3. A sight borrowed from another day that has more than it needs: that day must
        #    still have a sight between its own meals afterwards.
        donor_days = sorted(
            (d for d in range(day_count) if d != day_idx),
            key=lambda d: (
                -sum(v.candidate.category in SIGHTSEEING_CATEGORIES for v in placed[d]),
                abs(d - day_idx),
                d,
            ),
        )
        for donor_idx in donor_days:
            for visit in _in_time_order(placed[donor_idx]):
                cand = visit.candidate
                if cand.category not in SIGHTSEEING_CATEGORIES or cand.pinned:
                    continue
                if day_idx in scheduled_days_by_poi.get(cand.poi_id, set()):
                    continue
                remaining = [v for v in placed[donor_idx] if v is not visit]
                if _adjacent_restaurants(remaining):
                    continue
                fit = fit_between(cand, day_idx, gap_start, gap_end)
                if fit is None:
                    continue
                placed[donor_idx].remove(visit)
                mark_removed(cand, donor_idx)
                visit.day_idx = day_idx
                visit.oh_status, visit.start_min, visit.end_min = fit
                visit.slot = _slot_for_start(visit.start_min)
                visit.meal = None
                placed[day_idx].append(visit)
                mark_scheduled(cand, day_idx)
                return True
        return False

    tiered_assignments: list[tuple[int, ItineraryCandidate]] = [
        (day_idx, cand)
        for day_idx, plan in enumerate(grouping.day_plans)
        for cand in plan.candidates
    ]

    # Within each priority tier, restaurants claim lunch and dinner first, so bars and other
    # evening places follow dinner instead of taking its time.
    meals_first = sorted(
        tiered_assignments,
        key=lambda assignment: assignment[1].category != RESTAURANT_CATEGORY,
    )

    for tier in (0, 1, 2):
        for home_day_idx, cand in meals_first:
            if priority_rank(cand) != tier:
                continue

            if cand.poi_id in scheduled_poi_ids and not cand.allow_repeat:
                record_infeasible(
                    cand,
                    "duplicate_unrequested_repeat",
                    f"{cand.name} is already scheduled in this itinerary "
                    "and repeat visits were not requested.",
                )
                continue

            used_days = scheduled_days_by_poi.get(cand.poi_id, set())
            day_order = sorted(
                range(day_count),
                key=lambda d: (d in used_days, abs(d - home_day_idx), d),
            )
            if try_place(cand, day_order) is None:
                reason_code, explanation = _diagnose_infeasibility(
                    cand,
                    trip_dates,
                    windows,
                    _placement_windows(cand.category, windows, windows_by_slot),
                )
                record_infeasible(cand, reason_code, explanation)

    # Two restaurants never follow each other. Put a visit between lunch and dinner; if there
    # is nothing to visit, move the lower-priority restaurant to another day, or leave it out.
    for day_idx in range(day_count):
        while (pair := _adjacent_restaurants(placed[day_idx])) is not None:
            first, second = pair
            if fill_gap(day_idx, first, second):
                continue
            victim = max(
                pair,
                key=lambda v: (
                    priority_rank(v.candidate),
                    -v.candidate.recommendation_score,
                    v.start_min,
                ),
            )
            placed[day_idx].remove(victim)
            mark_removed(victim.candidate, day_idx)
            used_days = scheduled_days_by_poi.get(victim.candidate.poi_id, set())
            other_days = sorted(
                (d for d in range(day_count) if d != day_idx and d not in used_days),
                key=lambda d: (abs(d - day_idx), d),
            )
            if try_place(victim.candidate, other_days, avoid_adjacent_restaurants=True):
                continue
            record_infeasible(
                victim.candidate,
                "insufficient_time_capacity",
                f"{victim.candidate.name} was left out so that two restaurants are not "
                "scheduled one after the other; no day had a free lunch or dinner time "
                "with a sight to visit in between.",
            )

    day_items: list[list[ScheduledItineraryItem]] = [[] for _ in range(day_count)]
    for day_idx, visits in enumerate(placed):
        for visit in visits:
            cand = visit.candidate
            day_items[day_idx].append(
                ScheduledItineraryItem(
                    poi_id=cand.poi_id,
                    name=cand.name,
                    category=cand.category,
                    latitude=cand.latitude,
                    longitude=cand.longitude,
                    scheduled_date=trip_dates[day_idx],
                    time_slot=visit.slot,
                    start_time=_from_minutes(visit.start_min),
                    end_time=_from_minutes(visit.end_min),
                    duration_minutes=cand.visit_duration_minutes,
                    position=1,
                    priority_tier=cand.priority_tier,
                    pinned=cand.pinned,
                    selected_by_user=cand.selected_by_user,
                    opening_hours=cand.opening_hours,
                    opening_hours_status=visit.oh_status,
                    opening_hours_warning=(
                        None if visit.oh_status == "known" else _UNCONFIRMED_HOURS_WARNING
                    ),
                    admission_cost_eur=cand.admission_cost_eur,
                    admission_fee_status=cand.admission_fee_status,
                    indoor_outdoor=cand.indoor_outdoor,
                    website=cand.website,
                )
            )

    days: list[ItineraryDay] = []
    unconfirmed_count = 0
    for day_idx, visit_date in enumerate(trip_dates):
        sorted_items = sorted(
            day_items[day_idx],
            key=lambda item: (item.start_time, item.end_time, item.poi_id),
        )
        positioned_items = [
            item.model_copy(update={"position": pos})
            for pos, item in enumerate(sorted_items, start=1)
        ]
        unconfirmed_count += sum(
            1 for item in positioned_items if item.opening_hours_status != "known"
        )
        scheduled_minutes = sum(item.duration_minutes for item in positioned_items)
        days.append(
            ItineraryDay(
                day_index=day_idx + 1,
                scheduled_date=visit_date,
                items=positioned_items,
                total_scheduled_minutes=scheduled_minutes,
                free_minutes=max(0, total_window_minutes - scheduled_minutes),
            )
        )

    warnings: list[str] = []
    if unconfirmed_count > 0:
        warnings.append(
            f"{unconfirmed_count} scheduled visit(s) have unconfirmed opening hours; "
            "verify locally before visiting."
        )
    unscheduled_user_picks = [
        item
        for item in infeasible_selections
        if (item.pinned or item.selected_by_user)
        and item.reason_code != "duplicate_unrequested_repeat"
    ]
    if unscheduled_user_picks:
        warnings.append(
            f"{len(unscheduled_user_picks)} pinned or selected attraction(s) "
            "could not be scheduled within the trip constraints."
        )

    return GeneratedItinerary(
        destination_slug=destination_slug,
        timezone=timezone,
        start_date=start_date,
        end_date=end_date,
        day_count=day_count,
        days=days,
        unscheduled_candidates=unscheduled,
        infeasible_selections=infeasible_selections,
        warnings=warnings,
    )
