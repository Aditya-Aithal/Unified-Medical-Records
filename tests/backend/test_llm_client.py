from unittest.mock import MagicMock, patch

import pytest

from backend import llm_client
from backend.config import settings


def _fake_resp(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = payload
    return resp


def test_gemini_model_uses_google_endpoint_and_key_header(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(settings, "LLM_MODEL", "gemini-test")
    payload = {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}
    with patch("backend.llm_client.requests.post", return_value=_fake_resp(payload)) as post:
        assert llm_client.generate_json("hi") == '{"ok": true}'
    url = post.call_args.args[0]
    assert url.startswith("https://generativelanguage.googleapis.com/") and "key=" not in url
    assert post.call_args.kwargs["headers"]["x-goog-api-key"] == "k"
    assert "Authorization" not in post.call_args.kwargs["headers"]


def test_non_gemini_model_still_uses_openai(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(settings, "LLM_MODEL", "gpt-4o-mini")
    payload = {"choices": [{"message": {"content": "{}"}}]}
    with patch("backend.llm_client.requests.post", return_value=_fake_resp(payload)) as post:
        assert llm_client.generate_json("hi") == "{}"
    assert post.call_args.args[0].startswith("https://api.openai.com/")
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer k"
