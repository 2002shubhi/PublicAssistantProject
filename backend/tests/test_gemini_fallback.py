import pytest
from google.genai import errors as genai_errors

from app.chat_service import _gemini_generate


class Models:
    def __init__(self, failing, error_code=503):
        self.failing, self.error_code, self.tried = failing, error_code, []

    def generate_content(self, model, **kwargs):
        self.tried.append(model)
        if model in self.failing:
            raise genai_errors.ServerError(self.error_code, {"error": {"message": "busy"}})
        return "ok"


class Client:
    def __init__(self, models):
        self.models = models


def test_overloaded_primary_falls_back_to_backup(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "primary")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "backup-1,backup-2")
    models = Models(failing={"primary"})
    assert _gemini_generate(Client(models), contents="hi") == "ok"
    assert models.tried == ["primary", "backup-1"]


def test_all_models_busy_raises_last_error(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "a")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "b")
    with pytest.raises(genai_errors.APIError):
        _gemini_generate(Client(Models(failing={"a", "b"})), contents="hi")


def test_non_temporary_error_is_not_retried(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "a")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "b")
    models = Models(failing={"a"}, error_code=500)
    models.error_code = 500
    # 500 is temporary; use a client error code to check non-retry
    models2 = Models(failing={"a"})
    models2.error_code = 400

    def boom(model, **kwargs):
        models2.tried.append(model)
        raise genai_errors.ClientError(400, {"error": {"message": "bad"}})

    models2.generate_content = boom
    with pytest.raises(genai_errors.ClientError):
        _gemini_generate(Client(models2), contents="hi")
    assert models2.tried == ["a"]
