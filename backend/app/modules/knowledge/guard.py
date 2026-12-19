"""Input Guard: catches obvious junk before the paid AI call (DESIGN.md §13).

Deliberately narrow. Anything that could be a real question, however short,
misspelt or rude, goes to the model, which sorts it with the conversation in
view. Length limits are in `schemas.py`.
"""

import unicodedata

from app.modules.knowledge.domain import Outcome


def check(message: str) -> Outcome | None:
    """The outcome for obvious junk, or None to continue to the model."""
    if any(unicodedata.category(char) == "So" for char in message):
        return None  # an emoji can be a thank-you
    letters = {char.casefold() for char in message if char.isalpha()}
    # "?????", "123456789" or "aaaaaa"
    return Outcome.GIBBERISH if len(letters) < 2 else None
