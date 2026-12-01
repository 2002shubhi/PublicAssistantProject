import json
from types import SimpleNamespace

import pytest

from app.chat_service import ChatUnavailableError, answer_catalog_question
from app.models import ApplicantProfile


class FakeAnthropicMessages:
    def __init__(self, extraction=None, answer="PMUY provides connection support [source:pmuy-current]."):
        self.responses = [json.dumps(extraction or {"updates": {}, "cleared_fields": []}), answer]
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.responses.pop(0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])


class FakeAnthropicClient:
    def __init__(self, extraction=None, answer="PMUY provides connection support [source:pmuy-current]."):
        self.messages = FakeAnthropicMessages(extraction, answer)


class FakeGeminiModels:
    def __init__(self, extraction=None, answer="PMUY provides connection support [source:pmuy-current]."):
        self.responses = [json.dumps(extraction or {"updates": {}, "cleared_fields": []}), answer]
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self.responses.pop(0))


class FakeGeminiClient:
    def __init__(self, extraction=None, answer="PMUY provides connection support [source:pmuy-current]."):
        self.models = FakeGeminiModels(extraction, answer)


def test_anthropic_uses_structured_extraction_prompt_cache_and_citations():
    client = FakeAnthropicClient()
    result = answer_catalog_question("What benefits does PMUY provide?", client=client, provider="anthropic")
    extraction_call, answer_call = client.messages.calls
    assert extraction_call["cache_control"] == {"type": "ephemeral"}
    assert extraction_call["output_config"]["format"]["type"] == "json_schema"
    assert answer_call["model"] == "claude-opus-4-7"
    assert "GROUNDED EVIDENCE" in answer_call["messages"][-1]["content"]
    assert result.scheme_ids[0] == "pmuy"
    assert [citation.source_id for citation in result.citations] == ["pmuy-current"]


def test_gemini_extracts_farmer_profile_and_runs_deterministic_screening():
    client = FakeGeminiClient({"updates": {"resident_state": "Rajasthan", "is_farmer": True}, "cleared_fields": []})
    result = answer_catalog_question("I live in Rajasthan and I am a farmer. What may apply?", client=client, provider="gemini")
    extraction_call, answer_call = client.models.calls
    assert extraction_call["config"].response_mime_type == "application/json"
    assert extraction_call["config"].response_json_schema
    assert answer_call["model"] == "gemini-3.5-flash-lite"
    assert result.profile.resident_state == "Rajasthan"
    assert result.profile.is_farmer is True
    assert set(result.changed_fields) == {"resident_state", "is_farmer"}
    assert result.screening_results
    assert all(result.scheme_id for result in result.screening_results)


def test_profile_is_merged_overwritten_and_cleared():
    previous = ApplicantProfile(resident_state="Rajasthan", age=40, is_farmer=True)
    client = FakeGeminiClient({"updates": {"age": 41}, "cleared_fields": ["is_farmer"]})
    result = answer_catalog_question("I am 41; forget that I am a farmer", profile=previous, client=client, provider="gemini")
    assert result.profile.resident_state == "Rajasthan"
    assert result.profile.age == 41
    assert result.profile.is_farmer is None
    assert set(result.changed_fields) == {"age", "is_farmer"}


def test_deterministic_pm_kisan_match_equals_existing_evaluator():
    profile = ApplicantProfile(resident_state="Rajasthan", owns_cultivable_land=True, has_pmkisan_exclusion=False)
    client = FakeGeminiClient()
    result = answer_catalog_question("Which schemes may apply?", profile=profile, client=client, provider="gemini")
    pm_kisan = next(item for item in result.screening_results if item.scheme_id == "pm-kisan")
    assert pm_kisan.decision.value == "potentially_eligible"


def test_unknown_citation_marker_is_not_exposed():
    result = answer_catalog_question("What benefits does PMUY provide?", client=FakeGeminiClient(answer="Answer [source:fake]."), provider="gemini")
    assert result.citations == []


def test_irrelevant_question_only_calls_extraction():
    client = FakeGeminiClient()
    result = answer_catalog_question("What is the weather on Mars?", client=client, provider="gemini")
    assert result.scheme_ids == []
    assert len(client.models.calls) == 1


def test_missing_gemini_configuration_is_controlled(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ChatUnavailableError):
        answer_catalog_question("I am a farmer")


def test_missing_anthropic_configuration_is_controlled(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ChatUnavailableError):
        answer_catalog_question("I am a farmer")


def test_unknown_provider_is_controlled():
    with pytest.raises(ChatUnavailableError):
        answer_catalog_question("I am a farmer", client=FakeGeminiClient(), provider="unknown")
