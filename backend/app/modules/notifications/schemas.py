"""API schemas for notifications."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.modules.notifications.domain import NotificationKind


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: NotificationKind
    payload: dict[str, Any] = Field(
        description="Ids and labels for wording and linking, e.g. booking_id, garage_id, title"
    )
    read: bool
    created_at: datetime


class UnreadCountResponse(BaseModel):
    unread: int
