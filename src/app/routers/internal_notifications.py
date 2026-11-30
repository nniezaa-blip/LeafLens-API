"""Internal notification evaluation for the scheduled sender Worker."""

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.clients.favoriot import FavorIoTClient, get_favoriot_client
from app.config import Settings, get_settings
from app.db.d1 import get_db
from app.schemas.requests import NotificationAckRequest
from app.services.notifications import (
    acknowledge_notification,
    evaluate_due_notifications,
)

router = APIRouter()


def require_notifications_token(
    settings: Settings = Depends(get_settings),
    notification_token: str = Header(default="", alias="X-Notifications-Token"),
) -> None:
    """Reject calls that do not carry the notifications Worker secret."""
    expected = settings.notifications_service_token
    if not expected or not hmac.compare_digest(notification_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid notifications service token",
        )


@router.post(
    "/internal/notifications/evaluate",
    dependencies=[Depends(require_notifications_token)],
)
async def evaluate_notifications(
    favoriot: FavorIoTClient = Depends(get_favoriot_client),
    db: Any = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    """Return every health alert that is due for delivery."""
    notifications = await evaluate_due_notifications(favoriot, db)
    return {"notifications": notifications}


@router.post(
    "/internal/notifications/ack",
    dependencies=[Depends(require_notifications_token)],
)
async def acknowledge(
    body: NotificationAckRequest,
    db: Any = Depends(get_db),
) -> dict[str, bool]:
    """Record a successful delivery so the cooldown starts."""
    await acknowledge_notification(db, body.user_id, body.problem)
    return {"acknowledged": True}
