from fastapi import APIRouter, HTTPException

from ..chat_service import ChatUnavailableError, answer_catalog_question
from ..models import ChatRequest, ChatResponse

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    try:
        return answer_catalog_question(request.question, request.history, profile=request.profile, language=request.language)
    except ChatUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Scheme chat is temporarily unavailable") from exc
