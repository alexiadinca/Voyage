"""Unit tests for pure WMO mapping, weather scoring, flagging, and indoor swaps."""

from __future__ import annotations

from datetime import date, time
from uuid import UUID

from app.schemas.profile import InterestScores
from app.schemas.trip_save import SavedItineraryItemResponse
from app.services.weather.scoring import (
    HourlyWeatherPoint,
    IndoorPoiCandidate,
    MonthlyClimateData,
    aggregate_hourly_window,
    assess_itinerary_item,
    band_score,
    build_day_slots,
    build_preview_summary_and_highlights,
    build_trip_advisories,
    compute_day_score,
    compute_historical_day_score,
    effective_rain_threshold,
    rank_indoor_alternatives,
    suits_climate_preference,
    temperature_comfort_score,
)
from app.services.weather.wmo import is_liquid_rain_wmo, map_wmo_code


def _sample_item(
    *,
    indoor_outdoor: str = "outdoor",
    category: str = "park",
    start_t: time = time(14, 0),
    end_t: time = time(16, 0),
) -> SavedItineraryItemResponse:
    return SavedItineraryItemResponse(
        id=UUID("11111111-1111-4111-8111-111111111111"),
        poi_id=UUID("22222222-2222-4222-8222-222222222222"),
        name="Jardin du Luxembourg",
        category=category,
        latitude=48.8462,
        longitude=2.3372,
        scheduled_date=date(2026, 12, 13),
        time_slot="afternoon",
        start_time=start_t,
        end_time=end_t,
        duration_minutes=120,
        position=1,
        opening_hours=None,
        opening_hours_status="unknown",
        opening_hours_warning=None,
        admission_cost_eur=0.0,
        admission_fee_status="free",
        indoor_outdoor=indoor_outdoor,
        website=None,
        notes=None,
    )


def _hourly_day(
    *,
    precip_by_hour: dict[int, tuple[int, float, int]] | None = None,
    temp: float = 18.0,
    wind: float = 10.0,
    uv: float = 3.0,
) -> list[HourlyWeatherPoint]:
    mapping = precip_by_hour or {}
    points: list[HourlyWeatherPoint] = []
    for hour in range(24):
        prob, mm, wmo = mapping.get(hour, (10, 0.0, 1))
        points.append(
            HourlyWeatherPoint(
                local_date=date(2026, 12, 13),
                local_hour=hour,
                temperature_2m=temp,
                apparent_temperature=temp,
                precipitation_probability=prob,
                precipitation=mm,
                weather_code=wmo,
                wind_speed_10m=wind,
                uv_index=uv,
                cloud_cover=25.0,
            ),
        )
    return points


def test_wmo_mapping_and_severity_ordering():
    assert map_wmo_code(0).condition == "clear"
    assert map_wmo_code(0).severity == 0
    assert map_wmo_code(2).condition == "partly_cloudy"
    assert map_wmo_code(45).condition == "fog"
    assert map_wmo_code(45).severity == 1
    assert map_wmo_code(61).condition == "rain"
    assert map_wmo_code(61).severity == 2
    assert map_wmo_code(65).condition == "heavy_rain"
    assert map_wmo_code(65).severity == 3
    assert map_wmo_code(73).condition == "snow"
    assert map_wmo_code(95).condition == "thunderstorm"
    assert map_wmo_code(95).severity == 3
    assert is_liquid_rain_wmo(63) is True
    assert is_liquid_rain_wmo(73) is False


def test_band_score_and_hourly_window_uses_max_precip_prob():
    assert band_score(20.0, 14.0, 24.0, 10.0) == 1.0
    assert band_score(9.0, 14.0, 24.0, 10.0) == 0.5
    assert band_score(34.0, 14.0, 24.0, 10.0) == 0.0

    # Hour 14 has 10%, hour 15 has a 90% downpour -> window must keep max 90%, not average.
    points = _hourly_day(precip_by_hour={14: (10, 0.0, 1), 15: (90, 4.5, 65)})
    metrics = aggregate_hourly_window(points, 13, 17)
    assert metrics is not None
    assert metrics.precip_prob_max_pct == 90
    assert metrics.precip_mm == 4.5
    assert metrics.condition == "heavy_rain"

    slots = build_day_slots(points)
    assert slots is not None
    assert slots.morning is not None and slots.morning.precip_prob_max_pct == 10
    assert slots.afternoon is not None and slots.afternoon.precip_prob_max_pct == 90
    assert slots.evening is not None and slots.evening.precip_prob_max_pct == 10


def test_category_and_family_scoring_formulas():
    city_good = compute_day_score(
        primary_category="city_break_cultural",
        month=5,
        apparent_temp_c=20.0,
        precip_prob_max_pct=10,
        precip_mm=0.0,
        wind_max_kmh=12.0,
        cloud_cover_pct=15.0,
        weather_code=1,
        climate_preference="mild",
    )
    city_rainy = compute_day_score(
        primary_category="city_break_cultural",
        month=5,
        apparent_temp_c=20.0,
        precip_prob_max_pct=90,
        precip_mm=10.0,
        wind_max_kmh=40.0,
        cloud_cover_pct=95.0,
        weather_code=65,
        climate_preference="mild",
    )
    assert city_good >= 0.9
    assert city_rainy < 0.6

    beach_warm_sea = compute_day_score(
        primary_category="beach_seaside",
        month=7,
        apparent_temp_c=27.0,
        precip_prob_max_pct=5,
        precip_mm=0.0,
        wind_max_kmh=10.0,
        cloud_cover_pct=10.0,
        weather_code=0,
        sea_surface_temp_c=25.0,
        wave_height_max_m=0.5,
    )
    beach_rough_cold_sea = compute_day_score(
        primary_category="beach_seaside",
        month=7,
        apparent_temp_c=27.0,
        precip_prob_max_pct=5,
        precip_mm=0.0,
        wind_max_kmh=10.0,
        cloud_cover_pct=10.0,
        weather_code=0,
        sea_surface_temp_c=14.0,
        wave_height_max_m=2.5,
    )
    assert beach_warm_sea > beach_rough_cold_sea

    ski_pow = compute_day_score(
        primary_category="mountain_ski",
        month=1,
        apparent_temp_c=-3.0,
        precip_prob_max_pct=30,
        precip_mm=0.0,
        wind_max_kmh=15.0,
        cloud_cover_pct=20.0,
        weather_code=73,
        snow_depth_cm=70.0,
        snowfall_sum_cm=12.0,
    )
    ski_liquid_rain = compute_day_score(
        primary_category="mountain_ski",
        month=1,
        apparent_temp_c=4.0,
        precip_prob_max_pct=85,
        precip_mm=8.0,
        wind_max_kmh=35.0,
        cloud_cover_pct=100.0,
        weather_code=63,
        snow_depth_cm=10.0,
        snowfall_sum_cm=0.0,
    )
    assert ski_pow > 0.8
    assert ski_liquid_rain < 0.4

    # Summer hiking mountain_ski uses dryness, not snowpack.
    ski_summer = compute_day_score(
        primary_category="mountain_ski",
        month=7,
        apparent_temp_c=18.0,
        precip_prob_max_pct=10,
        precip_mm=0.0,
        wind_max_kmh=12.0,
        cloud_cover_pct=15.0,
        weather_code=1,
    )
    assert ski_summer >= 0.9

    # Family/children modifier tightens heat tolerance & falloff.
    adult_hot = temperature_comfort_score(
        25.5,
        climate_preference="mild",
        primary_category="city_break_cultural",
        children_count=0,
    )
    kids_hot = temperature_comfort_score(
        25.5,
        climate_preference="mild",
        primary_category="city_break_cultural",
        children_count=2,
    )
    assert kids_hot < adult_hot

    assert effective_rain_threshold("solo", 0) == 60
    assert effective_rain_threshold("family", 0) == 45
    assert effective_rain_threshold("couple", 1) == 45
    assert suits_climate_preference("mild", 0.80) is True
    assert suits_climate_preference("no_preference", 0.95) is False

    hist = compute_historical_day_score(
        climate=MonthlyClimateData(
            month=5,
            avg_temp_c=18.0,
            avg_precipitation_mm=45.0,
            rainy_days=5.0,
            precipitation_indicators={},
        ),
        primary_category="city_break_cultural",
        climate_preference="mild",
    )
    assert hist > 0.8


def test_activity_flagging_and_indoor_swap_ranking():
    # 50% rain: does not flag solo (60%), does flag family/kids (45%).
    points_50 = _hourly_day(precip_by_hour={14: (50, 0.8, 61), 15: (40, 0.4, 61)})
    outdoor_item = _sample_item(indoor_outdoor="outdoor", category="park")

    solo_eval = assess_itinerary_item(
        item=outdoor_item,
        day_hourly_points=points_50,
        day_source="forecast",
        rain_threshold_pct=60,
        children_count=0,
    )
    assert solo_eval.is_flagged is False
    assert solo_eval.risk_level == "moderate"

    family_eval = assess_itinerary_item(
        item=outdoor_item,
        day_hourly_points=points_50,
        day_source="forecast",
        rain_threshold_pct=45,
        children_count=2,
    )
    assert family_eval.is_flagged is True
    assert family_eval.risk_level == "high"

    # Indoor item is not flagged during rain, only gets travel-safety moderate note on thunderstorm.
    indoor_item = _sample_item(indoor_outdoor="indoor", category="museum")
    indoor_rain = assess_itinerary_item(
        item=indoor_item,
        day_hourly_points=_hourly_day(precip_by_hour={14: (90, 5.0, 65)}),
        day_source="forecast",
        rain_threshold_pct=45,
        children_count=2,
    )
    assert indoor_rain.is_flagged is False
    assert indoor_rain.risk_level == "low"

    indoor_storm = assess_itinerary_item(
        item=indoor_item,
        day_hourly_points=_hourly_day(precip_by_hour={14: (90, 8.0, 95)}),
        day_source="forecast",
        rain_threshold_pct=60,
        children_count=0,
    )
    assert indoor_storm.is_flagged is False
    assert indoor_storm.risk_level == "moderate"

    # Mixed item flags on high precip >= threshold + 15.
    mixed_item = _sample_item(indoor_outdoor="mixed", category="landmark")
    mixed_eval = assess_itinerary_item(
        item=mixed_item,
        day_hourly_points=_hourly_day(precip_by_hour={14: (78, 1.5, 63)}),
        day_source="forecast",
        rain_threshold_pct=60,
        children_count=0,
    )
    assert mixed_eval.is_flagged is True

    # Unknown category="park" follows strict outdoor rules.
    unknown_park = _sample_item(indoor_outdoor="unknown", category="park")
    unknown_eval = assess_itinerary_item(
        item=unknown_park,
        day_hourly_points=_hourly_day(precip_by_hour={14: (65, 1.0, 61)}),
        day_source="forecast",
        rain_threshold_pct=60,
        children_count=0,
    )
    assert unknown_eval.is_flagged is True

    # Indoor alternative ranking: excludes over-budget paid POI, picks closest high-culture indoor.
    candidates = [
        IndoorPoiCandidate(
            id=UUID("33333333-3333-4333-8333-333333333331"),
            name="Near Free Museum",
            category="museum",
            interest_tags=("culture",),
            latitude=48.8470,
            longitude=2.3380,
            visit_duration_minutes=90,
            admission_cost_eur=0.0,
            indoor_outdoor="indoor",
            popularity_score=0.9,
        ),
        IndoorPoiCandidate(
            id=UUID("33333333-3333-4333-8333-333333333332"),
            name="Far Cafe",
            category="cafe",
            interest_tags=("gastronomy",),
            latitude=48.8900,
            longitude=2.3900,
            visit_duration_minutes=60,
            admission_cost_eur=10.0,
            indoor_outdoor="indoor",
            popularity_score=0.6,
        ),
        IndoorPoiCandidate(
            id=UUID("33333333-3333-4333-8333-333333333333"),
            name="Expensive Gallery",
            category="museum",
            interest_tags=("culture",),
            latitude=48.8465,
            longitude=2.3375,
            visit_duration_minutes=90,
            admission_cost_eur=80.0,
            indoor_outdoor="indoor",
            popularity_score=0.95,
        ),
    ]
    scores = InterestScores(
        culture=0.9,
        nature=0.5,
        adventure=0.4,
        relaxation=0.5,
        gastronomy=0.5,
        nightlife=0.2,
        beach=0.2,
        winter_sports=0.1,
    )
    ranked = rank_indoor_alternatives(
        flagged_item=outdoor_item,
        candidates=candidates,
        interest_scores=scores,
        remaining_budget_eur=25.0,
        limit=3,
    )
    assert [alt.name for alt in ranked] == ["Near Free Museum", "Far Cafe"]
    assert "culture interest" in ranked[0].reason


def test_advisories_and_preview_summaries():
    summary, highlights = build_preview_summary_and_highlights(
        coverage="historical",
        start_date=date(2027, 5, 10),
        end_date=date(2027, 5, 14),
        avg_temp_c=18.2,
        temp_min_c=None,
        temp_max_c=None,
        rainy_days_count=None,
        typical_rainy_days_per_month=5.0,
        precip_prob_max_pct=None,
        primary_category="city_break_cultural",
        marine=None,
        snow=None,
        children_count=0,
    )
    assert "Usual weather: around 18°C" in summary
    assert "16 days before departure" in summary
    assert highlights == []

    advisories = build_trip_advisories(
        days=[],
        item_assessments=[
            assess_itinerary_item(
                item=_sample_item(),
                day_hourly_points=_hourly_day(precip_by_hour={14: (80, 4.0, 63)}),
                day_source="forecast",
                rain_threshold_pct=45,
                children_count=2,
            ),
        ],
        primary_category="city_break_cultural",
        children_count=2,
        travel_group="family",
        coverage="partial_forecast",
    )
    codes = [a.code for a in advisories]
    assert "family_rain_alert" in codes
    assert "historical_notice" in codes
