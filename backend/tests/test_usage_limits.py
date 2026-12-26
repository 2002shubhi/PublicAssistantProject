from datetime import datetime, timezone

from app.usage_limits import DailyBudget, session_allows


def test_session_limit(monkeypatch):
    monkeypatch.setenv("AI_CHAT_LIMIT_PER_SESSION", "2")
    assert session_allows(0) and session_allows(1)
    assert not session_allows(2)


def test_daily_budget_resets_each_day(monkeypatch):
    monkeypatch.setenv("AI_CHAT_LIMIT_PER_DAY", "2")
    budget = DailyBudget()
    day1 = datetime(2026, 12, 26, 10, tzinfo=timezone.utc)
    day2 = datetime(2026, 12, 27, 1, tzinfo=timezone.utc)
    assert budget.try_use(day1) and budget.try_use(day1)
    assert not budget.try_use(day1)
    assert budget.try_use(day2)


def test_bad_setting_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("AI_CHAT_LIMIT_PER_SESSION", "lots")
    assert session_allows(24) and not session_allows(25)
