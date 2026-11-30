"""Push token endpoint tests."""

import pytest
from httpx import AsyncClient

from app.auth.dependencies import get_current_user
from app.db.d1 import get_db
from app.main import app
from tests.fakes import FakeD1


@pytest.mark.asyncio
async def test_register_push_token_upserts_for_the_user(client: AsyncClient) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "user-1"}
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.post(
            "/api/v1/push/tokens",
            json={"token": "fcm-token-1", "platform": "android"},
            headers={"Authorization": "Bearer fake-token"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"registered": True}
        sql, params = fake_db.executed[0]
        assert "INSERT INTO user_push_tokens" in sql
        assert params == ("user-1", "fcm-token-1", "android")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_register_push_token_rejects_empty_token(client: AsyncClient) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "user-1"}
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.post(
            "/api/v1/push/tokens",
            json={"token": "   "},
            headers={"Authorization": "Bearer fake-token"},
        )
        assert resp.status_code == 400
        assert fake_db.executed == []
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_register_push_token_rejects_unknown_platform(client: AsyncClient) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "user-1"}
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.post(
            "/api/v1/push/tokens",
            json={"token": "fcm-token-1", "platform": "windows"},
            headers={"Authorization": "Bearer fake-token"},
        )
        assert resp.status_code == 400
        assert fake_db.executed == []
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_unregister_push_token_scopes_to_the_user(client: AsyncClient) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "user-1"}
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.request(
            "DELETE",
            "/api/v1/push/tokens",
            json={"token": "fcm-token-1"},
            headers={"Authorization": "Bearer fake-token"},
        )
        assert resp.status_code == 200
        sql, params = fake_db.executed[0]
        assert "DELETE FROM user_push_tokens" in sql
        assert params == ("user-1", "fcm-token-1")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize(("enabled", "stored"), [(True, 1), (False, 0)])
async def test_update_push_preference(
    client: AsyncClient,
    *,
    enabled: bool,
    stored: int,
) -> None:
    fake_db = FakeD1()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "user-1"}
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        resp = await client.put(
            "/api/v1/push/preferences",
            json={"enabled": enabled},
            headers={"Authorization": "Bearer fake-token"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"enabled": enabled}
        sql, params = fake_db.executed[0]
        assert "UPDATE user_push_tokens" in sql
        assert params == (stored, "user-1")
    finally:
        app.dependency_overrides.clear()
