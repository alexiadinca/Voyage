"""Unit tests for VOY-81 repeat-visit prevention and infeasible selection explanations."""

from __future__ import annotations

from datetime import date

from app.schemas.itinerary import ItineraryCandidate
from app.services.itinerary_scheduler import allocate_itinerary
from tests.fixtures.itinerary_test_data import (
    bucharest_multi_cluster_candidates,
    paris_dense_center_candidates,
)


def test_prevents_unrequested_repeat_visits_and_records_duplicate_reason() -> None:
    museum_first = ItineraryCandidate(
        poi_id="buc-mnar",
        name="National Museum of Art of Romania",
        category="museum",
        latitude=44.4396,
        longitude=26.0963,
        visit_duration_minutes=90,
        recommendation_score=95.0,
        pinned=True,
        selected_by_user=True,
        opening_hours="Mo-Su 09:00-18:00",
        allow_repeat=False,
    )
    museum_duplicate = museum_first.model_copy(
        update={"pinned": False, "recommendation_score": 80.0}
    )

    itinerary = allocate_itinerary(
        [museum_first, museum_duplicate],
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 10),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    scheduled_ids = [item.poi_id for day in itinerary.days for item in day.items]
    assert scheduled_ids.count("buc-mnar") == 1
    assert len(itinerary.infeasible_selections) == 1
    infeasible = itinerary.infeasible_selections[0]
    assert infeasible.poi_id == "buc-mnar"
    assert infeasible.reason_code == "duplicate_unrequested_repeat"
    assert "repeat" in infeasible.explanation.lower()


def test_allows_explicitly_requested_repeat_visits_across_days() -> None:
    first_visit = ItineraryCandidate(
        poi_id="bled-promenade",
        name="Lake Bled Promenade",
        category="nature",
        latitude=46.3638,
        longitude=14.0938,
        visit_duration_minutes=60,
        recommendation_score=90.0,
        pinned=True,
        allow_repeat=True,
    )
    second_visit = first_visit.model_copy()

    itinerary = allocate_itinerary(
        [first_visit, second_visit],
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 9),
        timezone="Europe/Ljubljana",
        destination_slug="bled",
    )

    scheduled_items = [item for day in itinerary.days for item in day.items]
    assert [item.poi_id for item in scheduled_items] == [
        "bled-promenade",
        "bled-promenade",
    ]
    assert scheduled_items[0].scheduled_date != scheduled_items[1].scheduled_date
    assert itinerary.infeasible_selections == []


def test_explains_closed_during_trip_dates_infeasibility() -> None:
    # 2026-07-06 (Mon) & 2026-07-07 (Tue), while museum is open We-Su only.
    closed_museum = ItineraryCandidate(
        poi_id="closed-museum",
        name="Wednesday-to-Sunday Museum",
        category="museum",
        latitude=44.4396,
        longitude=26.0963,
        visit_duration_minutes=90,
        recommendation_score=92.0,
        pinned=True,
        selected_by_user=True,
        opening_hours="We-Su 10:00-18:00",
    )

    itinerary = allocate_itinerary(
        [closed_museum],
        start_date=date(2026, 7, 6),
        end_date=date(2026, 7, 7),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    assert all(day.items == [] for day in itinerary.days)
    assert len(itinerary.infeasible_selections) == 1
    infeasible = itinerary.infeasible_selections[0]
    assert infeasible.poi_id == "closed-museum"
    assert infeasible.reason_code == "closed_during_trip_dates"
    assert "closed on all trip dates" in infeasible.explanation.lower()
    assert any("could not be scheduled" in w.lower() for w in itinerary.warnings)


def test_explains_outside_scheduling_windows_infeasibility() -> None:
    # Open only 21:30-23:30, strictly outside 09:00-12:00 / 13:00-17:00 / 18:00-21:00.
    late_club = ItineraryCandidate(
        poi_id="late-venue",
        name="Midnight Jazz Club",
        category="nightlife",
        latitude=44.4321,
        longitude=26.0981,
        visit_duration_minutes=90,
        recommendation_score=88.0,
        selected_by_user=True,
        opening_hours="Mo-Su 21:30-23:30",
    )

    itinerary = allocate_itinerary(
        [late_club],
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 9),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    assert len(itinerary.infeasible_selections) == 1
    infeasible = itinerary.infeasible_selections[0]
    assert infeasible.reason_code == "outside_scheduling_windows"
    assert "does not fit inside any daily scheduling window" in infeasible.explanation.lower()


def test_explains_exceeds_max_window_duration_infeasibility() -> None:
    # Longest default window is Afternoon (240 min); 300-min hike cannot fit in any window.
    long_hike = ItineraryCandidate(
        poi_id="full-day-hike",
        name="Carpathian Ridge Expedition",
        category="adventure",
        latitude=45.5955,
        longitude=25.5535,
        visit_duration_minutes=300,
        recommendation_score=91.0,
        pinned=True,
    )

    itinerary = allocate_itinerary(
        [long_hike],
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 9),
        timezone="Europe/Bucharest",
        destination_slug="poiana-brasov",
    )

    assert len(itinerary.infeasible_selections) == 1
    infeasible = itinerary.infeasible_selections[0]
    assert infeasible.reason_code == "exceeds_max_window_duration"
    assert "300 minutes" in infeasible.explanation


def test_explains_insufficient_time_capacity_when_higher_priority_fills_trip() -> None:
    candidates = [
        ItineraryCandidate(
            poi_id=f"pin-{i}",
            name=f"Pinned Stop {i}",
            category="museum",
            latitude=44.432 + i * 0.0001,
            longitude=26.100,
            visit_duration_minutes=150,
            recommendation_score=95.0 - i,
            pinned=True,
        )
        for i in range(3)
    ]
    candidates.append(
        ItineraryCandidate(
            poi_id="overflow-selection",
            name="Overflow Selected Stop",
            category="museum",
            latitude=44.4325,
            longitude=26.100,
            visit_duration_minutes=150,
            recommendation_score=80.0,
            selected_by_user=True,
        )
    )

    itinerary = allocate_itinerary(
        candidates,
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 8),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )

    assert len(itinerary.infeasible_selections) == 1
    infeasible = itinerary.infeasible_selections[0]
    assert infeasible.poi_id == "overflow-selection"
    assert infeasible.reason_code == "insufficient_time_capacity"
    assert "higher-priority visits" in infeasible.explanation.lower()


def test_multi_day_fixtures_never_repeat_pois_and_explain_every_unscheduled_item() -> None:
    buc = allocate_itinerary(
        bucharest_multi_cluster_candidates(),
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 10),
        timezone="Europe/Bucharest",
        destination_slug="bucharest",
    )
    buc_ids = [item.poi_id for day in buc.days for item in day.items]
    assert len(buc_ids) == len(set(buc_ids))
    assert len(buc.unscheduled_candidates) == len(buc.infeasible_selections)

    # 1-day Paris trip with 10 candidates (~840 min) forces overflow with explanations.
    par_tight = allocate_itinerary(
        paris_dense_center_candidates(),
        start_date=date(2026, 7, 8),
        end_date=date(2026, 7, 8),
        timezone="Europe/Paris",
        destination_slug="paris",
    )
    par_ids = [item.poi_id for day in par_tight.days for item in day.items]
    assert len(par_ids) == len(set(par_ids))
    assert len(par_tight.unscheduled_candidates) > 0
    assert len(par_tight.infeasible_selections) == len(par_tight.unscheduled_candidates)
    assert all(
        item.reason_code == "insufficient_time_capacity"
        for item in par_tight.infeasible_selections
    )
