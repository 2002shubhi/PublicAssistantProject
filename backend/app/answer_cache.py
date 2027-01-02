"""Remember answers to common first questions so they come back instantly and cost nothing.

Only for questions with no chat history and no profile, so nothing personal is shared between visitors.
    AI_CACHE_HOURS (default 6; 0 turns the cache off)
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import OrderedDict

from .models import ChatResponse, Language

MAX_ENTRIES = 300
_store: OrderedDict[tuple[str, str], tuple[float, ChatResponse]] = OrderedDict()
_lock = threading.Lock()


def _key(question: str, language: Language) -> tuple[str, str]:
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip(" ?।."), language.value


def _ttl() -> float:
    try:
        return float(os.getenv("AI_CACHE_HOURS", "6")) * 3600
    except ValueError:
        return 6 * 3600


def get(question: str, language: Language) -> ChatResponse | None:
    with _lock:
        item = _store.get(_key(question, language))
        if item is None or time.time() - item[0] > _ttl():
            return None
        _store.move_to_end(_key(question, language))
        return item[1].model_copy(deep=True)


def put(question: str, language: Language, response: ChatResponse) -> None:
    """Answers that picked up facts about the person are never stored."""
    if response.changed_fields or response.profile.model_dump(exclude_none=True) or _ttl() <= 0:
        return
    with _lock:
        _store[_key(question, language)] = (time.time(), response.model_copy(deep=True))
        while len(_store) > MAX_ENTRIES:
            _store.popitem(last=False)


def clear() -> None:
    with _lock:
        _store.clear()
