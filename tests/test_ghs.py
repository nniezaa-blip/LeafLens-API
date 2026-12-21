"""GHS computation unit tests."""

from app.services.ghs import GHSStatus, compute_health_score


def test_optimal_conditions() -> None:
    """Ideal readings produce Excellent score of 100."""
    score, status, components = compute_health_score(
        soil_moisture=45.0,
        temperature=26.0,
        humidity=65.0,
    )
    assert score == 100.0
    assert status == GHSStatus.EXCELLENT
    assert components == {
        "soil_moisture": 100.0,
        "humidity": 100.0,
        "temperature": 100.0,
    }


def test_worked_example_good() -> None:
    """Matches T=28, H=55, S=25 -> 100*0.2 + 80*0.3 + 70*0.5 = 79.0 (Good)."""
    score, status, components = compute_health_score(
        soil_moisture=25.0,
        temperature=28.0,
        humidity=55.0,
    )
    assert score == 79.0
    assert status == GHSStatus.GOOD
    assert components == {
        "soil_moisture": 70.0,
        "humidity": 80.0,
        "temperature": 100.0,
    }


def test_dry_soil_moderate() -> None:
    """Very dry soil (15%) drops overall score to Moderate."""
    score, status, _ = compute_health_score(
        soil_moisture=15.0,
        temperature=24.0,
        humidity=65.0,
    )
    assert score == 65.0
    assert status == GHSStatus.MODERATE


def test_missing_sensor_neutral() -> None:
    """Missing sensor value defaults to neutral 50."""
    score, _status, components = compute_health_score(
        soil_moisture=None,
        temperature=24.0,
        humidity=65.0,
    )
    assert components["soil_moisture"] == 50.0
    assert 0.0 <= score <= 100.0
