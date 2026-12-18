from app.models import Language
from app.offline_answer import answer_offline, llm_configured


def test_offline_answer_names_the_scheme_and_cites_source():
    response = answer_offline("What benefits does PMUY provide?")
    assert "Ujjwala" in response.answer
    assert response.scheme_ids[0] == "pmuy"
    assert response.citations and response.citations[0].url.startswith("http")
    assert "not an eligibility decision" in response.answer


def test_offline_answer_in_hindi_uses_hindi_text():
    response = answer_offline("उज्ज्वला योजना के क्या लाभ हैं?", Language.hi)
    assert "उज्ज्वला" in response.answer
    assert response.scheme_ids[0] == "pmuy"


def test_offline_answer_says_so_when_nothing_matches():
    response = answer_offline("What is the weather on Mars?")
    assert response.scheme_ids == []
    assert "could not find" in response.answer


def test_llm_configured_follows_environment(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert llm_configured("gemini") is False
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert llm_configured("gemini") is True
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm_configured("anthropic") is False
