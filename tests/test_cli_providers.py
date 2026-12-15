"""服务商预设:env 里现成的 key、现场查模型、连通失败时说人话。"""

from __future__ import annotations

from typing import Any

import httpx
import openai
import pytest

from wren.cli import providers


def test_provider_lookup_and_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    assert providers.by_key("deepseek").chat_model == "deepseek-v4-flash"
    assert providers.by_key("nope").key == "custom"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "  sk-env-key  ")
    assert providers.key_from_env(providers.by_key("deepseek")) == ("DEEPSEEK_API_KEY", "sk-env-key")
    assert providers.key_from_env(providers.by_key("ollama")) is None


def test_order_models_puts_recommended_first() -> None:
    got = providers.order_models(["a", "deepseek-v4-pro", "deepseek-v4-flash"], "deepseek-v4-flash", "missing")
    assert got == ["deepseek-v4-flash", "a", "deepseek-v4-pro"]


def test_list_models_keeps_chat_models_and_survives_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Models:
        def __init__(self, fail: bool) -> None:
            self.fail = fail

        def list(self) -> list[Any]:
            if self.fail:
                raise RuntimeError("no /models here")
            ids = ["gpt-x", "text-embedding-3", "whisper-1", "gpt-x", "o-mini"]
            return [type("M", (), {"id": i})() for i in ids]

    class _Client:
        fail = False

        def __init__(self, **_kw: Any) -> None:
            self.models = _Models(_Client.fail)

    monkeypatch.setattr(providers, "OpenAI", _Client)
    assert providers.list_models("https://x/v1", "k") == ["gpt-x", "o-mini"]
    _Client.fail = True
    assert providers.list_models("https://x/v1", "k") == []


def test_short_error_explains_auth_and_missing_model() -> None:
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    unauthorized = openai.AuthenticationError(
        "Incorrect API key", response=httpx.Response(401, request=req), body=None
    )
    assert "rejected (401)" in providers._short_error(unauthorized)
    missing = openai.NotFoundError("model not found", response=httpx.Response(404, request=req), body=None)
    assert "(404)" in providers._short_error(missing)


