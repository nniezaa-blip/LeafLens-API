"""Notification policy tests."""

from app.services.notifications import notification_problem
from app.services.telemetry import SnapshotReading


def _snapshot(**values: float) -> dict[str, SnapshotReading]:
    return {
        key: SnapshotReading(
            value=value,
            recorded_at_ms=0,
            device_id="device",
            device_name="Device",
        )
        for key, value in values.items()
    }


def test_soil_problem_has_priority() -> None:
    problem = notification_problem(
        _snapshot(soil_moisture=0, humidity=20, temperature=35),
        score=40,
    )
    assert problem is not None
    assert problem[0] == "soil_low"
    assert "0%" in problem[2]


def test_humidity_problem() -> None:
    problem = notification_problem(
        _snapshot(soil_moisture=50, humidity=30, temperature=24),
        score=60,
    )
    assert problem is not None
    assert problem[0] == "humidity_low"


def test_high_temperature_problem() -> None:
    problem = notification_problem(
        _snapshot(soil_moisture=50, humidity=60, temperature=35),
        score=60,
    )
    assert problem is not None
    assert problem[0] == "temperature_high"


def test_generic_low_health_problem() -> None:
    problem = notification_problem(
        _snapshot(soil_moisture=50, humidity=60, temperature=24),
        score=45,
    )
    assert problem is not None
    assert problem[0] == "health_low"


def test_healthy_readings_have_no_problem() -> None:
    problem = notification_problem(
        _snapshot(soil_moisture=50, humidity=60, temperature=24),
        score=80,
    )
    assert problem is None
