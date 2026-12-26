"""Smoke tests for the Streamlit front end, run headless with Streamlit's own test harness."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "streamlit_app.py")


def run(query: dict | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    for key, value in (query or {}).items():
        at.query_params[key] = value
    return at.run()


def test_opens_in_hindi_by_default_without_errors():
    at = run()
    assert not at.exception
    assert at.radio(key="language_choice").value == "हिंदी"
    assert any("स्वास्थ्य" in (s.value or "") for s in at.subheader) or at.title


def test_english_link_opens_in_english():
    at = run({"lang": "en"})
    assert not at.exception
    assert at.radio(key="language_choice").value == "English"


def test_shared_scheme_link_shows_one_scheme_with_documents_and_date():
    at = run({"scheme": "pm-kisan", "lang": "en"})
    assert not at.exception
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "Last checked against official sources" in text
    assert not at.tabs  # only the one scheme, not the full screening page
    assert any("PM-KISAN" in s.value for s in at.subheader)


def test_web_search_button_appears_after_no_match_and_shows_unreviewed_label(monkeypatch):
    import app.chat_service as chat_service
    import app.web_tier as web_tier
    from app.models import ChatResponse

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(chat_service, "answer_catalog_question",
                        lambda *a, **k: ChatResponse(answer="not in catalog", citations=[], scheme_ids=[]))
    monkeypatch.setattr(web_tier, "search_official_web", lambda q, lang=None, client=None: web_tier.WebAnswer(
        label="official_found", answer="Official info here.", backed=1, total=1,
        sources=[web_tier.WebSource(title="rajasthan.gov.in", url="https://rajasthan.gov.in/x", domain="rajasthan.gov.in", official=True)]))

    at = run({"lang": "en"})
    at.chat_input[0].set_value("tell me about the imaginary scheme").run()
    assert not at.exception
    button = next(b for b in at.button if "official government websites" in b.label)
    button.click().run()
    assert not at.exception
    text = " ".join(w.value for w in at.warning)
    assert "Unreviewed" in text
    assert any("rajasthan.gov.in" in m.value for m in at.markdown)


def test_unknown_scheme_link_is_a_clean_message():
    at = run({"scheme": "does-not-exist", "lang": "en"})
    assert not at.exception
    assert at.error


def test_home_has_four_tabs_with_chat_first_and_example_questions():
    at = run({"lang": "en"})
    assert not at.exception
    assert len(at.tabs) == 4
    assert "Ask" in at.tabs[0].label
    examples = [b for b in at.button if b.key and b.key.startswith("example_")]
    assert len(examples) == 4


def test_clicking_an_example_question_gets_an_answer(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("NERD_SKIP_DOTENV", "1")
    at = run({"lang": "en"})
    next(b for b in at.button if b.key == "example_0").click().run()
    assert not at.exception
    assert any("PM-KISAN" in (m.value or "") for m in at.markdown)  # the offline answer names the scheme


def test_catalog_search_filters_and_details_opens_the_scheme():
    at = run({"lang": "en"})
    at.text_input(key="catalog_search").set_value("farm pond").run()
    assert not at.exception
    details = [b for b in at.button if b.key and b.key.startswith("details_")]
    assert 1 <= len(details) < 19
    details[0].click().run()
    assert not at.exception
    assert not at.tabs  # now on the single-scheme page

