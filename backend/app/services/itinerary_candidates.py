"""Deterministic POI candidate prioritization and geographic grouping (VOY-79)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from app.schemas.itinerary import (
    CandidateGroupingResult,
    DayCandidatePlan,
    GeographicCluster,
    ItineraryCandidate,
)

MIN_TRIP_DAYS = 1
MAX_TRIP_DAYS = 7
DEFAULT_CLUSTER_RADIUS_KM = 2.0
DEFAULT_TARGET_DAY_MINUTES = 480


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2.0 * earth_radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def priority_rank(candidate: ItineraryCandidate) -> int:
    """Return numeric priority rank (0=pinned, 1=selected, 2=ranked alternative)."""
    if candidate.pinned:
        return 0
    if candidate.selected_by_user:
        return 1
    return 2


def prioritize_candidates(
    candidates: Sequence[ItineraryCandidate],
) -> list[ItineraryCandidate]:
    """Sort candidates deterministically: pins first, then user selections, then score."""
    return sorted(
        candidates,
        key=lambda item: (
            priority_rank(item),
            -item.recommendation_score,
            item.name.lower(),
            item.poi_id,
        ),
    )


def order_candidates_by_priority_and_proximity(
    candidates: Sequence[ItineraryCandidate],
) -> list[ItineraryCandidate]:
    """Order candidates by priority tier, using nearest-neighbor chaining within each tier."""
    ordered: list[ItineraryCandidate] = []
    anchor: ItineraryCandidate | None = None

    for tier in (0, 1, 2):
        remaining = [
            item for item in prioritize_candidates(candidates) if priority_rank(item) == tier
        ]
        while remaining:
            if anchor is None:
                next_item = remaining.pop(0)
            else:
                best_idx = min(
                    range(len(remaining)),
                    key=lambda idx: (
                        round(
                            haversine_km(
                                anchor.latitude,
                                anchor.longitude,
                                remaining[idx].latitude,
                                remaining[idx].longitude,
                            ),
                            6,
                        ),
                        -remaining[idx].recommendation_score,
                        remaining[idx].name.lower(),
                        remaining[idx].poi_id,
                    ),
                )
                next_item = remaining.pop(best_idx)
            ordered.append(next_item)
            anchor = next_item

    return ordered


def cluster_nearby_candidates(
    candidates: Sequence[ItineraryCandidate],
    *,
    max_radius_km: float = DEFAULT_CLUSTER_RADIUS_KM,
) -> list[GeographicCluster]:
    """Group prioritized candidates into deterministic geographic clusters."""
    if max_radius_km <= 0:
        raise ValueError("max_radius_km must be positive.")

    prioritized = prioritize_candidates(candidates)
    if not prioritized:
        return []

    raw_clusters: list[list[ItineraryCandidate]] = []
    for candidate in prioritized:
        best_cluster_idx: int | None = None
        best_distance = math.inf

        for idx, members in enumerate(raw_clusters):
            c_lat = sum(m.latitude for m in members) / len(members)
            c_lon = sum(m.longitude for m in members) / len(members)
            dist = haversine_km(candidate.latitude, candidate.longitude, c_lat, c_lon)
            if dist <= max_radius_km and dist < best_distance:
                best_distance = dist
                best_cluster_idx = idx

        if best_cluster_idx is None:
            raw_clusters.append([candidate])
        else:
            raw_clusters[best_cluster_idx].append(candidate)

    interim: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for members in raw_clusters:
        ordered_members = order_candidates_by_priority_and_proximity(members)
        c_lat = sum(m.latitude for m in ordered_members) / len(ordered_members)
        c_lon = sum(m.longitude for m in ordered_members) / len(ordered_members)
        pinned_count = sum(1 for m in ordered_members if m.pinned)
        selected_count = sum(
            1 for m in ordered_members if not m.pinned and m.selected_by_user
        )
        max_score = max(m.recommendation_score for m in ordered_members)
        total_duration = sum(m.visit_duration_minutes for m in ordered_members)

        sort_key = (
            -pinned_count,
            -selected_count,
            -max_score,
            round(c_lat, 5),
            round(c_lon, 5),
        )
        interim.append(
            (
                sort_key,
                {
                    "centroid_latitude": round(c_lat, 6),
                    "centroid_longitude": round(c_lon, 6),
                    "candidates": ordered_members,
                    "pinned_count": pinned_count,
                    "selected_count": selected_count,
                    "total_duration_minutes": total_duration,
                },
            )
        )

    interim.sort(key=lambda pair: pair[0])
    return [
        GeographicCluster(cluster_id=idx, **payload)
        for idx, (_, payload) in enumerate(interim)
    ]


def _bucket_duration(bucket: dict[str, Any]) -> int:
    return sum(item.visit_duration_minutes for item in bucket["items"])


def _bucket_centroid(bucket: dict[str, Any]) -> tuple[float, float]:
    items = bucket["items"]
    return (
        sum(item.latitude for item in items) / len(items),
        sum(item.longitude for item in items) / len(items),
    )


def group_candidates_for_trip(
    candidates: Sequence[ItineraryCandidate],
    *,
    day_count: int,
    max_cluster_radius_km: float = DEFAULT_CLUSTER_RADIUS_KM,
    target_day_minutes: int = DEFAULT_TARGET_DAY_MINUTES,
) -> CandidateGroupingResult:
    """Group prioritized, nearby candidates across trip days."""
    if not (MIN_TRIP_DAYS <= day_count <= MAX_TRIP_DAYS):
        raise ValueError(
            f"day_count must be between {MIN_TRIP_DAYS} and {MAX_TRIP_DAYS} (got {day_count})."
        )
    if target_day_minutes <= 0:
        raise ValueError("target_day_minutes must be positive.")

    prioritized = prioritize_candidates(candidates)
    clusters = cluster_nearby_candidates(
        prioritized,
        max_radius_km=max_cluster_radius_km,
    )

    buckets: list[dict[str, Any]] = [
        {"cluster_ids": [], "items": []} for _ in range(day_count)
    ]

    if len(clusters) > day_count:
        for idx in range(day_count):
            cluster = clusters[idx]
            buckets[idx]["cluster_ids"].append(cluster.cluster_id)
            buckets[idx]["items"].extend(cluster.candidates)

        for cluster in clusters[day_count:]:
            best_day_idx = min(
                range(day_count),
                key=lambda d_idx: (
                    round(
                        haversine_km(
                            cluster.centroid_latitude,
                            cluster.centroid_longitude,
                            *_bucket_centroid(buckets[d_idx]),
                        ),
                        6,
                    ),
                    _bucket_duration(buckets[d_idx]),
                    d_idx,
                ),
            )
            buckets[best_day_idx]["cluster_ids"].append(cluster.cluster_id)
            buckets[best_day_idx]["items"].extend(cluster.candidates)
    else:
        for idx, cluster in enumerate(clusters):
            buckets[idx]["cluster_ids"].append(cluster.cluster_id)
            buckets[idx]["items"].extend(cluster.candidates)

        while True:
            empty_indices = [i for i, b in enumerate(buckets) if not b["items"]]
            if not empty_indices:
                break

            overloaded_indices = [
                i
                for i, b in enumerate(buckets)
                if len(b["items"]) >= 2 and _bucket_duration(b) > target_day_minutes
            ]
            if not overloaded_indices:
                break

            src_idx = max(overloaded_indices, key=lambda i: (_bucket_duration(buckets[i]), -i))
            dst_idx = empty_indices[0]
            ordered = order_candidates_by_priority_and_proximity(buckets[src_idx]["items"])

            kept: list[ItineraryCandidate] = []
            overflow: list[ItineraryCandidate] = []
            kept_minutes = 0
            for item in ordered:
                if not kept or kept_minutes + item.visit_duration_minutes <= target_day_minutes:
                    kept.append(item)
                    kept_minutes += item.visit_duration_minutes
                else:
                    overflow.append(item)

            if not overflow:
                break

            buckets[src_idx]["items"] = kept
            buckets[dst_idx]["items"] = overflow
            buckets[dst_idx]["cluster_ids"] = list(buckets[src_idx]["cluster_ids"])

    day_plans: list[DayCandidatePlan] = []
    for day_offset, bucket in enumerate(buckets):
        ordered_items = order_candidates_by_priority_and_proximity(bucket["items"])
        day_plans.append(
            DayCandidatePlan(
                day_index=day_offset + 1,
                cluster_ids=bucket["cluster_ids"],
                candidates=ordered_items,
                pinned_count=sum(1 for item in ordered_items if item.pinned),
                selected_count=sum(
                    1 for item in ordered_items if not item.pinned and item.selected_by_user
                ),
                estimated_total_minutes=sum(
                    item.visit_duration_minutes for item in ordered_items
                ),
            )
        )

    return CandidateGroupingResult(
        day_count=day_count,
        prioritized_candidates=prioritized,
        clusters=clusters,
        day_plans=day_plans,
    )
