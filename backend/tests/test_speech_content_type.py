from app.models import Language
from app.speech_service import transcribe_audio


class FakeAdapter:
    def __init__(self):
        self.seen = None

    def transcribe(self, audio, content_type, language):
        self.seen = content_type
        return "ok"

    def synthesize(self, text, language):
        return b""


def test_browser_style_content_type_with_codecs_is_accepted_and_cleaned():
    adapter = FakeAdapter()
    assert transcribe_audio(b"abc", "audio/webm;codecs=opus", Language.en, adapter) == "ok"
    assert adapter.seen == "audio/webm"
