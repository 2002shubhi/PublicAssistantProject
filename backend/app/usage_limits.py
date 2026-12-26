"""Small in-memory limits so a public deployment cannot run up the AI bill.

Counts live in the running process (they reset on restart), which is enough for a single-instance pilot.
Limits come from the environment so they can be changed without code:
    AI_CHAT_LIMIT_PER_SESSION    (default 25)  AI answers one visitor may use
    AI_CHAT_LIMIT_PER_DAY        (default 500) AI answers across all visitors, per UTC day
    WEB_SEARCH_LIMIT_PER_SESSION (default 5)   live official-site searches one visitor may use (they cost more)
    WEB_SEARCH_LIMIT_PER_DAY     (default 100) live searches across all visitors, per UTC day
When a limit is reached the app answers from the reviewed catalog instead, which costs nothing.
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timezone


def _limit(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, default)))
    except ValueError:
        return default


class DailyBudget:
    def __init__(self, env_name: str = "AI_CHAT_LIMIT_PER_DAY", default: int = 500) -> None:
        self._env_name = env_name
        self._default = default
        self._lock = threading.Lock()
        self._day = ""
        self._used = 0

    def try_use(self, now: datetime | None = None) -> bool:
        """Spend one answer from today's shared budget. False when the day's budget is used up."""
        today = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        limit = _limit(self._env_name, self._default)
        with self._lock:
            if today != self._day:
                self._day, self._used = today, 0
            if self._used >= limit:
                return False
            self._used += 1
            return True


DAILY = DailyBudget()
WEB_DAILY = DailyBudget("WEB_SEARCH_LIMIT_PER_DAY", 100)


def session_allows(used_in_session: int) -> bool:
    return used_in_session < _limit("AI_CHAT_LIMIT_PER_SESSION", 25)


def web_session_allows(used_in_session: int) -> bool:
    return used_in_session < _limit("WEB_SEARCH_LIMIT_PER_SESSION", 5)
