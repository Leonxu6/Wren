"""模型服务商预设 + 现场查可用模型 + 真打一通连通测试。

Wren 只认 OpenAI 兼容接口(model/openai_compat.py),所以「换供应商」= 换 base_url / key / model。
预设只是省得手填;模型名以服务商 `/models` 现场返回的为准(名字会变,写死会过期)。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from openai import OpenAI

from ..model.base import ChatMessage
from ..model.openai_compat import OpenAICompatModel


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    hint: str
    base_url: str
    key_envs: tuple[str, ...] = ()  # 环境里已有就直接提议复用(OpenClaw 同款)
    key_url: str = ""
    chat_model: str = ""  # 推荐的聊天模型(Step1 / Step2)
    strong_model: str = ""  # 推荐的夜结算 / 判官模型(留空 = 同聊天模型)
    needs_key: bool = True


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        "deepseek", "DeepSeek", "recommended · what her voice is tuned and tested on",
        "https://api.deepseek.com", ("DEEPSEEK_API_KEY",), "https://platform.deepseek.com/api_keys",
        "deepseek-v4-flash", "deepseek-v4-pro",
    ),
    Provider(
        "openai", "OpenAI", "", "https://api.openai.com/v1", ("OPENAI_API_KEY",),
        "https://platform.openai.com/api-keys",
    ),
    Provider(
        "anthropic", "Anthropic", "Claude, through its OpenAI-compatible endpoint",
        "https://api.anthropic.com/v1/", ("ANTHROPIC_API_KEY",),
        "https://console.anthropic.com/settings/keys", "claude-haiku-5-5", "claude-sonnet-5-5",
    ),
    Provider(
        "openrouter", "OpenRouter", "one key, many models", "https://openrouter.ai/api/v1",
        ("OPENROUTER_API_KEY",), "https://openrouter.ai/keys",
    ),
    Provider(
        "ollama", "Ollama", "local models on this machine · no key", "http://localhost:11434/v1",
        key_url="https://ollama.com/download", needs_key=False,
    ),
    Provider("custom", "Another OpenAI-compatible endpoint", "you give the base URL", ""),
)

_NOT_CHAT = ("embed", "whisper", "tts", "dall-e", "image", "moderation", "audio", "realtime",
             "transcribe", "rerank", "search", "vision-preview")


def by_key(key: str) -> Provider:
    for p in PROVIDERS:
        if p.key == key:
            return p
    return PROVIDERS[-1]


def key_from_env(provider: Provider) -> tuple[str, str] | None:
    """环境里已有这家的 key → (变量名, 值)。只读本进程 env,不翻文件。"""
    for name in provider.key_envs:
        value = os.environ.get(name, "").strip()
        if value:
            return name, value
    return None


def list_models(base_url: str, api_key: str, *, timeout: float = 10.0) -> list[str]:
    """服务商的 `/models`;拿不到(有的端点不开放)→ 空列表,由调用方让用户手填。"""
    client = OpenAI(base_url=base_url, api_key=api_key or "none", timeout=timeout, max_retries=0)
    try:
        ids = [m.id for m in client.models.list()]
    except Exception:  # noqa: BLE001 — 查不到不是错误:退回手填
        return []
    return sorted({i for i in ids if not any(bad in i.lower() for bad in _NOT_CHAT)})


def order_models(available: list[str], *preferred: str) -> list[str]:
    """推荐的排前面(若服务商确实有),其余按名字。"""
    first = [m for m in preferred if m and m in available]
    return first + [m for m in available if m not in first]


@dataclass(frozen=True)
class Ping:
    ok: bool
    latency_s: float
    error: str = ""


def ping(base_url: str, api_key: str, model: str, *, timeout: float = 60.0) -> Ping:
    """真打一通最小的对话请求(与她聊天走同一个适配器,参数兼容逻辑一并验证)。"""
    m = OpenAICompatModel(
        name="setup-check", base_url=base_url, api_key=api_key or "none", model=model,
        default_max_tokens=64, timeout=timeout,
    )
    started = time.monotonic()
    try:
        m.complete([ChatMessage(role="user", content="Reply with the single word: ok")], temperature=0.0)
    except Exception as e:  # noqa: BLE001 — 失败原因原样给用户看
        return Ping(False, time.monotonic() - started, _short_error(e))
    return Ping(True, time.monotonic() - started)


def _short_error(e: Exception) -> str:
    text = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    status = getattr(e, "status_code", None)
    if status == 401:
        return "the key was rejected (401) — check it and try again"
    if status == 404:
        return f"model or endpoint not found (404): {text[:120]}"
    return text[:160]
