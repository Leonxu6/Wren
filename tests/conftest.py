"""公共测试夹具。默认强制 fake 模式 —— 测试绝不真调外部 API。"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from wren.model.base import ChatMessage


@pytest.fixture(autouse=True)
def _restore_environ() -> Iterator[None]:
    """`wren` CLI 的 home.activate / 向导会直接写 os.environ:每个测试后整份还原,互不串味。"""
    saved = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(saved)


@pytest.fixture(autouse=True)
def _force_fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """所有测试默认离线 fake;删掉 .env 注入的真实 key,避免误调 API。
    并把全局 world/ 指向 tmp —— life-sim 会写 today.md,测试绝不污染真实仓库 world/。
    """

    monkeypatch.setenv("WREN_FAKE_MODEL", "1")
    monkeypatch.delenv("WREN_API_KEY", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("WREN_ALLOW_DEV_METRICS_SALT", "1")
    monkeypatch.setenv("WREN_WORLD_ROOT", str(tmp_path / "world"))
    # `wren` CLI 的家(~/.wren):测试绝不读写真实 home 里的 config.env / 对话
    monkeypatch.setenv("WREN_HOME", str(tmp_path / "wren-home"))
    for key in ("WREN_PACE", "WREN_REPLY_DELAY_SCALE", "WREN_PROVIDER", "WREN_XRAY"):
        monkeypatch.delenv(key, raising=False)

@pytest.fixture
def data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "users"
    monkeypatch.setenv("WREN_DATA_ROOT", str(root))
    return root


@pytest.fixture
def world_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """隔离的全局 world/ root(与 autouse _force_fake 同一 tmp_path);需检视/种 today 的测试用。"""
    root = tmp_path / "world"
    monkeypatch.setenv("WREN_WORLD_ROOT", str(root))
    return root


@pytest.fixture
def last_user_text() -> Callable[[list[ChatMessage]], str]:
    """从一组 messages 里取最后一条 user 内容(写 responder 用)。"""

    def _get(messages: list[ChatMessage]) -> str:
        for m in reversed(messages):
            if m.role == "user":
                return m.content
        return ""

    return _get


@pytest.fixture
def make_tg() -> Callable[..., tuple[Any, Any]]:
    """造 mock Telegram (update, context);不连真服务器。"""

    def _make(text: str = "hi", chat_id: int = 555) -> tuple[Any, Any]:
        update = MagicMock()
        update.effective_chat.id = chat_id
        update.message.text = text
        context = MagicMock()
        context.bot.send_message = AsyncMock()
        context.bot.send_chat_action = AsyncMock()
        context.chat_data = {}
        context.job_queue = None  # 降级:on_message 直接处理
        return update, context

    return _make
