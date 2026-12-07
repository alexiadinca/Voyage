"""WMO weather interpretation code mapping for Open-Meteo and fallback providers."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.weather import WeatherCondition


@dataclass(frozen=True)
class WmoInfo:
    """Normalized weather condition, severity tier (0..3), and user-facing label."""

    condition: WeatherCondition
    severity: int
    label: str


_WMO_TABLE: dict[int, WmoInfo] = {
    0: WmoInfo("clear", 0, "Clear sky"),
    1: WmoInfo("partly_cloudy", 0, "Mainly clear"),
    2: WmoInfo("partly_cloudy", 0, "Partly cloudy"),
    3: WmoInfo("cloudy", 0, "Overcast"),
    45: WmoInfo("fog", 1, "Fog"),
    48: WmoInfo("fog", 1, "Depositing rime fog"),
    51: WmoInfo("drizzle", 1, "Light drizzle"),
    53: WmoInfo("drizzle", 1, "Moderate drizzle"),
    55: WmoInfo("drizzle", 2, "Dense drizzle"),
    56: WmoInfo("drizzle", 2, "Light freezing drizzle"),
    57: WmoInfo("drizzle", 2, "Dense freezing drizzle"),
    61: WmoInfo("rain", 2, "Light rain expected"),
    63: WmoInfo("rain", 2, "Moderate rain"),
    65: WmoInfo("heavy_rain", 3, "Heavy rain"),
    66: WmoInfo("heavy_rain", 3, "Light freezing rain"),
    67: WmoInfo("heavy_rain", 3, "Heavy freezing rain"),
    71: WmoInfo("snow", 2, "Light snow"),
    73: WmoInfo("snow", 2, "Moderate snow"),
    75: WmoInfo("snow", 2, "Heavy snow"),
    77: WmoInfo("snow", 2, "Snow grains"),
    80: WmoInfo("rain", 2, "Light rain showers"),
    81: WmoInfo("rain", 2, "Moderate rain showers"),
    82: WmoInfo("heavy_rain", 3, "Violent rain showers"),
    85: WmoInfo("snow", 2, "Light snow showers"),
    86: WmoInfo("snow", 2, "Heavy snow showers"),
    95: WmoInfo("thunderstorm", 3, "Thunderstorm"),
    96: WmoInfo("thunderstorm", 3, "Thunderstorm with slight hail"),
    99: WmoInfo("thunderstorm", 3, "Thunderstorm with heavy hail"),
}

_LIQUID_RAIN_CODES: frozenset[int] = frozenset({61, 63, 65, 66, 67, 80, 81, 82})
_SEVERE_RAIN_OR_STORM_CODES: frozenset[int] = frozenset({65, 66, 67, 82, 95, 96, 99})
_THUNDERSTORM_CODES: frozenset[int] = frozenset({95, 96, 99})


def map_wmo_code(code: int | None) -> WmoInfo:
    """Map an Open-Meteo WMO code to a normalized condition, severity, and label."""
    if code is None:
        return WmoInfo("cloudy", 0, "Cloudy")
    return _WMO_TABLE.get(code, WmoInfo("cloudy", 0, "Cloudy"))


def is_liquid_rain_wmo(code: int | None) -> bool:
    """Return True if the WMO code represents liquid rain (used for winter ski penalties)."""
    return code in _LIQUID_RAIN_CODES


def is_severe_rain_or_storm_wmo(code: int | None) -> bool:
    """Return True if the WMO code represents heavy/freezing rain or a thunderstorm."""
    return code in _SEVERE_RAIN_OR_STORM_CODES


def is_thunderstorm_wmo(code: int | None) -> bool:
    """Return True if the WMO code represents a thunderstorm."""
    return code in _THUNDERSTORM_CODES
