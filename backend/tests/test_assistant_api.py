"""Help assistant: grounded answers, limits, failures and admin articles (DESIGN.md §13).

The provider is always a fake: tests never call the real one.
"""

import json
import uuid
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx2 as httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app.db.session import get_engine, get_sessionmaker
from app.modules.knowledge import guard, service
from app.modules.knowledge.ai import (
    AIUnavailableError,
    Draft,
    OpenAIAssistant,
    get_assistant_ai,
)
from app.modules.knowledge.cli import EVAL_FILE
from app.modules.knowledge.domain import (
    ASKS_PER_PERSON,
    MAX_CONCURRENT_ASKS,
    TOP_K,
    Outcome,
    has_unsupported_number,
    without_personal_data,
)
from tests.market import API, Market, error, market

__all__ = ["market"]

BASE = "/admin/kb-articles"
WORDS = ("photo", "review", "quote", "cancel", "price", "garage")


class FakeAI:
    """Vectors count known words, so similar questions really are closer."""

    def __init__(self) -> None:
        self.draft = Draft(outcome="answered", answer="Yes, you can.", sources=[1])
        self.embedded: list[list[str]] = []
        self.prompts: list[dict[str, Any]] = []
        self.connections_in_use: int | None = None
        self.failure: Exception | None = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self.failure:
            raise self.failure
        self.embedded.append(texts)
        return [[float(word in text.lower()) for word in WORDS] for text in texts]

    def write(self, *, instructions: str, prompt: str) -> Draft:
        self.prompts.append(json.loads(prompt))
        self.connections_in_use = get_engine().pool.checkedout()  # type: ignore[attr-defined]
        return self.draft


@pytest.fixture
def ai(api_client: TestClient) -> Iterator[FakeAI]:
    fake = FakeAI()
    overrides = api_client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_assistant_ai] = lambda: fake
    yield fake


def _article(market: Market, question: str, answer: str, publish: bool = True) -> str:
    created = market.admin.post(BASE, {"question": question, "answer": answer})
    assert created.status_code == 201, created.text
    article_id: str = created.json()["id"]
    if publish:
        assert market.admin.post(f"{BASE}/{article_id}/publish").status_code == 200
    return article_id


def _ask(client: TestClient, question: str = "Can I add a photo?") -> Any:
    return client.post(f"{API}/assistant/ask", json={"question": question})


# --- Answers ---------------------------------------------------------------------------


def test_visitor_gets_an_answer_with_its_source(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "When can I write a review?", "After the repair.")
    photo = _article(market, "Is a photo needed?", "A photo is optional.")

    response = _ask(api_client)  # not logged in

    assert response.status_code == 200, response.text
    assert response.json() == {
        "outcome": "ANSWERED",
        "answer": "Yes, you can.",
        "sources": [
            {"id": photo, "question": "Is a photo needed?", "answer": "A photo is optional."}
        ],
    }
    # The closest article is first, and no connection is held while the provider works.
    assert ai.prompts[0]["articles"][0]["question"] == "Is a photo needed?"
    assert ai.connections_in_use == 0


def test_only_published_current_text_reaches_the_model(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "Draft photo question", "Secret draft.", publish=False)
    archived = _article(market, "Archived photo question", "Old rule.")
    live = _article(market, "Live photo question", "First text.")
    _ask(api_client)
    market.admin.post(f"{BASE}/{archived}/archive")
    market.admin.put(
        f"{BASE}/{live}", {"question": "Live photo question", "answer": "Second text."}
    )

    _ask(api_client)

    assert ai.prompts[1]["articles"] == [
        {"number": 1, "question": "Live photo question", "answer": "Second text."}
    ]
    assert "Secret draft." not in json.dumps(ai.prompts + ai.embedded)
    assert ai.embedded[1] == ["Can I add a photo?", "Second text."]  # only new text is sent


def test_the_model_sees_a_limited_number_of_articles(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    for n in range(TOP_K + 2):
        _article(market, f"Photo question {n}", "A photo is optional.")
    _ask(api_client)
    assert len(ai.prompts[0]["articles"]) == TOP_K


@pytest.mark.parametrize(
    "draft",
    [
        Draft(outcome="answered", answer="Every repair has a guarantee.", sources=[]),
        Draft(outcome="answered", answer="Every repair has a guarantee.", sources=[0, 9]),
        Draft(outcome="answered", answer="It costs 20 AZN.", sources=[1]),
        Draft(outcome="answered", answer=" ", sources=[1]),
        Draft(outcome="answered", answer="Фото не обязательно.", sources=[1]),  # noqa: RUF001
        Draft(outcome="not_covered", answer="But I think it is free.", sources=[1]),
    ],
)
def test_unsupported_answers_are_never_shown(
    api_client: TestClient, market: Market, ai: FakeAI, draft: Draft
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional. Add up to 10.")
    ai.draft = draft
    assert _ask(api_client).json() == {"outcome": "NOT_COVERED", "answer": None, "sources": []}


@pytest.mark.parametrize("outcome", [o.value.lower() for o in Outcome if o is not Outcome.ANSWERED])
def test_fixed_replies_never_show_model_text(
    api_client: TestClient, market: Market, ai: FakeAI, outcome: Any
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional.")
    ai.draft = Draft(outcome=outcome, answer="Your brake pads are worn.", sources=[1])
    expected = {"outcome": outcome.upper(), "answer": None, "sources": []}
    assert _ask(api_client, "My brakes fail").json() == expected


def test_obvious_junk_never_reaches_the_provider(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional.")
    for junk in ("?????", "123456789", "aaaaaaaa", "ƏƏəə!"):
        assert _ask(api_client, junk).json() == {
            "outcome": "GIBBERISH",
            "answer": None,
            "sources": [],
        }
    assert not ai.embedded and not ai.prompts


@pytest.mark.parametrize(
    "message", ["ok", "nə?", "Bəs necə?", "qiymət?", "Şəkil?", "СТО?", "👍", "asdfghjkl"]
)
def test_the_guard_lets_anything_possibly_meaningful_through(message: str) -> None:
    assert guard.check(message) is None


def test_without_articles_the_provider_is_not_called(api_client: TestClient, ai: FakeAI) -> None:
    assert _ask(api_client).json()["outcome"] == "NOT_COVERED"
    assert not ai.embedded and not ai.prompts


def test_personal_data_is_removed_before_the_provider_sees_it(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional.")
    _ask(api_client, "Photo for 10-AB-123, call +994 50 123 45 67 or aysel@example.az")
    assert ai.prompts[0]["question"] == "Photo for [...], call [...] or [...]"
    assert ai.embedded[0][0] == ai.prompts[0]["question"]


def test_follow_up_questions_use_the_conversation_but_not_as_a_source(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    for n in range(TOP_K):
        _article(market, f"About a quote {n}", "Compare them.")
    _article(market, "When can I write a review?", "After the repair.")
    ai.draft = Draft(outcome="answered", answer="Within 30 days.", sources=[1])
    history = [{"question": "Can I review? Call 0501234567", "answer": "Yes, within 30 days."}]

    response = api_client.post(
        f"{API}/assistant/ask", json={"question": "And when?", "history": history}
    )

    prompt = ai.prompts[0]
    assert prompt["articles"][0]["question"] == "When can I write a review?"
    assert prompt["question"] == "And when?"
    assert prompt["conversation"] == [
        {"visitor": "Can I review? Call [...]", "assistant": "Yes, within 30 days."}
    ]
    # "30" is only in the conversation, which the browser could have made up.
    assert response.json()["outcome"] == "NOT_COVERED"


def test_russian_questions_are_answered_in_azerbaijani(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional.")
    _ask(api_client, "Фото обязательно?")
    _ask(api_client)
    assert ai.prompts[0]["answer_language"] == "Azerbaijani"
    assert ai.prompts[1]["answer_language"].startswith("English if")


def test_conversation_size_is_limited(api_client: TestClient, ai: FakeAI) -> None:
    turn = {"question": "Is it free?", "answer": ""}
    for history in ([turn] * 4, [{**turn, "answer": "x" * 2001}]):
        body = {"question": "And when?", "history": history}
        assert api_client.post(f"{API}/assistant/ask", json=body).status_code == 422


def test_personal_data_rules() -> None:
    assert without_personal_data("050-123-45-67") == "[...]"
    assert without_personal_data("10AB123") == "[...]"
    ordinary = "2015 Toyota Corolla, 50 AZN, 120 000 km"
    assert without_personal_data(ordinary) == ordinary


def test_numbers_must_come_from_the_sources() -> None:
    assert not has_unsupported_number("Up to 5 garages.", ["At most 5."])
    assert has_unsupported_number("Up to 50 garages.", ["At most 5."])
    assert not has_unsupported_number("No numbers here.", [""])


# --- Limits and failures ---------------------------------------------------------------


def test_each_person_has_an_hourly_limit(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    for _ in range(ASKS_PER_PERSON[0]):
        assert _ask(api_client).status_code == 200
    blocked = _ask(api_client)
    assert blocked.status_code == 429 and error(blocked) == "rate_limited"
    assert int(blocked.headers["Retry-After"]) > 0
    assert _ask(market.customer.client).status_code == 200  # counted by account, not address


def test_the_whole_site_has_a_daily_limit(api_client: TestClient, ai: FakeAI) -> None:
    state = api_client.app.state.assistant  # type: ignore[attr-defined]
    state.per_site.limit = 1
    assert _ask(api_client).status_code == 200
    assert error(_ask(api_client)) == "assistant_busy"


def test_provider_failure_is_a_polite_503_and_frees_its_slot(
    api_client: TestClient, market: Market, ai: FakeAI
) -> None:
    _article(market, "Is a photo needed?", "A photo is optional.")
    ai.failure = AIUnavailableError("secret provider detail")
    for _ in range(MAX_CONCURRENT_ASKS + 1):
        failed = _ask(api_client)
        assert failed.status_code == 503 and error(failed) == "assistant_unavailable"
        assert "secret" not in failed.text
    ai.failure = None
    assert _ask(api_client).status_code == 200


def test_too_many_questions_at_once_are_refused(api_client: TestClient, ai: FakeAI) -> None:
    slots = api_client.app.state.assistant.slots  # type: ignore[attr-defined]
    for _ in range(MAX_CONCURRENT_ASKS):
        assert slots.acquire(blocking=False)
    assert error(_ask(api_client)) == "assistant_unavailable"


def test_without_a_key_the_assistant_is_unavailable(api_client: TestClient, market: Market) -> None:
    """Also proves that tests without the fake cannot reach the provider (conftest)."""
    _article(market, "Is a photo needed?", "A photo is optional.")
    assert error(_ask(api_client)) == "assistant_unavailable"


@pytest.mark.parametrize("question", ["", "  a ", "x" * 501])
def test_question_length_is_checked(api_client: TestClient, ai: FakeAI, question: str) -> None:
    assert _ask(api_client, question).status_code == 422


# --- The OpenAI adapter, against a fake transport --------------------------------------


def _openai(handler: Any) -> OpenAIAssistant:
    adapter = OpenAIAssistant(api_key="test-key", model="m", embedding_model="e", timeout_seconds=1)
    adapter._client = openai.OpenAI(
        api_key="test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return adapter


def _completed(text: str, status: str = "completed") -> dict[str, Any]:
    return {
        "id": "r",
        "object": "response",
        "created_at": 0,
        "status": status,
        "model": "m",
        "output": [
            {
                "id": "o",
                "type": "message",
                "role": "assistant",
                "status": status,
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
    }


def test_adapter_sends_no_storage_and_parses_the_draft() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        draft = {"outcome": "answered", "answer": "Bəli.", "sources": [2]}
        return httpx.Response(200, json=_completed(json.dumps(draft)))

    draft = _openai(handler).write(instructions="rules", prompt="question")

    assert draft == Draft(outcome="answered", answer="Bəli.", sources=[2])
    assert sent[0]["store"] is False
    assert sent[0]["instructions"] == "rules"
    assert sent[0]["text"]["format"]["strict"] is True


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(401, json={"error": {"message": "bad key sk-secret"}}),
        httpx.Response(429, json={"error": {"message": "no credit"}}),
        httpx.Response(500),
        httpx.Response(200, json=_completed('{"outcome": "answ', "incomplete")),
        httpx.Response(200, json={**_completed(""), "output": []}),
    ],
)
def test_adapter_turns_every_failure_into_one_error(
    reply: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(AIUnavailableError):
        _openai(lambda _: reply).write(instructions="rules", prompt="question")
    assert "sk-secret" not in caplog.text


def test_adapter_handles_a_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(AIUnavailableError):
        _openai(handler).embed(["question"])


# --- Admin articles --------------------------------------------------------------------


def test_only_admins_manage_articles(market: Market) -> None:
    article = _article(market, "Is a photo needed?", "A photo is optional.")
    text = {"question": "Hacked?", "answer": "Hacked."}
    calls = (
        ("get", BASE, None),
        ("post", BASE, text),
        ("put", f"{BASE}/{article}", text),
        ("post", f"{BASE}/{article}/publish", None),
        ("post", f"{BASE}/{article}/archive", None),
    )
    anonymous = TestClient(market.admin.client.app)
    for method, path, body in calls:
        kwargs: dict[str, Any] = {"json": body} if body else {}
        assert anonymous.request(method, f"{API}{path}", **kwargs).status_code == 401
        for actor in (market.customer, market.staff_a):
            response = actor.client.request(method, f"{API}{path}", headers=actor.csrf(), **kwargs)
            assert response.status_code == 403
    no_csrf = market.admin.client.post(f"{API}{BASE}/{article}/archive")
    assert error(no_csrf) == "csrf_failed"
    listed = market.admin.get(BASE).json()["items"]
    assert [a["question"] for a in listed] == ["Is a photo needed?"]


def test_article_lifecycle_is_audited(market: Market) -> None:
    created = market.admin.post(
        BASE, {"question": " Is it free? ", "answer": "Yes.", "variants": ["Any cost?"]}
    ).json()
    assert created["question"] == "Is it free?" and created["status"] == "DRAFT"
    path = f"{BASE}/{created['id']}"
    changed = {"question": "Is it free?", "answer": "Ask us.", "variants": ["Any cost?"]}
    assert market.admin.put(path, changed).json()["answer"] == "Ask us."
    market.admin.put(path, changed)  # nothing changed: no entry
    for _ in range(2):  # repeating is harmless
        published = market.admin.post(f"{path}/publish").json()
        assert published["status"] == "PUBLISHED" and published["published_at"]
    for _ in range(2):
        assert market.admin.post(f"{path}/archive").json()["status"] == "ARCHIVED"

    log = market.admin.get("/admin/audit-log", params={"entity_id": created["id"]}).json()
    assert sorted(e["action"] for e in log["items"]) == [
        "kb_article.archived",
        "kb_article.created",
        "kb_article.published",
        "kb_article.updated",
    ]
    assert {e["actor_id"] for e in log["items"]} == {str(market.admin.user_id)}
    updated = next(e for e in log["items"] if e["action"] == "kb_article.updated")
    assert updated["details"] == {"name": "Is it free?", "changed": ["answer"]}
    listed = market.admin.get(BASE, params={"status": "ARCHIVED"}).json()
    assert listed["total"] == 1


def test_bad_article_input_is_refused(market: Market) -> None:
    missing = f"{BASE}/{uuid.uuid4()}"
    text = {"question": "Is it free?", "answer": "Yes, it is."}
    assert market.admin.put(missing, text).status_code == 404
    assert market.admin.post(f"{missing}/publish").status_code == 404
    for bad in ({"answer": " "}, {"question": "x" * 201}, {"variants": ["abc"] * 11}):
        assert market.admin.post(BASE, {**text, **bad}).status_code == 422


# --- Starter content -------------------------------------------------------------------


def test_starter_import_is_repeatable_and_keeps_edits(market: Market) -> None:
    with get_sessionmaker()() as db:
        assert service.import_starter(db, now=datetime.now(UTC)) == (18, 23)
    first = market.admin.get(BASE).json()["items"][0]
    market.admin.put(f"{BASE}/{first['id']}", {"question": "Edited?", "answer": "Edited."})
    with get_sessionmaker()() as db:
        assert service.import_starter(db, now=datetime.now(UTC)) == (0, 0)
    assert market.admin.get(BASE).json()["items"][0]["question"] == "Edited?"


def test_evaluation_questions_match_published_starter_articles() -> None:
    lines = service.STARTER_FILE.read_text("utf-8").splitlines()
    published = {e["key"] for e in map(json.loads, lines) if e["publish"]}
    cases = json.loads(EVAL_FILE.read_text("utf-8"))
    counts = Counter(case["outcome"] for case in cases)
    assert all(counts[outcome] >= 9 for outcome in Outcome), counts
    for case in cases:
        assert case["outcome"] in set(Outcome)
        assert case["outcome"] == "ANSWERED" or "source" not in case
        assert case.get("source") is None or case["source"] in published
