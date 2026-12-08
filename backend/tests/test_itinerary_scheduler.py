"""Unit tests for VOY-80 variable-duration window allocation and opening hours."""

from __future__ import annotations

from datetime import date, time

import pytest

from app.schemas.itinerary import ItineraryCandidate, TimeWindowSpec
from app.services.itinerary_scheduler import (
    allocate_itinerary,
    evaluate_opening_hours_for_date,
)
from tests.fixtures.itinerary_test_data import (
    bucharest_multi_cluster_candidates,
    paris_dense_center_candidates,
    sparse_bled_candidates,
)


def _assert_no_overlaps(itinerary) -> None:
    for day in itinerary.days:
        assert day.scheduled_date >= itinerary.start_date
        assert day.scheduled_date <= itinerary.end_date
        for idx in range(len(day.items)):
            item = day.items[idx]
            assert item.scheduled_date == day.scheduled_date
            assert item.position == idx + 1
            assert item.end_time > item.start_time
            if idx > 0:
                prev = day.items[idx - 1]
                assert item.start_time >= prev.end_time


def test_opening_hours_parser_handles_ranges_wraparound_24_7_off_and_unknown() -> None:
    monday = date(2026, 7, 6)
    tuesday = date(2026, 7, 7)
    wednesday = date(2026, 7, 8)
    sunday = date(2026, 7, 12)

    assert evaluate_opening_hours_for_date(None, monday) == ("unknown", [])
    assert evaluate_opening_hours_for_date("   ", monday) == ("unknown", [])
    assert evaluate_opening_hours_for_date("24/7", monday) == ("known", [(0, 1440)])
    assert evaluate_opening_hours_for_date("by appointment", monday) == ("unverified", [])

    # Wrap-around range We-Mo: closed Tuesday, open Monday & Wednesday.
    assert evaluate_opening_hours_for_date("We-Mo 09:00-18:00", tuesday) == ("known", [])
    assert evaluate_opening_hours_for_date("We-Mo 09:00-18:00", monday) == (
        "known",
        [(540, 1080)],
    )
    assert evaluate_opening_hours_for_date("We-Mo 09:00-18:00", wednesday) == (
        "known",
        [(540, 1080)],
    )

    # Override rule: Mo-Su with Su off
    assert evaluate_opening_hours_for_date("Mo-Su 09:00-18:00; Su off", sunday) == (
        "known",
        [],
    )


def test_variable_durations_pack_multiple_visits_into_single_window_without_overlap() -> None:
    candidates = [
        ItineraryCandidate(
            poi_id="short-1",
            name="Morning Landmark",
            category="landmark",
            latitude=44.4320,
            longitude=26.1000,
            visit_duration_minutes=45,
            recommendation_score=95.0,
            pinned=True,
            opening_hours="Mo-Su 09:00-20:00",
        ),
        ItineraryCandidate(
            poi_id="short-2",
            name="Morning Park",
            category="park",
            latitude=44.4325,
            longitude=26.1005,
            visit_duration_minutes=60,
            recommendation_score=90.0,
            selected_by_user=True,
            opening_hours="Mo-Su 09:00-20:00",
        ),
        ItineraryCandidate(
            poi_id="short-3",
            name="Morning Cafe",
            category="cafe",
            latitude=44.4328,
            longitude=26.1010,
            visit_duration_minutes=40,
            recommendation_score=85.0,
            opening_hours="Mo-Su 09:00-20:00",
        ),
    ]

    itinerary = allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 6),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
        transition_minutes=15,
    )

    day_items = itinerary.days[0].items
    assert len(day_items) == 3
    assert all(item.time_slot == "morning" for item in day_items)
    assert day_items[0].start_time == time(9, 0)
    assert day_items[0].end_time == time(9, 45)
    assert day_items[1].start_time == time(10, 0)
    assert day_items[1].end_time == time(11, 0)
    assert day_items[2].start_time == time(11, 15)
    assert day_items[2].end_time == time(11, 55)
    assert itinerary.days[0].total_scheduled_minutes == 145
    assert itinerary.days[0].free_minutes == 600 - 145
    _assert_no_overlaps(itinerary)


def test_respects_known_opening_hours_within_windows_and_across_closed_days() -> None:
    # Monday 2026-07-06 (museum closed), Tuesday 2026-07-07 (museum open 13:30-16:00)
    candidates = [
        ItineraryCandidate(
            poi_id="strict-museum",
            name="Afternoon Only Museum",
            category="museum",
            latitude=44.4396,
            longitude=26.0963,
            visit_duration_minutes=90,
            recommendation_score=92.0,
            pinned=True,
            opening_hours="Tu-Su 13:30-16:00",
        ),
    ]

    itinerary = allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 7),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    assert itinerary.days[0].items == []
    assert len(itinerary.days[1].items) == 1
    scheduled = itinerary.days[1].items[0]
    assert scheduled.scheduled_date == date(2026, 7, 7)
    assert scheduled.time_slot == "afternoon"
    assert scheduled.start_time == time(13, 30)
    assert scheduled.end_time == time(15, 0)
    assert scheduled.opening_hours_status == "known"
    assert scheduled.opening_hours_warning is None


def test_flags_unknown_opening_hours_explicitly() -> None:
    itinerary = allocate_itinerary(
        sparse_bled_candidates(),
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 7),
        timezone="Europe/Ljubljana",
        destination_slug="bled",
    )

    scheduled_by_id = {item.poi_id: item for day in itinerary.days for item in day.items}
    assert scheduled_by_id["bled-castle"].opening_hours_status == "known"
    assert scheduled_by_id["bled-castle"].opening_hours_warning is None

    assert scheduled_by_id["bled-lake-walk"].opening_hours_status == "unknown"
    assert scheduled_by_id["bled-lake-walk"].opening_hours_warning is not None
    assert len(itinerary.warnings) == 1


def test_pinned_attractions_receive_priority_when_capacity_is_tight() -> None:
    # Single 1-day trip where a long pinned attraction competes with ranked alternatives.
    candidates = [
        ItineraryCandidate(
            poi_id="alt-1",
            name="Alternative One",
            category="museum",
            latitude=44.4320,
            longitude=26.1000,
            visit_duration_minutes=150,
            recommendation_score=99.0,
            pinned=False,
            selected_by_user=False,
        ),
        ItineraryCandidate(
            poi_id="alt-2",
            name="Alternative Two",
            category="museum",
            latitude=44.4321,
            longitude=26.1001,
            visit_duration_minutes=150,
            recommendation_score=98.0,
            pinned=False,
            selected_by_user=False,
        ),
        ItineraryCandidate(
            poi_id="alt-3",
            name="Alternative Three",
            category="museum",
            latitude=44.4322,
            longitude=26.1002,
            visit_duration_minutes=150,
            recommendation_score=97.0,
            pinned=False,
            selected_by_user=False,
        ),
        ItineraryCandidate(
            poi_id="pin-must",
            name="Pinned Must See",
            category="museum",
            latitude=44.4323,
            longitude=26.1003,
            visit_duration_minutes=150,
            recommendation_score=40.0,
            pinned=True,
            selected_by_user=True,
        ),
    ]

    itinerary = allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 6),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    scheduled_ids = {item.poi_id for item in itinerary.days[0].items}
    assert "pin-must" in scheduled_ids
    assert len(itinerary.unscheduled_candidates) == 1


def test_validates_date_range_duration_limit_and_iana_timezone() -> None:
    candidates = sparse_bled_candidates()

    with pytest.raises(ValueError, match="end_date"):
        allocate_itinerary(
            candidates,
            start_date=date(2026, 7, 10),
            end_date=date(2026, 7, 9),
            timezone="Europe/Ljubljana",
        )

    with pytest.raises(ValueError, match="between 1 and 7"):
        allocate_itinerary(
            candidates,
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 8),
            timezone="Europe/Ljubljana",
        )

    with pytest.raises(ValueError, match="timezone"):
        allocate_itinerary(
            candidates,
            start_date=date(2026, 7, 6),
            end_date=date(2026, 7, 7),
            timezone="Mars/Olympus_Mons",
        )


def test_sparse_trip_leaves_remaining_time_and_days_free_without_inventing_pois() -> None:
    itinerary = allocate_itinerary(
        sparse_bled_candidates(),
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 8),
        timezone="Europe/Ljubljana",
        destination_slug="bled",
    )

    assert itinerary.day_count == 3
    scheduled_ids = [item.poi_id for day in itinerary.days for item in day.items]
    assert set(scheduled_ids) == {"bled-castle", "bled-lake-walk"}
    assert itinerary.days[1].items == []
    assert itinerary.days[2].items == []
    assert itinerary.days[2].free_minutes == 600
    _assert_no_overlaps(itinerary)


def test_bucharest_and_paris_fixtures_produce_valid_non_overlapping_itineraries() -> None:
    # Wednesday-Friday so MNAR (We-Su) is open.
    buc = allocate_itinerary(
        bucharest_multi_cluster_candidates(),
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 10),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )
    assert buc.day_count == 3
    _assert_no_overlaps(buc)
    assert sum(len(d.items) for d in buc.days) == 9

    par = allocate_itinerary(
        paris_dense_center_candidates(),
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 9),
        timezone="Europe/Paris",
        destination_slug="paris",
    )
    assert par.day_count == 2
    _assert_no_overlaps(par)
    scheduled_paris_ids = {item.poi_id for day in par.days for item in day.items}
    assert {"par-louvre", "par-orsay"}.issubset(scheduled_paris_ids)


def _candidate(
    poi_id: str,
    category: str,
    *,
    minutes: int = 60,
    score: float = 50.0,
    selected: bool = False,
    pinned: bool = False,
    opening_hours: str = "Mo-Su 07:00-23:00",
) -> ItineraryCandidate:
    # All within a few hundred metres, so they group onto the same day.
    offset = (sum(map(ord, poi_id)) % 7) * 0.0005
    return ItineraryCandidate(
        poi_id=poi_id,
        name=poi_id.replace("-", " ").title(),
        category=category,
        latitude=48.8566 + offset,
        longitude=2.3522 + offset,
        visit_duration_minutes=minutes,
        recommendation_score=score,
        selected_by_user=selected or pinned,
        pinned=pinned,
        opening_hours=opening_hours,
    )


def _assert_no_back_to_back_restaurants(itinerary) -> None:
    for day in itinerary.days:
        categories = [item.category for item in day.items]
        for first, second in zip(categories, categories[1:], strict=False):
            assert not (first == "restaurant" and second == "restaurant"), categories


def _one_day(candidates, **kwargs):
    return allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 6),
        timezone="Europe/Paris",
        **kwargs,
    )


def test_restaurants_take_lunch_at_noon_and_dinner_in_the_evening() -> None:
    itinerary = _one_day(
        [
            _candidate("gia", "restaurant", minutes=75, score=90, selected=True),
            _candidate("doors", "restaurant", minutes=75, score=85, selected=True),
            _candidate("museum", "museum", minutes=120, score=80),
            _candidate("park", "park", minutes=60, score=70),
        ]
    )

    _assert_no_overlaps(itinerary)
    _assert_no_back_to_back_restaurants(itinerary)
    items = itinerary.days[0].items
    restaurants = [item for item in items if item.category == "restaurant"]
    assert [r.start_time for r in restaurants] == [time(12, 0), time(18, 0)]
    assert [r.time_slot for r in restaurants] == ["afternoon", "evening"]
    between = [
        item
        for item in items
        if restaurants[0].end_time <= item.start_time < restaurants[1].start_time
    ]
    assert between and all(item.category in {"museum", "park"} for item in between)


def test_dinner_leaves_room_for_a_bar_afterwards() -> None:
    itinerary = _one_day(
        [
            _candidate("dinner", "restaurant", minutes=75, score=90, selected=True),
            _candidate("lounge", "nightlife", minutes=60, score=80, selected=True),
            _candidate("museum", "museum", minutes=120, score=60),
        ]
    )

    scheduled = {item.poi_id: item for item in itinerary.days[0].items}
    assert "lounge" in scheduled
    assert scheduled["lounge"].start_time > scheduled["dinner"].start_time


def test_never_more_than_one_lunch_and_one_dinner_per_day() -> None:
    candidates = [
        _candidate(f"restaurant-{i}", "restaurant", score=90 - i, selected=True) for i in range(5)
    ] + [_candidate(f"sight-{i}", "landmark", minutes=60, score=60) for i in range(6)]

    itinerary = allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 7),
        timezone="Europe/Paris",
    )

    _assert_no_overlaps(itinerary)
    _assert_no_back_to_back_restaurants(itinerary)
    for day in itinerary.days:
        assert [item.category for item in day.items].count("restaurant") <= 2


def test_a_morning_sight_moves_between_lunch_and_dinner_instead_of_dropping_a_meal() -> None:
    # The museum only fits the morning at first; dinner would then follow lunch directly.
    itinerary = _one_day(
        [
            _candidate("lunch-spot", "restaurant", score=90, selected=True),
            _candidate("dinner-spot", "restaurant", score=85, selected=True),
            _candidate("museum", "museum", minutes=120, score=70, selected=True),
        ]
    )

    _assert_no_overlaps(itinerary)
    _assert_no_back_to_back_restaurants(itinerary)
    order = [item.poi_id for item in itinerary.days[0].items]
    assert order == ["lunch-spot", "museum", "dinner-spot"]


def test_restaurant_gives_way_only_when_there_is_nothing_to_visit() -> None:
    itinerary = _one_day(
        [
            _candidate("lunch-spot", "restaurant", score=90, selected=True),
            _candidate("dinner-spot", "restaurant", score=40),
            _candidate("coffee", "cafe", minutes=45, score=50),
        ]
    )

    _assert_no_back_to_back_restaurants(itinerary)
    scheduled = [item.poi_id for item in itinerary.days[0].items]
    assert "lunch-spot" in scheduled  # the user's pick is kept
    assert "dinner-spot" not in scheduled  # the suggestion gives way
    dropped = next(i for i in itinerary.infeasible_selections if i.poi_id == "dinner-spot")
    assert "one after the other" in dropped.explanation


def test_coffee_places_are_scheduled_before_one_pm() -> None:
    candidates = [
        _candidate(f"coffee-{i}", "cafe", minutes=45, score=90 - i, selected=True) for i in range(3)
    ] + [_candidate("museum", "museum", minutes=90, score=60)]
    relaxed = (
        TimeWindowSpec(slot="morning", start_time=time(10, 0), end_time=time(12, 0)),
        TimeWindowSpec(slot="afternoon", start_time=time(13, 30), end_time=time(16, 30)),
        TimeWindowSpec(slot="evening", start_time=time(18, 30), end_time=time(20, 30)),
    )

    for kwargs in ({}, {"windows": relaxed}):
        itinerary = allocate_itinerary(
            candidates,
            start_date=date(2026, 7, 6),
            end_date=date(2026, 7, 7),
            timezone="Europe/Paris",
            **kwargs,
        )
        _assert_no_overlaps(itinerary)
        cafes = [i for day in itinerary.days for i in day.items if i.category == "cafe"]
        assert cafes
        assert all(item.start_time < time(13, 0) for item in cafes)
