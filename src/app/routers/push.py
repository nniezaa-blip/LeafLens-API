"""Push notification token and preference endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.db.d1 import execute, get_db
from app.schemas.requests import PushPreferenceRequest, PushTokenRequest

router = APIRouter()

_PLATFORMS = {"android", "ios"}


@router.post("/api/v1/push/tokens")
async def register_push_token(
    body: PushTokenRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> dict[str, bool]:
    """Store or refresh the FCM token for the signed-in device."""
    token = body.token.strip()
    platform = body.platform.strip().lower() or "android"
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Push token is required",
        )
    if platform not in _PLATFORMS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported push platform: {platform}",
        )
    await execute(
        db,
        "INSERT INTO user_push_tokens (user_id, token, platform, enabled, updated_at) "
        "VALUES (?, ?, ?, 1, unixepoch()) "
        "ON CONFLICT(token) DO UPDATE SET "
        "user_id = excluded.user_id, "
        "platform = excluded.platform, "
        "enabled = 1, "
        "updated_at = unixepoch()",
        (str(current_user["sub"]), token, platform),
    )
    return {"registered": True}


@router.delete("/api/v1/push/tokens")
async def unregister_push_token(
    body: PushTokenRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> dict[str, bool]:
    """Remove a device token, for example on logout."""
    token = body.token.strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Push token is required",
        )
    await execute(
        db,
        "DELETE FROM user_push_tokens WHERE user_id = ? AND token = ?",
        (str(current_user["sub"]), token),
    )
    return {"removed": True}


@router.put("/api/v1/push/preferences")
async def update_push_preference(
    body: PushPreferenceRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> dict[str, bool]:
    """Enable or pause alerts for every device belonging to the user."""
    await execute(
        db,
        "UPDATE user_push_tokens SET enabled = ?, updated_at = unixepoch() WHERE user_id = ?",
        (1 if body.enabled else 0, str(current_user["sub"])),
    )
    return {"enabled": body.enabled}
