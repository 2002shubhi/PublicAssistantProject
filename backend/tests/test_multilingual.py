import base64
from types import SimpleNamespace

import httpx
import pytest
from google.genai._gaos.lib import compat_errors as genai_compat_errors

from app.models import ApplicantProfile, Language
from app.repository import get_scheme, load_schemes
from app.services import evaluate_scheme
from app.speech_service import AudioTooLargeError, GeminiSpeechAdapter, MAX_AUDIO_BYTES, SpeechUnavailableError, UnsupportedAudioError, synthesize_text, transcribe_audio


class FakeSpeech:
    def transcribe(self, audio, content_type, language):
        assert language == Language.hi
        return "मैं राजस्थान का किसान हूँ"

    def synthesize(self, text, language):
        assert language == Language.hi
        return b"mp3"


def walk_descriptions(rule):
    if not rule:
        return []
    values = [rule.description] if rule.description else []
    for child in (rule.all or []) + (rule.any or []):
        values.extend(walk_descriptions(child))
    if rule.not_:
        values.extend(walk_descriptions(rule.not_))
    return values


def test_all_user_visible_catalog_text_has_hindi_drafts():
    for scheme in load_schemes():
        texts = [scheme.name, scheme.summary, *scheme.benefits, *scheme.required_documents, scheme.disclaimer, *scheme.unresolved_conditions]
        texts.extend(walk_descriptions(scheme.relevance))
        texts.extend(walk_descriptions(scheme.eligibility))
        assert all(text.hi for text in texts), scheme.id


def test_hindi_screening_preserves_decision_and_localizes_text():
    scheme = get_scheme("pm-kisan")
    profile = ApplicantProfile(resident_state="Rajasthan", owns_cultivable_land=True, has_pmkisan_exclusion=False)
    english = evaluate_scheme(scheme, profile, Language.en)
    hindi = evaluate_scheme(scheme, profile, Language.hi)
    assert hindi.decision == english.decision
    assert hindi.scheme_name == scheme.name.hi
    assert hindi.benefits != english.benefits
    assert hindi.passed[0].description != english.passed[0].description


def test_speech_adapter_locale_and_limits():
    assert transcribe_audio(b"audio", "audio/webm", Language.hi, FakeSpeech()).startswith("मैं")
    assert synthesize_text("उत्तर", Language.hi, FakeSpeech()) == b"mp3"
    try:
        transcribe_audio(b"x", "text/plain", Language.hi, FakeSpeech())
        assert False
    except UnsupportedAudioError:
        pass
    try:
        transcribe_audio(b"x" * (MAX_AUDIO_BYTES + 1), "audio/webm", Language.hi, FakeSpeech())
        assert False
    except AudioTooLargeError:
        pass


class FakeInteractions:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("response_format", {}).get("type") == "audio":
            wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"audio"
            return SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(wav).decode()))
        return SimpleNamespace(output_text="मैं किसान हूँ")


class FakeGeminiAudioClient:
    def __init__(self):
        self.interactions = FakeInteractions()


def test_gemini_audio_uses_inline_data_and_returns_wav(monkeypatch):
    client = FakeGeminiAudioClient()
    adapter = GeminiSpeechAdapter(client)
    transcript = adapter.transcribe(b"webm", "audio/webm", Language.hi)
    assert transcript == "मैं किसान हूँ"
    transcribe_call = client.interactions.calls[0]
    assert transcribe_call["input"][1]["mime_type"] == "audio/webm"
    assert base64.b64decode(transcribe_call["input"][1]["data"]) == b"webm"
    audio = adapter.synthesize("नमस्ते", Language.hi)
    synthesis_call = client.interactions.calls[1]
    assert synthesis_call["model"] == "gemini-3.8-flash-lite-tts"
    assert synthesis_call["response_format"]["mime_type"] == "audio/wav"
    assert audio.startswith(b"RIFF") and audio[8:12] == b"WAVE"


def test_gemini_compatibility_error_is_controlled():
    class FailingInteractions:
        def create(self, **kwargs):
            response = httpx.Response(400, request=httpx.Request("POST", "https://example.invalid"))
            raise genai_compat_errors.BadRequestError("invalid key", response=response, body={})

    adapter = GeminiSpeechAdapter(SimpleNamespace(interactions=FailingInteractions()))
    with pytest.raises(SpeechUnavailableError):
        adapter.transcribe(b"audio", "audio/webm", Language.en)
