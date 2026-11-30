"""Notification policy tests."""

from datetime import UTC, datetime

from app.services.notifications import notification_problem, offline_problem
from app.services.telemetry import SnapshotReading


def _now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _snapshot(
    recorded_at_ms: int = 0,
    **values: float,
) -> dict[str, SnapshotReading]:
    return {
        key: SnapshotReading(
            value=value,
            recorded_at_ms=recorded_at_ms,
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


def test_offline_problem_reports_silence() -> None:
    now_ms = _now_ms()
    problem = offline_problem(
        _snapshot(recorded_at_ms=now_ms - 2 * 24 * 60 * 60 * 1000, soil_moisture=50),
        now_ms=now_ms,
    )
    assert problem is not None
    assert problem[0] == "device_offline"
    assert "2 days" in problem[2]


def test_offline_problem_waits_for_the_stale_window() -> None:
    now_ms = _now_ms()
    problem = offline_problem(
        _snapshot(recorded_at_ms=now_ms - 5 * 60 * 1000, soil_moisture=50),
        now_ms=now_ms,
    )
    assert problem is None


def test_offline_problem_uses_the_newest_sensor() -> None:
    now_ms = _now_ms()
    snapshot = _snapshot(recorded_at_ms=now_ms - 2 * 24 * 60 * 60 * 1000, soil_moisture=50)
    snapshot["humidity"] = SnapshotReading(
        value=60,
        recorded_at_ms=now_ms - 60 * 1000,
        device_id="device",
        device_name="Device",
    )
    assert offline_problem(snapshot, now_ms=now_ms) is None


def test_empty_snapshot_is_not_reported_offline() -> None:
    assert offline_problem({}, now_ms=_now_ms()) is None
