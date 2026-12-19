"""The AI provider behind a small, swappable interface (DESIGN.md §13).

This file is the only place that knows the provider. Tests replace it through
FastAPI's dependency overrides and never call the real one. Never log
questions, answers or the key.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, Protocol

import openai
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = logging.getLogger("app.assistant")


class AIUnavailableError(Exception):
    """The provider is not configured, failed, timed out or sent something unusable."""


class Draft(BaseModel):
    """What the model returns; the service checks it before anyone sees it."""

    outcome: Literal[
        "answered",
        "not_covered",
        "car_problem",
        "urgent",
        "small_talk",
        "off_topic",
        "gibberish",
        "ambiguous",
        "abusive",
        "complaint",
        "prompt_injection",
    ]
    answer: str
    sources: list[int]


@dataclass(frozen=True)
class _Unconfigured:
    """Used when OPENAI_API_KEY is not set: the chat says it is unavailable."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise AIUnavailableError("OPENAI_API_KEY is not set")

    def write(self, *, instructions: str, prompt: str) -> Draft:
        raise AIUnavailableError("OPENAI_API_KEY is not set")


class AssistantAI(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector of length 1 per text, in the same order."""
        ...

    def write(self, *, instructions: str, prompt: str) -> Draft: ...


class OpenAIAssistant:
    def __init__(
        self, *, api_key: str, model: str, embedding_model: str, timeout_seconds: int
    ) -> None:
        self._client = openai.OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=1)
        self._model = model
        self._embedding_model = embedding_model

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self._client.embeddings.create(
                model=self._embedding_model, input=texts, dimensions=1024
            )
        except openai.OpenAIError as exc:
            raise self._failed("embedding", exc) from exc
        return [item.embedding for item in response.data]

    def write(self, *, instructions: str, prompt: str) -> Draft:
        try:
            response = self._client.responses.parse(
                model=self._model,
                instructions=instructions,
                input=prompt,
                text_format=Draft,
                reasoning={"effort": "low"},
                max_output_tokens=2000,
                store=False,  # do not keep the conversation in the provider's dashboard
            )
        except (openai.OpenAIError, ValidationError) as exc:
            raise self._failed("answer", exc) from exc
        if response.usage is not None:
            logger.info(
                "Assistant tokens: in=%d out=%d",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )
        if response.output_parsed is None:  # refused, or cut off at the token limit
            raise AIUnavailableError("The model returned no answer")
        return response.output_parsed

    @staticmethod
    def _failed(step: str, exc: Exception) -> AIUnavailableError:
        # Type and status only: provider messages can repeat the question or part of the key.
        logger.warning(
            "Assistant %s failed: %s (status %s)",
            step,
            type(exc).__name__,
            getattr(exc, "status_code", None),
        )
        return AIUnavailableError(step)


@lru_cache
def get_assistant_ai() -> AssistantAI:
    """FastAPI dependency: one client per process. Tests override it."""
    settings = get_settings()
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
    if not key:
        return _Unconfigured()
    return OpenAIAssistant(
        api_key=key,
        model=settings.assistant_model,
        embedding_model=settings.assistant_embedding_model,
        timeout_seconds=settings.assistant_timeout_seconds,
    )
