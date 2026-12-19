"""Request and response shapes for the help assistant and its articles."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.knowledge.domain import (
    ANSWER_MAX_LENGTH,
    ASK_MAX_LENGTH,
    ASK_MIN_LENGTH,
    HISTORY_ANSWER_MAX_LENGTH,
    MAX_HISTORY,
    MAX_VARIANTS,
    QUESTION_MAX_LENGTH,
    ArticleStatus,
    Outcome,
)

QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=QUESTION_MAX_LENGTH)
]


AskText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=ASK_MIN_LENGTH, max_length=ASK_MAX_LENGTH),
]


class PastTurn(BaseModel):
    question: AskText
    answer: str = Field(
        default="",
        max_length=HISTORY_ANSWER_MAX_LENGTH,
        description="Empty when the assistant did not answer",
    )


class AskRequest(BaseModel):
    question: AskText
    history: list[PastTurn] = Field(
        default_factory=list,
        max_length=MAX_HISTORY,
        description="The latest turns, oldest first; used only to understand the question",
    )


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    answer: str


class AskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    outcome: Outcome
    answer: str | None = Field(description="Set only when the outcome is ANSWERED")
    sources: list[SourceResponse]


class ArticleWrite(BaseModel):
    question: QuestionText
    answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=ANSWER_MAX_LENGTH)
    ]
    variants: list[QuestionText] = Field(default_factory=list, max_length=MAX_VARIANTS)


class ArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    answer: str
    variants: list[str]
    status: ArticleStatus
    updated_at: datetime
    published_at: datetime | None
