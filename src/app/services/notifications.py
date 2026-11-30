"""Health alert policy for background push notifications."""

import logging
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from app.clients.favoriot import FavorIoTClient
from app.db.d1 import execute, query_all, query_first
from app.services.devices import resolve_user_devices
from app.services.ghs import compute_health_score
from app.services.telemetry import (
    HEALTH_STALE_AFTER_MS,
    SENSOR_KEYS,
    SnapshotReading,
    read_latest_snapshot_with_timestamps,
    snapshot_is_stale,
)
from app.utils.errors import DeviceNotFoundError

logger = logging.getLogger(__name__)

COOLDOWN_SECONDS = 6 * 60 * 60
HEALTH_TRIGGER_SCORE = 50.0
HEALTH_KEYS = ("soil_moisture", "temperature", "humidity")
DEVICE_OFFLINE_AFTER_MS = HEALTH_STALE_AFTER_MS
DEVICE_OFFLINE_PROBLEM = "device_offline"


def _reading(snapshot: dict[str, Any], key: str) -> float | None:
    reading = snapshot.get(key)
    return None if reading is None else float(reading.value)


def _reading_problem(snapshot: dict[str, Any]) -> tuple[str, str, str] | None:
    soil = _reading(snapshot, "soil_moisture")
    water = _reading(snapshot, "water_level")
    humidity = _reading(snapshot, "humidity")
    temperature = _reading(snapshot, "temperature")

    if soil is not None and soil < 20:
        return ("soil_low", "Soil is dry", f"Soil moisture is {soil:.0f}%. Water the plant.")
    if water is not None and 0 < water <= 100 and water < 20:
        return ("water_low", "Water tank is low", f"Water level is {water:.0f}%. Refill soon.")
    if humidity is not None and humidity < 40:
        return (
            "humidity_low",
            "Humidity is low",
            f"Humidity is {humidity:.0f}%. Check the environment.",
        )
    if temperature is not None and temperature < 18:
        return ("temperature_low", "Temperature is low", f"Temperature is {temperature:.1f}°C.")
    if temperature is not None and temperature > 30:
        return ("temperature_high", "Temperature is high", f"Temperature is {temperature:.1f}°C.")
    return None


def notification_problem(snapshot: dict[str, Any], score: float) -> tuple[str, str, str] | None:
    """Return ``(problem, title, body)`` for the weakest active condition."""
    reading_problem = _reading_problem(snapshot)
    if reading_problem is not None:
        return reading_problem
    if score < HEALTH_TRIGGER_SCORE:
        return (
            "health_low",
            "Plant health is low",
            f"Health score is {score:.0f}%. Check the plant.",
        )
    return None


def _format_silence(duration_ms: int) -> str:
    minutes = max(duration_ms // 60_000, 1)
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''}"
    days = hours // 24
    return f"{days} day{'s' if days != 1 else ''}"


def offline_problem(
    snapshot: dict[str, SnapshotReading],
    *,
    now_ms: int,
) -> tuple[str, str, str] | None:
    """Return an alert when no sensor has reported within the stale window."""
    if not snapshot:
        return None
    newest_ms = max(reading.recorded_at_ms for reading in snapshot.values())
    silence_ms = now_ms - newest_ms
    if silence_ms < DEVICE_OFFLINE_AFTER_MS:
        return None
    return (
        DEVICE_OFFLINE_PROBLEM,
        "Sensor is offline",
        f"No readings for {_format_silence(silence_ms)}. Check the sensor and connection.",
    )


def _is_due(problem: str, state: dict[str, Any] | None, now: int) -> bool:
    if state is None:
        return True
    if str(state.get("problem")) != problem:
        return True
    last_sent_at = int(state.get("last_sent_at") or 0)
    return now - last_sent_at >= COOLDOWN_SECONDS


async def _tokens_by_user(db: Any) -> dict[str, list[str]]:
    rows = await query_all(
        db,
        "SELECT user_id, token FROM user_push_tokens WHERE enabled = 1",
    )
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        grouped[str(row["user_id"])].append(str(row["token"]))
    return grouped


async def _state_for(db: Any, user_id: str) -> dict[str, Any] | None:
    return await query_first(
        db,
        "SELECT problem, last_sent_at FROM notification_state WHERE user_id = ?",
        (user_id,),
    )


async def _delete_state(db: Any, user_id: str) -> None:
    await execute(db, "DELETE FROM notification_state WHERE user_id = ?", (user_id,))


async def _clear_state_if_healthy(
    db: Any,
    user_id: str,
    *,
    healthy: bool,
) -> None:
    if not healthy:
        return
    if await _state_for(db, user_id) is not None:
        await _delete_state(db, user_id)


def _due_notification(
    user_id: str,
    tokens: list[str],
    problem: tuple[str, str, str],
) -> dict[str, Any]:
    problem_key, title, body = problem
    return {
        "user_id": user_id,
        "problem": problem_key,
        "title": title,
        "body": body,
        "route": "/dashboard",
        "tokens": tokens,
    }


async def evaluate_due_notifications(
    favoriot: FavorIoTClient,
    db: Any,
) -> list[dict[str, Any]]:
    """Evaluate every user with an enabled token and return due alerts."""
    grouped = await _tokens_by_user(db)
    if not grouped:
        return []
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    now = now_ms // 1000
    notifications: list[dict[str, Any]] = []
    for user_id, tokens in grouped.items():
        try:
            devices = await resolve_user_devices(user_id, db)
        except DeviceNotFoundError:
            logger.info("Skipping notifications for user without devices")
            continue
        snapshot = await read_latest_snapshot_with_timestamps(
            favoriot,
            devices,
            keys=SENSOR_KEYS,
        )
        offline = offline_problem(snapshot, now_ms=now_ms)
        if offline is not None:
            if _is_due(offline[0], await _state_for(db, user_id), now):
                notifications.append(_due_notification(user_id, tokens, offline))
            continue
        if snapshot_is_stale(snapshot, HEALTH_KEYS):
            continue
        readings = {key: reading.value for key, reading in snapshot.items()}
        score, _, _ = compute_health_score(
            soil_moisture=readings.get("soil_moisture"),
            temperature=readings.get("temperature"),
            humidity=readings.get("humidity"),
        )
        await _clear_state_if_healthy(
            db,
            user_id,
            healthy=score >= HEALTH_TRIGGER_SCORE,
        )
        problem = notification_problem(snapshot, score)
        if problem is None:
            continue
        if not _is_due(problem[0], await _state_for(db, user_id), now):
            continue
        notifications.append(_due_notification(user_id, tokens, problem))
    return notifications


async def acknowledge_notification(db: Any, user_id: str, problem: str) -> None:
    """Record a successful delivery for the cooldown."""
    await execute(
        db,
        "INSERT INTO notification_state (user_id, problem, last_sent_at) "
        "VALUES (?, ?, unixepoch()) "
        "ON CONFLICT(user_id) DO UPDATE SET "
        "problem = excluded.problem, last_sent_at = excluded.last_sent_at",
        (user_id, problem),
    )
