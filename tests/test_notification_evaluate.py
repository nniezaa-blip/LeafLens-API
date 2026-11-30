"""Notification evaluation tests."""

from datetime import UTC, datetime
from typing import Any

import pytest

from app.services.notifications import evaluate_due_notifications
from tests.fakes import FakeFavorIoT

_TWO_DAYS_MS = 2 * 24 * 60 * 60 * 1000


class _Rows:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.results = rows


class _RoutingStatement:
    def __init__(self, db: "_RoutingD1", sql: str) -> None:
        self._db = db
        self._sql = sql

    def bind(self, *_params: Any) -> "_RoutingStatement":
        return self

    async def all(self) -> _Rows:
        if "FROM user_push_tokens" in self._sql:
            return _Rows(self._db.token_rows)
        if "FROM user_devices" in self._sql:
            return _Rows(self._db.device_rows)
        if "FROM notification_state" in self._sql:
            return _Rows(self._db.state_rows)
        return _Rows([])

    async def run(self) -> None:
        self._db.executed.append(self._sql)


class _RoutingD1:
    """Routes the policy queries to their own rows."""

    def __init__(
        self,
        *,
        token_rows: list[dict[str, Any]],
        device_rows: list[dict[str, Any]],
        state_rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self.token_rows = token_rows
        self.device_rows = device_rows
        self.state_rows = state_rows or []
        self.executed: list[str] = []

    def prepare(self, sql: str) -> _RoutingStatement:
        return _RoutingStatement(self, sql)


def _now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _device_row() -> dict[str, Any]:
    return {
        "id": 1,
        "user_id": "user-1",
        "favoriot_device_id": "device-1",
        "device_name": "Lextari Environment",
        "device_type": "sensor",
        "mac_address": None,
        "created_at": 0,
    }


def _favoriot(recorded_at_ms: int) -> FakeFavorIoT:
    favoriot = FakeFavorIoT()
    favoriot.latest = {
        "soil_moisture": 50.0,
        "temperature": 24.0,
        "humidity": 60.0,
    }
    favoriot.latest_ts = dict.fromkeys(favoriot.latest, recorded_at_ms)
    return favoriot


def _database(
    *,
    state_rows: list[dict[str, Any]] | None = None,
) -> _RoutingD1:
    return _RoutingD1(
        token_rows=[{"user_id": "user-1", "token": "token-1"}],
        device_rows=[_device_row()],
        state_rows=state_rows,
    )


@pytest.mark.asyncio
async def test_offline_device_is_due() -> None:
    now_ms = _now_ms()
    notifications = await evaluate_due_notifications(
        _favoriot(now_ms - _TWO_DAYS_MS),
        _database(),
    )

    assert len(notifications) == 1
    assert notifications[0]["problem"] == "device_offline"
    assert notifications[0]["route"] == "/dashboard"
    assert notifications[0]["tokens"] == ["token-1"]
    assert "2 days" in notifications[0]["body"]


@pytest.mark.asyncio
async def test_offline_alert_respects_the_cooldown() -> None:
    now_ms = _now_ms()
    notifications = await evaluate_due_notifications(
        _favoriot(now_ms - _TWO_DAYS_MS),
        _database(
            state_rows=[
                {
                    "problem": "device_offline",
                    "last_sent_at": now_ms // 1000 - 60,
                }
            ]
        ),
    )

    assert notifications == []


@pytest.mark.asyncio
async def test_recent_readings_clear_the_offline_state() -> None:
    now_ms = _now_ms()
    database = _database(
        state_rows=[
            {
                "problem": "device_offline",
                "last_sent_at": now_ms // 1000 - 60,
            }
        ]
    )

    notifications = await evaluate_due_notifications(
        _favoriot(now_ms - 5 * 60 * 1000),
        database,
    )

    assert notifications == []
    assert any("DELETE FROM notification_state" in sql for sql in database.executed)


@pytest.mark.asyncio
async def test_live_unhealthy_device_still_alerts() -> None:
    now_ms = _now_ms()
    favoriot = _favoriot(now_ms - 5 * 60 * 1000)
    favoriot.latest["soil_moisture"] = 0.0

    notifications = await evaluate_due_notifications(favoriot, _database())

    assert len(notifications) == 1
    assert notifications[0]["problem"] == "soil_low"
