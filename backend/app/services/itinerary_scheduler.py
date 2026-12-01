"""Deterministic daily window and variable-duration itinerary scheduler (VOY-80)."""

from __future__ import annotations

import re
from collections.abc import Sequence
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
    "restaurant": ("afternoon", "evening", "morning"),
    "cafe": ("morning", "afternoon", "evening"),
}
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
) -> tuple[InfeasibilityReasonCode, str]:
    max_window_minutes = max(
        _to_minutes(window.end_time) - _to_minutes(window.start_time)
        for window in windows
    )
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
        for window in windows:
            fit = _find_earliest_fit(
                _to_minutes(window.start_time),
                _to_minutes(window.end_time),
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

    return (
        "insufficient_time_capacity",
        f"{candidate.name} could not be scheduled because higher-priority visits "
        "filled all compatible time windows.",
    )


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
    occupied: list[dict[TimeSlotName, list[tuple[int, int]]]] = [
        {w.slot: [] for w in windows} for _ in range(day_count)
    ]
    day_items: list[list[ScheduledItineraryItem]] = [[] for _ in range(day_count)]
    unscheduled: list[ItineraryCandidate] = []
    infeasible_selections: list[InfeasibleSelection] = []
    scheduled_poi_ids: set[str] = set()
    scheduled_days_by_poi: dict[str, set[int]] = {}

    tiered_assignments: list[tuple[int, ItineraryCandidate]] = [
        (day_idx, cand)
        for day_idx, plan in enumerate(grouping.day_plans)
        for cand in plan.candidates
    ]

    for tier in (0, 1, 2):
        for home_day_idx, cand in tiered_assignments:
            if priority_rank(cand) != tier:
                continue

            if cand.poi_id in scheduled_poi_ids and not cand.allow_repeat:
                unscheduled.append(cand)
                infeasible_selections.append(
                    InfeasibleSelection(
                        poi_id=cand.poi_id,
                        name=cand.name,
                        category=cand.category,
                        priority_tier=cand.priority_tier,
                        pinned=cand.pinned,
                        selected_by_user=cand.selected_by_user,
                        reason_code="duplicate_unrequested_repeat",
                        explanation=(
                            f"{cand.name} is already scheduled in this itinerary "
                            "and repeat visits were not requested."
                        ),
                    )
                )
                continue

            used_days = scheduled_days_by_poi.get(cand.poi_id, set())
            day_order = sorted(
                range(day_count),
                key=lambda d: (d in used_days, abs(d - home_day_idx), d),
            )
            slot_order = _CATEGORY_WINDOW_ORDER.get(cand.category, _DEFAULT_WINDOW_ORDER)
            ordered_windows = [
                windows_by_slot[slot] for slot in slot_order if slot in windows_by_slot
            ]
            for window in windows:
                if window not in ordered_windows:
                    ordered_windows.append(window)

            scheduled = False
            for day_idx in day_order:
                visit_date = trip_dates[day_idx]
                oh_status, oh_intervals = evaluate_opening_hours_for_date(
                    cand.opening_hours,
                    visit_date,
                )
                if oh_status == "known" and not oh_intervals:
                    continue

                allowed_intervals = oh_intervals if oh_status == "known" else None
                for window in ordered_windows:
                    fit = _find_earliest_fit(
                        _to_minutes(window.start_time),
                        _to_minutes(window.end_time),
                        occupied[day_idx][window.slot],
                        cand.visit_duration_minutes,
                        transition_minutes,
                        allowed_intervals,
                    )
                    if fit is None:
                        continue

                    start_min, end_min = fit
                    occupied[day_idx][window.slot].append((start_min, end_min))
                    scheduled_poi_ids.add(cand.poi_id)
                    scheduled_days_by_poi.setdefault(cand.poi_id, set()).add(day_idx)
                    warning = (
                        None if oh_status == "known" else _UNCONFIRMED_HOURS_WARNING
                    )
                    day_items[day_idx].append(
                        ScheduledItineraryItem(
                            poi_id=cand.poi_id,
                            name=cand.name,
                            category=cand.category,
                            latitude=cand.latitude,
                            longitude=cand.longitude,
                            scheduled_date=visit_date,
                            time_slot=window.slot,
                            start_time=_from_minutes(start_min),
                            end_time=_from_minutes(end_min),
                            duration_minutes=cand.visit_duration_minutes,
                            position=1,
                            priority_tier=cand.priority_tier,
                            pinned=cand.pinned,
                            selected_by_user=cand.selected_by_user,
                            opening_hours=cand.opening_hours,
                            opening_hours_status=oh_status,
                            opening_hours_warning=warning,
                            admission_cost_eur=cand.admission_cost_eur,
                            admission_fee_status=cand.admission_fee_status,
                            indoor_outdoor=cand.indoor_outdoor,
                            website=cand.website,
                        )
                    )
                    scheduled = True
                    break

                if scheduled:
                    break

            if not scheduled:
                unscheduled.append(cand)
                reason_code, explanation = _diagnose_infeasibility(
                    cand,
                    trip_dates,
                    windows,
                )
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
