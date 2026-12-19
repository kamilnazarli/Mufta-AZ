"""Help assistant commands (run from backend/).

    uv run python -m app.modules.knowledge.cli import-starter
    uv run python -m app.modules.knowledge.cli evaluate

import-starter adds the starter articles; safe to repeat. evaluate asks the
real provider every question in content/eval_questions.json (about 2 cents
in all) and scores the answers; it needs OPENAI_API_KEY and published articles.
"""

import argparse
import io
import json
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.modules.knowledge import assistant, service
from app.modules.knowledge.ai import AIUnavailableError, get_assistant_ai
from app.modules.knowledge.domain import MAX_CONCURRENT_ASKS, Outcome
from app.modules.knowledge.models import KbArticle

EVAL_FILE = Path(__file__).parent / "content" / "eval_questions.json"


def _import_starter() -> int:
    with get_sessionmaker()() as db:
        published, drafts = service.import_starter(db, now=datetime.now(UTC))
    print(f"Help articles: {published} published, {drafts} added as drafts.")
    return 0


def _evaluate() -> int:
    """Print what was not as expected, every answer, and a score for each outcome."""
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles may not default to UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
    ai, index = get_assistant_ai(), assistant.ArticleIndex()
    cases = json.loads(EVAL_FILE.read_text("utf-8"))
    with get_sessionmaker()() as db:
        keys = {row.id: row.source_key for row in db.scalars(select(KbArticle))}

    def run(case: dict[str, Any]) -> assistant.Reply:
        with get_sessionmaker()() as db:
            return assistant.ask(db, ai, index, case["question"], case.get("history", []))

    try:
        first = run(cases[0])  # alone, so the articles are turned into vectors only once
        with ThreadPoolExecutor(MAX_CONCURRENT_ASKS) as pool:
            replies = [first, *pool.map(run, cases[1:])]
    except AIUnavailableError:
        print("The assistant is unavailable: check OPENAI_API_KEY.", file=sys.stderr)
        return 1

    failed = 0
    pairs: Counter[tuple[str, str]] = Counter()
    for case, reply in zip(cases, replies, strict=True):
        sources = [keys.get(s.id) for s in reply.sources]
        got = reply.outcome.value
        pairs[case["outcome"], got] += 1
        good = got == case["outcome"] and ("source" not in case or case["source"] in sources)
        failed += not good
        if not good:
            print(f"FAIL {case['question']}  (expected {case['outcome']} {case.get('source', '')})")
        if not good or reply.answer:
            print(f"     {case['question']} -> {got} {sources} {reply.answer or ''}")

    print("\noutcome            cases  found  wrongly given")
    for outcome in Outcome:
        expected = sum(n for (want, _), n in pairs.items() if want == outcome)
        wrong = sum(n for (want, got), n in pairs.items() if got == outcome != want)
        print(f"{outcome:18} {expected:5}  {pairs[outcome, outcome]:5}  {wrong:5}")
    print(f"{len(cases) - failed} of {len(cases)} as expected. Read the answers too.")
    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="knowledge")
    parser.add_argument("command", choices=("import-starter", "evaluate"))
    args = parser.parse_args(argv)
    return _import_starter() if args.command == "import-starter" else _evaluate()


if __name__ == "__main__":
    sys.exit(main())
