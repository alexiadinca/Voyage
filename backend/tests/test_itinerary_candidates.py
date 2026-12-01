"""Unit tests for VOY-79 candidate prioritization and geographic grouping."""

from __future__ import annotations

import pytest

from app.schemas.itinerary import ItineraryCandidate
from app.services.itinerary_candidates import (
    cluster_nearby_candidates,
    group_candidates_for_trip,
    prioritize_candidates,
)
from tests.fixtures.itinerary_test_data import (
    bucharest_multi_cluster_candidates,
    paris_dense_center_candidates,
    sparse_bled_candidates,
)


def test_prioritize_candidates_orders_pins_then_selections_then_ranked_alternatives() -> None:
    candidates = [
        ItineraryCandidate(
            poi_id="alt-high",
            name="Ranked High",
            category="museum",
            latitude=44.43,
            longitude=26.10,
            visit_duration_minutes=60,
            recommendation_score=99.0,
            pinned=False,
            selected_by_user=False,
        ),
        ItineraryCandidate(
            poi_id="sel-mid",
            name="User Selected",
            category="park",
            latitude=44.43,
            longitude=26.10,
            visit_duration_minutes=60,
            recommendation_score=55.0,
            pinned=False,
            selected_by_user=True,
        ),
        ItineraryCandidate(
            poi_id="pin-low",
            name="Pinned Low Score",
            category="landmark",
            latitude=44.43,
            longitude=26.10,
            visit_duration_minutes=45,
            recommendation_score=20.0,
            pinned=True,
            selected_by_user=False,
        ),
        ItineraryCandidate(
            poi_id="pin-high",
            name="Pinned High Score",
            category="museum",
            latitude=44.43,
            longitude=26.10,
            visit_duration_minutes=90,
            recommendation_score=85.0,
            pinned=True,
            selected_by_user=True,
        ),
    ]

    ordered = prioritize_candidates(candidates)
    assert [item.poi_id for item in ordered] == [
        "pin-high",
        "pin-low",
        "sel-mid",
        "alt-high",
    ]


def test_cluster_nearby_candidates_groups_distinct_bucharest_neighborhoods() -> None:
    candidates = bucharest_multi_cluster_candidates()
    clusters = cluster_nearby_candidates(candidates, max_radius_km=2.0)

    assert len(clusters) == 3
    cluster_sets = [{item.poi_id for item in cluster.candidates} for cluster in clusters]
    assert {"buc-mnar", "buc-stavropoleos", "buc-caru-cu-bere"} in cluster_sets
    assert {"buc-village-museum", "buc-herastrau-park", "buc-triumph-arch"} in cluster_sets
    assert {
        "buc-botanical-garden",
        "buc-cotroceni-museum",
        "buc-cotroceni-cafe",
    } in cluster_sets

    # Clusters with pinned attractions must appear before unpinned clusters.
    assert clusters[0].pinned_count >= 1
    assert clusters[1].pinned_count >= 1
    assert clusters[2].pinned_count == 0


def test_group_candidates_for_trip_assigns_separate_clusters_to_separate_days() -> None:
    result = group_candidates_for_trip(
        bucharest_multi_cluster_candidates(),
        day_count=3,
        max_cluster_radius_km=2.0,
    )

    assert result.day_count == 3
    assert len(result.day_plans) == 3
    assert all(len(plan.candidates) == 3 for plan in result.day_plans)
    assert all(len(plan.cluster_ids) == 1 for plan in result.day_plans)

    # First two days contain the clusters with pinned attractions.
    assert result.day_plans[0].pinned_count == 1
    assert result.day_plans[1].pinned_count == 1
    assert result.day_plans[0].candidates[0].pinned is True
    assert result.day_plans[1].candidates[0].pinned is True


def test_group_candidates_for_trip_merges_excess_clusters_by_proximity() -> None:
    result = group_candidates_for_trip(
        bucharest_multi_cluster_candidates(),
        day_count=2,
        max_cluster_radius_km=2.0,
    )

    assert len(result.day_plans) == 2
    total_assigned = sum(len(plan.candidates) for plan in result.day_plans)
    assert total_assigned == 9
    assert len(result.day_plans[0].cluster_ids) + len(result.day_plans[1].cluster_ids) == 3


def test_group_candidates_for_trip_splits_oversized_single_cluster_across_days() -> None:
    result = group_candidates_for_trip(
        paris_dense_center_candidates(),
        day_count=2,
        max_cluster_radius_km=2.5,
        target_day_minutes=450,
    )

    assert len(result.clusters) == 1
    assert len(result.day_plans) == 2
    assert len(result.day_plans[0].candidates) > 0
    assert len(result.day_plans[1].candidates) > 0

    all_ids = [item.poi_id for plan in result.day_plans for item in plan.candidates]
    assert len(all_ids) == len(paris_dense_center_candidates())
    assert len(set(all_ids)) == len(all_ids)


def test_group_candidates_for_trip_leaves_days_free_for_sparse_candidates() -> None:
    result = group_candidates_for_trip(
        sparse_bled_candidates(),
        day_count=3,
        max_cluster_radius_km=2.0,
    )

    assert len(result.day_plans) == 3
    assert len(result.day_plans[0].candidates) == 2
    assert result.day_plans[1].candidates == []
    assert result.day_plans[1].estimated_total_minutes == 0
    assert result.day_plans[2].candidates == []
    assert result.day_plans[2].estimated_total_minutes == 0


def test_group_candidates_for_trip_is_deterministic_regardless_of_input_order() -> None:
    original = bucharest_multi_cluster_candidates()
    reversed_input = list(reversed(original))

    res_a = group_candidates_for_trip(original, day_count=3)
    res_b = group_candidates_for_trip(reversed_input, day_count=3)

    assert res_a.model_dump() == res_b.model_dump()


@pytest.mark.parametrize("invalid_days", [0, -1, 8])
def test_group_candidates_for_trip_rejects_invalid_day_count(invalid_days: int) -> None:
    with pytest.raises(ValueError, match="day_count"):
        group_candidates_for_trip(sparse_bled_candidates(), day_count=invalid_days)


def test_group_candidates_for_trip_handles_empty_candidate_list() -> None:
    result = group_candidates_for_trip([], day_count=2)

    assert result.prioritized_candidates == []
    assert result.clusters == []
    assert len(result.day_plans) == 2
    assert all(
        plan.candidates == [] and plan.estimated_total_minutes == 0
        for plan in result.day_plans
    )
