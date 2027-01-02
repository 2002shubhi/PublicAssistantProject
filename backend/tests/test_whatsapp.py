import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.main import app
from app.routes import whatsapp

client = TestClient(app)
BODY = json.dumps({"entry": [{"changes": [{"value": {"messages": [
    {"id": "m1", "from": "910000000000", "type": "text", "text": {"body": "What documents do I need for PM-KISAN?"}}]}}]}]}).encode()


def _configure(monkeypatch):
    for name in whatsapp.SETTINGS:
        monkeypatch.setenv(name, "secret")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sent = []
    monkeypatch.setattr(whatsapp, "send", lambda to, text: sent.append((to, text)))
    whatsapp._seen.clear()
    return sent


def _post(signature=None):
    signature = signature or "sha256=" + hmac.new(b"secret", BODY, hashlib.sha256).hexdigest()
    return client.post("/api/whatsapp", content=BODY, headers={"X-Hub-Signature-256": signature})


def test_off_until_configured(monkeypatch):
    for name in whatsapp.SETTINGS:
        monkeypatch.delenv(name, raising=False)
    assert _post().status_code == 403


def test_only_signed_messages_are_answered_once(monkeypatch):
    sent = _configure(monkeypatch)
    assert _post("sha256=wrong").status_code == 403 and sent == []
    assert _post().status_code == 200 and _post().status_code == 200
    assert len(sent) == 1 and "PM-KISAN" in sent[0][1] and "181" in sent[0][1]


def test_meta_verification(monkeypatch):
    _configure(monkeypatch)
    ok = client.get("/api/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "secret", "hub.challenge": "42"})
    assert ok.text == "42"
    assert client.get("/api/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "no"}).status_code == 403
