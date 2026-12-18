from __future__ import annotations

import base64
import os
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai._gaos.lib import compat_errors as genai_compat_errors

from .models import Language

MAX_AUDIO_BYTES = 5 * 1024 * 1024
SUPPORTED_AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "audio/ogg",
    "audio/mpeg",
    "audio/mp3",
    "audio/aac",
    "audio/flac",
    "audio/m4a",
    "audio/opus",
}


class SpeechUnavailableError(RuntimeError):
    pass


class UnsupportedAudioError(ValueError):
    pass


class AudioTooLargeError(ValueError):
    pass


class SpeechAdapter(Protocol):
    def transcribe(self, audio: bytes, content_type: str, language: Language) -> str: ...
    def synthesize(self, text: str, language: Language) -> bytes: ...


class GeminiSpeechAdapter:
    def __init__(self, client=None):
        if client is None and not os.getenv("GEMINI_API_KEY"):
            raise SpeechUnavailableError("Gemini audio is not configured")
        self.client = client or genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options={"api_version": "v1beta"},
        )

    def transcribe(self, audio: bytes, content_type: str, language: Language) -> str:
        instruction = (
            "इस छोटे ऑडियो में बोले गए शब्दों को ज्यों का त्यों देवनागरी हिंदी में लिखें। "
            "वास्तविक अंग्रेज़ी या हिंग्लिश शब्दों को न बदलें। केवल प्रतिलेख दें; अनुवाद, सारांश या टिप्पणी न दें।"
            if language == Language.hi
            else "Transcribe the spoken words in this short audio exactly. Preserve genuine Hindi or Hinglish code-switching. Return only the transcript, with no translation, summary, labels, or commentary."
        )
        try:
            interaction = self.client.interactions.create(
                model=os.getenv("GEMINI_AUDIO_MODEL", "gemini-4-hydrogen"),
                input=[
                    {"type": "text", "text": instruction},
                    {
                        "type": "audio",
                        "data": base64.b64encode(audio).decode("ascii"),
                        "mime_type": "audio/wav" if content_type == "audio/x-wav" else content_type,
                    },
                ],
            )
        except (genai_errors.APIError, genai_compat_errors.APIError) as exc:
            raise SpeechUnavailableError("Gemini transcription failed; verify GEMINI_API_KEY and GEMINI_AUDIO_MODEL") from exc
        transcript = (interaction.output_text or "").strip()
        if not transcript:
            raise SpeechUnavailableError("Gemini returned no transcript")
        return transcript

    def synthesize(self, text: str, language: Language) -> bytes:
        voice = os.getenv("GEMINI_TTS_VOICE_HI" if language == Language.hi else "GEMINI_TTS_VOICE_EN", "Kore")
        style = "स्पष्ट, सहज और सहायक" if language == Language.hi else "clear, calm, and helpful"
        try:
            interaction = self.client.interactions.create(
                model=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts"),
                input=[{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": text,
                        "annotations": [{"type": "speech_metadata", "style": style}],
                    }],
                }],
                response_format={"type": "audio", "mime_type": "audio/wav"},
                generation_config={"speech_config": [{"voice": voice}]},
            )
        except (genai_errors.APIError, genai_compat_errors.APIError) as exc:
            raise SpeechUnavailableError("Gemini speech generation failed; verify GEMINI_API_KEY and GEMINI_TTS_MODEL") from exc
        output_audio = interaction.output_audio
        if output_audio is None or not output_audio.data:
            raise SpeechUnavailableError("Gemini returned no audio")
        try:
            audio = base64.b64decode(output_audio.data)
        except (TypeError, ValueError) as exc:
            raise SpeechUnavailableError("Gemini returned invalid audio") from exc
        if not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
            raise SpeechUnavailableError("Gemini returned an unsupported audio format")
        return audio


def get_speech_adapter() -> SpeechAdapter:
    return GeminiSpeechAdapter()


def transcribe_audio(audio: bytes, content_type: str, language: Language, adapter: SpeechAdapter | None = None) -> str:
    # Browsers label recordings like "audio/webm;codecs=opus"; only the base type matters.
    content_type = content_type.split(";")[0].strip().lower()
    if content_type not in SUPPORTED_AUDIO_TYPES:
        raise UnsupportedAudioError(content_type)
    if len(audio) > MAX_AUDIO_BYTES:
        raise AudioTooLargeError(len(audio))
    if not audio:
        raise UnsupportedAudioError("empty audio")
    return (adapter or get_speech_adapter()).transcribe(audio, content_type, language)


def synthesize_text(text: str, language: Language, adapter: SpeechAdapter | None = None) -> bytes:
    if not text.strip() or len(text) > 3000:
        raise ValueError("Text must contain 1 to 3000 characters")
    return (adapter or get_speech_adapter()).synthesize(text, language)
