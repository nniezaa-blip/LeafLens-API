"""Growth Health Score computation service.

Weighted composite: soil moisture (50%), humidity (30%), temperature (20%).
Stepped scoring bands aligned with tropical indoor plant thresholds.
"""

from enum import StrEnum


class GHSStatus(StrEnum):
    EXCELLENT = "Excellent"
    GOOD = "Good"
    MODERATE = "Moderate"
    POOR = "Poor"
    CRITICAL = "Critical"


_TEMP_BANDS: tuple[tuple[float, bool, float], ...] = (
    (10.0, False, 0.0),
    (15.0, False, 30.0),
    (20.0, False, 70.0),
    (30.0, True, 100.0),
    (35.0, True, 70.0),
    (40.0, True, 30.0),
)

_HUMIDITY_BANDS: tuple[tuple[float, bool, float], ...] = (
    (30.0, False, 0.0),
    (40.0, False, 30.0),
    (50.0, False, 60.0),
    (60.0, False, 80.0),
    (70.0, True, 100.0),
    (80.0, True, 80.0),
    (90.0, True, 50.0),
)

_SOIL_BANDS: tuple[tuple[float, bool, float], ...] = (
    (10.0, False, 0.0),
    (20.0, False, 30.0),
    (30.0, False, 70.0),
    (60.0, True, 100.0),
    (75.0, True, 80.0),
    (90.0, True, 40.0),
)


def _band_score(
    value: float,
    bands: tuple[tuple[float, bool, float], ...],
    default: float,
) -> float:
    for limit, inclusive, score in bands:
        if value <= limit if inclusive else value < limit:
            return score
    return default


def temperature_score(temp: float) -> float:
    """Score temperature (°C) against tropical houseplant stepped bands."""
    return _band_score(temp, _TEMP_BANDS, 0.0)


def humidity_score(hum: float) -> float:
    """Score relative humidity (% RH) against tropical houseplant stepped bands."""
    return _band_score(hum, _HUMIDITY_BANDS, 20.0)


def soil_score(soil: float) -> float:
    """Score soil moisture (%) against tropical houseplant stepped bands."""
    return _band_score(soil, _SOIL_BANDS, 10.0)


def compute_health_score(
    soil_moisture: float | None = None,
    temperature: float | None = None,
    humidity: float | None = None,
    species: str = "default",
) -> tuple[float, GHSStatus, dict[str, float]]:
    """Compute weighted Growth Health Score.

    Returns (score, status, component_scores).
    """
    _ = species
    components: dict[str, float] = {
        "soil_moisture": 50.0 if soil_moisture is None else soil_score(soil_moisture),
        "humidity": 50.0 if humidity is None else humidity_score(humidity),
        "temperature": 50.0 if temperature is None else temperature_score(temperature),
    }
    weights: dict[str, float] = {
        "soil_moisture": 0.50,
        "humidity": 0.30,
        "temperature": 0.20,
    }

    score = sum(components[k] * weights[k] for k in weights)

    if score >= 90:
        status = GHSStatus.EXCELLENT
    elif score >= 75:
        status = GHSStatus.GOOD
    elif score >= 50:
        status = GHSStatus.MODERATE
    elif score >= 25:
        status = GHSStatus.POOR
    else:
        status = GHSStatus.CRITICAL

    return round(score, 1), status, components
