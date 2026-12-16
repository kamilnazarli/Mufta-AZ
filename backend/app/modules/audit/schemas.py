"""API schemas for the audit log."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None = Field(description="The admin; null for the command-line tools")
    actor_name: str | None
    action: str = Field(description="e.g. garage.verified, user.disabled, review.hidden")
    entity_type: str = Field(description="garage, user, review, community_report or dispute")
    entity_id: uuid.UUID
    details: dict[str, Any] = Field(description="Ids, old and new status, the admin's note")
    created_at: datetime
