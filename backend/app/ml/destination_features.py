"""Shared feature engineering for Model 1 (destination compatibility ranking).

Both offline training (``ml/training/``) and online FastAPI inference import from this module so
training and serving compute identical features with zero train/serve skew.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

FEATURE_SCHEMA_VERSION = 1

INTEREST_KEYS: tuple[str, ...] = (
    "culture",
    "nature",
    "adventure",
    "relaxation",
    "gastronomy",
    "nightlife",
    "beach",
    "winter_sports",
)

INTEREST_LABELS: Mapping[str, str] = {
    "culture": "culture & history",
    "nature": "nature & scenery",
    "adventure": "outdoor adventure",
    "relaxation": "relaxation",
    "gastronomy": "local food & gastronomy",
    "nightlife": "nightlife",
    "beach": "beach & seaside",
    "winter_sports": "winter sports",
}

FEATURE_COLUMNS: tuple[str, ...] = (
    *(f"align_{key}" for key in INTEREST_KEYS),
    "interest_cosine",
    "interest_l1_dist",
    "climate_mismatch",
    "crowd_abs_diff",
    "cost_over_comfort",
    "cost_abs_diff",
)

# Comfort temperature bands (°C) aligned with frontend/src/features/plan/trip-fit.ts.
CLIMATE_COMFORT_RANGES: Mapping[str, tuple[float, float]] = {
    "cold": (-15.0, 6.0),
    "cool": (6.0, 16.0),
    "mild": (14.0, 24.0),
    "warm": (22.0, 34.0),
}

# Target crowding index corresponding to each questionnaire crowd_tolerance level.
CROWD_TARGET_INDEX: Mapping[str, float] = {
    "low": 0.45,
    "medium": 0.75,
    "high": 0.95,
}

# Reference indicative daily cost (EUR/person) per accommodation comfort preference.
COMFORT_TARGET_DAILY_COST_EUR: Mapping[str, float] = {
    "economy": 130.0,
    "standard": 195.0,
    "premium": 265.0,
}

REQUIRED_EXAMPLE_COLUMNS: tuple[str, ...] = (
    *(f"user_{key}_score" for key in INTEREST_KEYS),
    *(f"dest_{key}_score" for key in INTEREST_KEYS),
    "user_climate_preference",
    "user_comfort_preference",
    "user_crowd_tolerance",
    "dest_crowding_index",
    "dest_indicative_daily_cost_eur",
    "dest_year_avg_temp_c",
)


@dataclass(frozen=True)
class TravelerFeatureInput:
    """Normalized traveler profile attributes consumed by Model 1."""

    culture: float
    nature: float
    adventure: float
    relaxation: float
    gastronomy: float
    nightlife: float
    beach: float
    winter_sports: float
    climate_preference: str
    comfort_preference: str
    crowd_tolerance: str
    travel_pace: str = "balanced"

    def interest_vector(self) -> tuple[float, ...]:
        return tuple(float(getattr(self, key)) for key in INTEREST_KEYS)


@dataclass(frozen=True)
class DestinationFeatureInput:
    """Destination catalog attributes + optional trip-date temperature for inference."""

    destination_id: str
    slug: str
    culture: float
    nature: float
    adventure: float
    relaxation: float
    gastronomy: float
    nightlife: float
    beach: float
    winter_sports: float
    crowding_index: float
    indicative_daily_cost_eur: float
    year_avg_temp_c: float
    trip_avg_temp_c: float | None = None
    trip_avg_rainy_days: float | None = None

    def interest_vector(self) -> tuple[float, ...]:
        return tuple(float(getattr(self, key)) for key in INTEREST_KEYS)


@dataclass(frozen=True)
class TripClimateSummary:
    """Day-weighted historical climate over an inclusive trip date range."""

    months: tuple[int, ...]
    avg_temp_c: float
    rainy_days: float


def compute_trip_climate(
    monthly_climate: Mapping[int, tuple[float, float]],
    start_date: date,
    end_date: date,
) -> TripClimateSummary | None:
    """Compute day-weighted average temperature and rainy days over ``[start_date, end_date]``.

    ``monthly_climate`` maps calendar month ``1..12`` to ``(avg_temp_c, rainy_days)``.
    Returns ``None`` if the date range is invalid or any needed month is missing.
    """
    if end_date < start_date or not monthly_climate:
        return None

    total_days = (end_date - start_date).days + 1
    months_seen: list[int] = []
    temp_sum = 0.0
    rain_sum = 0.0

    for offset in range(total_days):
        month = (start_date + timedelta(days=offset)).month
        record = monthly_climate.get(month)
        if record is None:
            return None
        if month not in months_seen:
            months_seen.append(month)
        temp_sum += float(record[0])
        rain_sum += float(record[1])

    return TripClimateSummary(
        months=tuple(months_seen),
        avg_temp_c=round(temp_sum / total_days, 4),
        rainy_days=round(rain_sum / total_days, 4),
    )


def climate_mismatch_value(temp_c: float, climate_preference: str) -> float:
    """Distance outside the preferred temperature range in units of 10°C (0 inside band)."""
    bounds = CLIMATE_COMFORT_RANGES.get(climate_preference)
    if bounds is None:
        return 0.0
    low, high = bounds
    if temp_c < low:
        return (low - temp_c) / 10.0
    if temp_c > high:
        return (temp_c - high) / 10.0
    return 0.0


def build_feature_frame_from_examples(frame: pd.DataFrame) -> pd.DataFrame:
    """Transform a raw training/evaluation DataFrame into the canonical ``FEATURE_COLUMNS``."""
    missing = [col for col in REQUIRED_EXAMPLE_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns for destination features: {missing}")

    if frame.empty:
        return pd.DataFrame(columns=list(FEATURE_COLUMNS), dtype=float)

    u_cols = [f"user_{key}_score" for key in INTEREST_KEYS]
    d_cols = [f"dest_{key}_score" for key in INTEREST_KEYS]
    u_mat = frame[u_cols].apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)
    d_mat = frame[d_cols].apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)

    data: dict[str, np.ndarray] = {}
    for idx, key in enumerate(INTEREST_KEYS):
        data[f"align_{key}"] = u_mat[:, idx] * d_mat[:, idx]

    dot = (u_mat * d_mat).sum(axis=1)
    u_norm = np.linalg.norm(u_mat, axis=1)
    d_norm = np.linalg.norm(d_mat, axis=1)
    denom = u_norm * d_norm
    data["interest_cosine"] = np.divide(
        dot, denom, out=np.zeros_like(dot, dtype=float), where=denom > 0.0
    )
    data["interest_l1_dist"] = np.abs(u_mat - d_mat).mean(axis=1)

    year_temp = pd.to_numeric(frame["dest_year_avg_temp_c"], errors="raise")
    if "season_avg_temp_c" in frame.columns:
        season_temp = pd.to_numeric(frame["season_avg_temp_c"], errors="coerce")
        effective_temp = season_temp.fillna(year_temp).to_numpy(dtype=float)
    else:
        effective_temp = year_temp.to_numpy(dtype=float)

    climate_prefs = frame["user_climate_preference"].astype(str).to_numpy()
    data["climate_mismatch"] = np.array(
        [
            climate_mismatch_value(float(temp), str(pref))
            for temp, pref in zip(effective_temp, climate_prefs, strict=True)
        ],
        dtype=float,
    )

    u_crowd = (
        frame["user_crowd_tolerance"]
        .astype(str)
        .map(CROWD_TARGET_INDEX)
        .fillna(CROWD_TARGET_INDEX["medium"])
        .to_numpy(dtype=float)
    )
    d_crowd = pd.to_numeric(frame["dest_crowding_index"], errors="raise").to_numpy(dtype=float)
    data["crowd_abs_diff"] = np.abs(d_crowd - u_crowd)

    d_cost = pd.to_numeric(frame["dest_indicative_daily_cost_eur"], errors="raise").to_numpy(
        dtype=float
    )
    u_cost = (
        frame["user_comfort_preference"]
        .astype(str)
        .map(COMFORT_TARGET_DAILY_COST_EUR)
        .fillna(COMFORT_TARGET_DAILY_COST_EUR["standard"])
        .to_numpy(dtype=float)
    )
    data["cost_over_comfort"] = np.maximum(0.0, d_cost - u_cost) / 100.0
    data["cost_abs_diff"] = np.abs(d_cost - u_cost) / 100.0

    return pd.DataFrame(data, index=frame.index, columns=list(FEATURE_COLUMNS))


def build_feature_frame_for_inference(
    traveler: TravelerFeatureInput,
    destinations: Sequence[DestinationFeatureInput],
) -> pd.DataFrame:
    """Build the exact same ``FEATURE_COLUMNS`` matrix for runtime batch scoring."""
    if not destinations:
        return pd.DataFrame(columns=list(FEATURE_COLUMNS), dtype=float)

    rows: list[dict[str, object]] = []
    for dest in destinations:
        row: dict[str, object] = {
            "user_climate_preference": traveler.climate_preference,
            "user_comfort_preference": traveler.comfort_preference,
            "user_crowd_tolerance": traveler.crowd_tolerance,
            "dest_crowding_index": dest.crowding_index,
            "dest_indicative_daily_cost_eur": dest.indicative_daily_cost_eur,
            "dest_year_avg_temp_c": dest.year_avg_temp_c,
            "season_avg_temp_c": dest.trip_avg_temp_c,
        }
        for key in INTEREST_KEYS:
            row[f"user_{key}_score"] = getattr(traveler, key)
            row[f"dest_{key}_score"] = getattr(dest, key)
        rows.append(row)

    return build_feature_frame_from_examples(pd.DataFrame(rows))


def build_recommendation_reasons(
    traveler: TravelerFeatureInput,
    destination: DestinationFeatureInput,
    *,
    budget_fit: str | None = None,
    max_reasons: int = 3,
) -> list[str]:
    """Generate concise, grounded explanation strings for one traveler–destination pair."""
    reasons: list[str] = []

    # 1. Top aligned interests (both traveler and destination care strongly).
    aligned = sorted(
        (
            (getattr(traveler, key) * getattr(destination, key), key)
            for key in INTEREST_KEYS
            if getattr(traveler, key) >= 0.5 and getattr(destination, key) >= 0.65
        ),
        reverse=True,
    )
    if len(aligned) >= 2:
        first_label = INTEREST_LABELS[aligned[0][1]]
        second_label = INTEREST_LABELS[aligned[1][1]]
        reasons.append(f"Strong match for {first_label} and {second_label}")
    elif len(aligned) == 1:
        reasons.append(f"Strong match for {INTEREST_LABELS[aligned[0][1]]}")

    # 2. Climate fit for the requested dates (or annual average when dates aren't supplied).
    effective_temp = (
        destination.trip_avg_temp_c
        if destination.trip_avg_temp_c is not None
        else destination.year_avg_temp_c
    )
    if traveler.climate_preference != "no_preference":
        mismatch = climate_mismatch_value(effective_temp, traveler.climate_preference)
        if mismatch <= 0.2:
            reasons.append(
                f"Matches your {traveler.climate_preference} climate preference "
                f"(~{round(effective_temp)}°C)"
            )

    # 3. Crowd fit for crowd-sensitive travelers.
    crowd_target = CROWD_TARGET_INDEX.get(traveler.crowd_tolerance, 0.75)
    if traveler.crowd_tolerance == "low" and destination.crowding_index <= 0.68:
        reasons.append("Lower tourist crowding fits your preference")
    elif abs(destination.crowding_index - crowd_target) <= 0.12 and len(reasons) < max_reasons:
        reasons.append("Crowd level fits your travel style")

    # 4. Separate budget signal (if evaluated by the caller).
    if budget_fit == "within":
        reasons.append("Within your indicative trip budget")
    elif budget_fit == "above" and len(reasons) < max_reasons:
        reasons.append("Indicative costs exceed your stated budget")

    if not reasons:
        reasons.append("Balanced fit across your overall travel profile")

    return reasons[:max_reasons]
