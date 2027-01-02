"""WhatsApp (Meta Cloud API) connector: text questions in, catalog-grounded answers out.

Off unless WHATSAPP_VERIFY_TOKEN, WHATSAPP_APP_SECRET, WHATSAPP_TOKEN and WHATSAPP_PHONE_ID are all set.
Message text and phone numbers are never written to the log, and nothing is stored beyond recent message ids.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
from collections import OrderedDict

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from ..chat_service import answer_catalog_question
from ..models import Language
from ..offline_answer import answer_offline, llm_configured
from ..privacy import redact
from ..usage_limits import DAILY

router = APIRouter()
logger = logging.getLogger(__name__)
SETTINGS = ("WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID")
MAX_REPLY = 3500
FOOTER = {
    Language.en: "Not an official government service. Please confirm at the office or website. For complaints call 181.",
    Language.hi: "यह सरकारी सेवा नहीं है। कृपया कार्यालय या वेबसाइट पर पुष्टि करें। शिकायत के लिए 181 पर कॉल करें।",
}
TEXT_ONLY = "अभी केवल लिखे हुए संदेश समझे जाते हैं। Please send your question as text."
_seen: OrderedDict[str, None] = OrderedDict()  # Meta repeats a delivery until it gets an answer


def configured() -> bool:
    return all(os.getenv(name) for name in SETTINGS)


def signature_ok(body: bytes, header: str) -> bool:
    secret = os.getenv("WHATSAPP_APP_SECRET", "")
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(expected.encode(), header.encode())


def reply_for(text: str) -> str:
    question = redact(text.strip())[0][:1000]
    language = Language.hi if re.search(r"[\u0900-\u097F]", question) else Language.en
    response = None
    if llm_configured() and DAILY.try_use():
        try:
            response = answer_catalog_question(question, language=language)
        except Exception:  # provider problem: the catalog still answers
            logger.warning("AI answer failed for a WhatsApp message")
    if response is None:
        response = answer_offline(question, language=language)
    answer = re.sub(r"\s*\[(?:sources?|स्रोत)\s*:[^\]]*\]", "", response.answer).replace("**", "*")
    links = "\n".join(dict.fromkeys(citation.url for citation in response.citations[:3]))
    tail = "\n\n".join(part for part in (links, FOOTER[language]) if part)
    return f"{answer[: MAX_REPLY - len(tail) - 2]}\n\n{tail}"


def send(to: str, text: str) -> None:
    version = os.getenv("WHATSAPP_API_VERSION", "v21.0")
    try:
        httpx.post(
            f"https://graph.facebook.com/{version}/{os.environ['WHATSAPP_PHONE_ID']}/messages",
            headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
            timeout=20,
        ).raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("WhatsApp reply could not be sent (%s)", type(exc).__name__)


def handle(message: dict) -> None:
    body = (message.get("text") or {}).get("body", "")
    send(message["from"], reply_for(body) if message.get("type") == "text" and body.strip() else TEXT_ONLY)


def messages_in(payload: dict):
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            yield from change.get("value", {}).get("messages", [])


@router.get("/whatsapp")
def verify(request: Request) -> Response:
    query = request.query_params
    token = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if configured() and query.get("hub.mode") == "subscribe" and hmac.compare_digest(
            query.get("hub.verify_token", "").encode(), token.encode()):
        return Response(query.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@router.post("/whatsapp")
async def receive(request: Request, tasks: BackgroundTasks) -> dict[str, str]:
    body = await request.body()
    if not configured() or not signature_ok(body, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(403)
    for message in messages_in(json.loads(body)):
        key = message.get("id", "")
        if not message.get("from") or key in _seen:
            continue
        _seen[key] = None
        while len(_seen) > 500:
            _seen.popitem(last=False)
        tasks.add_task(handle, message)  # answer after replying to Meta, which waits only a few seconds
    return {"status": "ok"}
