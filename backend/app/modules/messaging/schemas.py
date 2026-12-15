"""API schemas for messaging."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.messaging.domain import BODY_MAX_LENGTH, CounterpartKind


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _FromView(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ConversationStart(_Input):
    """Name exactly one: a garage, or the community post or comment whose author you write to."""

    garage_id: uuid.UUID | None = None
    via_post_id: uuid.UUID | None = None
    via_comment_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_target(self) -> "ConversationStart":
        given = [v for v in (self.garage_id, self.via_post_id, self.via_comment_id) if v]
        if len(given) != 1:
            raise ValueError("give exactly one of garage_id, via_post_id or via_comment_id")
        return self


class MessageCreate(_Input):
    body: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=BODY_MAX_LENGTH)
    ]


class CounterpartResponse(_FromView):
    kind: CounterpartKind
    name: str = Field(description="The garage's business name, or a user's public name")
    garage_slug: str | None


class MessageResponse(_FromView):
    id: uuid.UUID
    body: str
    sent_by_me: bool
    sender_name: str
    created_at: datetime


class ConversationResponse(_FromView):
    id: uuid.UUID
    counterpart: CounterpartResponse
    as_garage: str | None = Field(description="Set when you answer for this garage")
    last_message: str | None
    last_message_at: datetime | None
    unread: bool
    blocked: bool
    blocked_by_me: bool


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse] = Field(description="The latest messages, oldest first")
    has_earlier: bool = Field(description="Older messages exist: load them with `before`")


class MessagePageResponse(BaseModel):
    messages: list[MessageResponse] = Field(description="Oldest first")
    has_earlier: bool
