"""OpenAI 兼容适配器:端点拒收某些参数时按报错调整并记住(换供应商零代码)。不连网,全用假 client。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from openai import BadRequestError

from wren.model.base import ChatMessage
from wren.model.openai_compat import OpenAICompatModel


def _bad_request(msg: str) -> BadRequestError:
    req = httpx.Request("POST", "https://example.test/v1/chat/completions")
    return BadRequestError(msg, response=httpx.Response(400, request=req), body=None)


def _ok(text: str = "ok") -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))], usage=None
    )


class _FakeCompletions:
    def __init__(self, reject: list[str], replies: list[str] | None = None) -> None:
        self.reject = list(reject)  # 依次抛出的 400 文案
        self.replies = list(replies or [])  # 依次返回的正文(用完后一律 "ok")
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.reject:
            raise _bad_request(self.reject.pop(0))
        return _ok(self.replies.pop(0) if self.replies else "ok")


def _model(fake: _FakeCompletions) -> OpenAICompatModel:
    m = OpenAICompatModel(name="t", base_url="https://example.test/v1", api_key="k", model="m")
    m._client = SimpleNamespace(chat=SimpleNamespace(completions=fake))  # type: ignore[assignment]
    return m


_MSGS = [ChatMessage(role="user", content="hi")]


def test_switches_to_max_completion_tokens_and_remembers() -> None:
    fake = _FakeCompletions(
        ["Unsupported parameter: 'max_tokens' is not supported with this model. "
         "Use 'max_completion_tokens' instead."]
    )
    m = _model(fake)
    assert m.complete(_MSGS, max_tokens=64).text == "ok"
    assert "max_tokens" in fake.calls[0] and "max_completion_tokens" not in fake.calls[0]
    assert fake.calls[1]["max_completion_tokens"] == 64 and "max_tokens" not in fake.calls[1]
    m.complete(_MSGS)  # 记住了:第三次直接用对的参数,不再试错
    assert len(fake.calls) == 3 and "max_completion_tokens" in fake.calls[2]


def test_drops_temperature_and_response_format_when_rejected() -> None:
    fake = _FakeCompletions(
        ["Unsupported value: 'temperature' does not support 0.8 with this model.",
         "Invalid parameter: 'response_format' of type 'json_object' is not supported."]
    )
    m = _model(fake)
    m.complete(_MSGS, temperature=0.8, response_format="json")
    last = fake.calls[-1]
    assert "temperature" not in last and "response_format" not in last
    assert len(fake.calls) == 3


def test_unrelated_bad_request_is_raised_without_retry() -> None:
    fake = _FakeCompletions(["This model's maximum context length is 8192 tokens."])
    with pytest.raises(BadRequestError):
        _model(fake).complete(_MSGS)
    assert len(fake.calls) == 1


def test_blank_json_answers_are_asked_again() -> None:
    fake = _FakeCompletions([], replies=["   \n   ", "  ", '{"messages": ["which one"]}'])
    out = _model(fake).complete(_MSGS, response_format="json")
    assert out.text == '{"messages": ["which one"]}'
    assert len(fake.calls) == 3


def test_blank_json_gives_up_after_a_few_tries() -> None:
    fake = _FakeCompletions([], replies=[" "] * 10)
    assert _model(fake).complete(_MSGS, response_format="json").text.strip() == ""
    assert len(fake.calls) == 3  # 1 次 + 2 次重问,然后交给 pipeline 的失败路径


def test_blank_text_answers_are_not_retried() -> None:
    fake = _FakeCompletions([], replies=[""])
    assert _model(fake).complete(_MSGS).text == ""
    assert len(fake.calls) == 1
