"""openai 兼容真实适配器(DeepSeek 等)。base_url/api_key/model 由 config 注入。

注:DeepSeek V4 是推理模型(usage 含 reasoning_tokens),max_tokens 要留足。
最终答案读 message.content;思维链(若有)在 reasoning_content,我们不消费。

不同供应商对参数的容忍度不同:有的推理模型拒收 `max_tokens`(要 `max_completion_tokens`)、
拒收非默认 `temperature`、或不支持 `response_format`。遇到这类 400 就按报错调整参数重试,
并记住调整(同一实例后续调用直接用对的参数)—— 换供应商仍是改 .env、零代码。

JSON 模式偶尔只回空白(DeepSeek 文档原话:may occasionally return empty content;
2026-12 实测同一个 Step2 请求 12 次里 4 次只回空格)。空白不是她的决定,是供应商抽风:
要 JSON 却拿到空白就原样再问,最多 _BLANK_JSON_RETRIES 次,不让她的回复凭空消失。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, cast

from openai import BadRequestError, OpenAI

from .base import ChatMessage, ChatResult, ResponseFormat

if TYPE_CHECKING:
    from openai.types.chat import ChatCompletionMessageParam

_MAX_ADAPTATIONS = 3
_BLANK_JSON_RETRIES = 2


class OpenAICompatModel:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        default_max_tokens: int = 2048,
        timeout: float | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self._default_max_tokens = default_max_tokens
        client_kwargs: dict[str, Any] = {"base_url": base_url, "api_key": api_key}
        if timeout is not None:
            client_kwargs["timeout"] = timeout
        self._client = OpenAI(**client_kwargs)
        self._token_param = "max_tokens"
        self._dropped: set[str] = set()  # 该端点不认、已学会不再发送的参数

    def _adapt(self, error: BadRequestError) -> bool:
        """按 400 报错调整参数。能调整 → True(调用方重试);认不出 → False(原样抛)。"""
        msg = str(error).lower()
        if self._token_param == "max_tokens" and "max_completion_tokens" in msg:
            self._token_param = "max_completion_tokens"
            return True
        for param in ("temperature", "response_format", "seed"):
            if param in msg and param not in self._dropped:
                self._dropped.add(param)
                return True
        return False

    def complete(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: ResponseFormat = "text",
        seed: int | None = None,
    ) -> ChatResult:
        oai_messages = cast(
            "list[ChatCompletionMessageParam]",
            [{"role": m.role, "content": m.content} for m in messages],
        )
        start = time.monotonic()
        for _ in range(_BLANK_JSON_RETRIES + 1):
            resp = self._create(oai_messages, temperature, max_tokens, response_format, seed)
            text = resp.choices[0].message.content or ""
            if text.strip() or response_format != "json":
                break
        latency_ms = int((time.monotonic() - start) * 1000)
        usage = resp.usage
        return ChatResult(
            text=text,
            model=self.model,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            latency_ms=latency_ms,
        )

    def _create(
        self,
        messages: list[ChatCompletionMessageParam],
        temperature: float,
        max_tokens: int | None,
        response_format: ResponseFormat,
        seed: int | None,
    ) -> Any:
        """发一次请求;端点拒收某个参数(400)就按报错调整后重发。"""
        for attempt in range(_MAX_ADAPTATIONS + 1):
            # 只在需要时带 response_format/seed,避开 SDK 重载里 NotGiven/Omit 的版本差异
            extra: dict[str, Any] = {self._token_param: max_tokens or self._default_max_tokens}
            if "temperature" not in self._dropped:
                extra["temperature"] = temperature
            if response_format == "json" and "response_format" not in self._dropped:
                extra["response_format"] = {"type": "json_object"}
            if seed is not None and "seed" not in self._dropped:
                extra["seed"] = seed
            try:
                return self._client.chat.completions.create(model=self.model, messages=messages, **extra)
            except BadRequestError as e:
                if attempt >= _MAX_ADAPTATIONS or not self._adapt(e):
                    raise
        raise AssertionError("unreachable")  # 循环要么 return 要么 raise
