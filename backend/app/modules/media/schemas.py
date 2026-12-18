"""API schemas for photos. Separate from the ORM model."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_type: str = Field(examples=["image/jpeg"])
    size_bytes: int
    width: int
    height: int
    created_at: datetime
    url: str = Field(
        description="Opens the photo: GET it with the session cookie; it redirects to a "
        "short-lived link.",
        examples=["/api/v1/attachments/2b1f…"],
    )
