from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from ..models import Language
from ..speech_service import (
    AudioTooLargeError,
    SpeechUnavailableError,
    UnsupportedAudioError,
    synthesize_text,
    transcribe_audio,
)

router = APIRouter(tags=["speech"])


@router.post("/speech/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: Language = Form(Language.en),
) -> dict[str, str]:
    try:
        transcript = transcribe_audio(await audio.read(), audio.content_type or "", language)
        return {"transcript": transcript}
    except AudioTooLargeError as exc:
        raise HTTPException(status_code=413, detail="Audio is too large") from exc
    except UnsupportedAudioError as exc:
        raise HTTPException(status_code=415, detail="Unsupported audio format") from exc
    except SpeechUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Speech service is temporarily unavailable") from exc


@router.post("/speech/synthesize")
def synthesize(text: str = Form(...), language: Language = Form(Language.en)) -> Response:
    try:
        return Response(content=synthesize_text(text, language), media_type="audio/wav")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Speech service is temporarily unavailable") from exc
