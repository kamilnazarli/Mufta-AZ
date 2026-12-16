"""API schemas for the community."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.modules.community.domain import (
    BODY_MAX_LENGTH,
    BODY_MIN_LENGTH,
    CAR_TEXT_MAX_LENGTH,
    CAR_YEAR_MIN,
    COMMENT_MAX_LENGTH,
    REASON_MAX_LENGTH,
    REASON_MIN_LENGTH,
    TITLE_MAX_LENGTH,
    TITLE_MIN_LENGTH,
    AuthorRole,
    ReportAction,
    ReportStatus,
)
from app.modules.garages.schemas import ServiceCategoryResponse


def _collapse(value: str) -> str:
    return " ".join(value.split())


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _year_not_future(value: int | None) -> int | None:
    if value is not None and value > datetime.now(UTC).year + 1:
        raise ValueError("the year cannot be in the future")
    return value


Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH
    ),
    AfterValidator(_collapse),
]
Body = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=BODY_MIN_LENGTH, max_length=BODY_MAX_LENGTH
    ),
]
CommentBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=COMMENT_MAX_LENGTH)
]
CarText = Annotated[
    str | None, StringConstraints(max_length=CAR_TEXT_MAX_LENGTH), AfterValidator(_blank_to_none)
]
Reason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH
    ),
]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _FromView(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PostCreate(_Input):
    category_id: uuid.UUID = Field(description="The topic: one of the service categories")
    title: Title
    body: Body
    car_make: CarText = None
    car_model: CarText = None
    car_year: Annotated[int | None, Field(ge=CAR_YEAR_MIN), AfterValidator(_year_not_future)] = None


class CommentCreate(_Input):
    body: CommentBody


class ReportCreate(_Input):
    reason: Reason


class ReportResolve(_Input):
    action: ReportAction
    note: Reason = Field(description="Kept for the record; for HIDE it is the hiding reason")


class CommentResponse(_FromView):
    id: uuid.UUID
    author_name: str
    author_role: AuthorRole
    body: str
    created_at: datetime
    is_mine: bool


class PostResponse(_FromView):
    id: uuid.UUID
    title: str
    excerpt: str
    category: ServiceCategoryResponse | None
    car_make: str | None
    car_model: str | None
    car_year: int | None
    author_name: str = Field(description="Public display name, e.g. 'Aysel M.'")
    author_role: AuthorRole
    created_at: datetime
    like_count: int
    comment_count: int
    liked_by_me: bool
    is_mine: bool


class PostDetailResponse(PostResponse):
    body: str
    comments: list[CommentResponse] = Field(description="The first 50, oldest first")


class ReportedContentResponse(_FromView):
    kind: str = Field(description="POST or COMMENT")
    post_id: uuid.UUID
    comment_id: uuid.UUID | None
    title: str = Field(description="The post's title (for a comment: the post it is on)")
    text: str
    author_name: str
    hidden: bool
    deleted_by_author: bool = Field(description="The author deleted it; it stays hidden")


class ReportResponse(_FromView):
    id: uuid.UUID
    reason: str
    reporter_name: str
    status: ReportStatus
    created_at: datetime
    resolution: ReportAction | None
    resolved_at: datetime | None
    content: ReportedContentResponse


class ReportReceipt(BaseModel):
    created: bool = Field(description="False when you had already reported it")
