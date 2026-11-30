"""Internal notification endpoint tests."""

import pytest
from httpx import AsyncClient

from app.clients.favoriot import get_favoriot_client
from app.config import Settings, get_settings
from app.db.d1 import get_db
from app.main import app
from tests.fakes import FakeD1, FakeFavorIoT

_TOKEN = "test-notifications-token"


@pytest.mark.asyncio
async def test_evaluate_requires_the_service_token(client: AsyncClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(notifications_service_token=_TOKEN)
    app.dependency_overrides[get_db] = FakeD1
    app.dependency_overrides[get_favoriot_client] = FakeFavorIoT
    try:
        missing = await client.post("/internal/notifications/evaluate")
        wrong = await client.post(
            "/internal/notifications/evaluate",
            headers={"X-Notifications-Token": "wrong"},
        )
        assert missing.status_code == 401
        assert wrong.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_evaluate_returns_no_alerts_without_tokens(client: AsyncClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(notifications_service_token=_TOKEN)
    app.dependency_overrides[get_db] = FakeD1
    app.dependency_overrides[get_favoriot_client] = FakeFavorIoT
    try:
        resp = await client.post(
            "/internal/notifications/evaluate",
            headers={"X-Notifications-Token": _TOKEN},
        )
        assert resp.status_code == 200
        assert resp.json() == {"notifications": []}
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_acknowledge_records_the_cooldown(client: AsyncClient) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_settings] = lambda: Settings(notifications_service_token=_TOKEN)
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.post(
            "/internal/notifications/ack",
            json={"user_id": "user-1", "problem": "soil_low"},
            headers={"X-Notifications-Token": _TOKEN},
        )
        assert resp.status_code == 200
        assert resp.json() == {"acknowledged": True}
        sql, params = fake_db.executed[0]
        assert "INSERT INTO notification_state" in sql
        assert params == ("user-1", "soil_low")
    finally:
        app.dependency_overrides.clear()
