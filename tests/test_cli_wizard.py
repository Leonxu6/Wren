"""配置向导:每条路都走得通(脚本化的提问者,不碰终端、不调真模型)。"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from wren.cli import home, wizard
from wren.cli.prompter import Option
from wren.cli.providers import Ping


class _Spin:
    def __init__(self, log: list[str]) -> None:
        self.log = log

    def succeed(self, text: str) -> None:
        self.log.append(f"ok: {text}")

    def fail(self, text: str) -> None:
        self.log.append(f"fail: {text}")

    def update(self, text: str) -> None:
        pass


class ScriptedPrompter:
    """按问题标题里的关键字给答案;问到没准备的问题就让测试失败。"""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = {k: (list(v) if isinstance(v, list) else [v]) for k, v in answers.items()}
        self.asked: list[str] = []
        self.log: list[str] = []
        self.options: dict[str, list[Option[Any]]] = {}

    def _next(self, title: str) -> Any:
        self.asked.append(title)
        for key, queue in self.answers.items():
            if key in title:
                return queue.pop(0) if len(queue) > 1 else queue[0]
        raise AssertionError(f"unexpected question: {title!r}")

    def select(self, title: str, options: list[Option[Any]], *, default: int = 0, hint: str = "") -> Any:
        self.options[title] = options
        want = self._next(title)
        for o in options:
            if o.value == want or getattr(o.value, "key", None) == want:
                return o.value
        raise AssertionError(f"{want!r} is not an option for {title!r}")

    def confirm(self, title: str, **_kw: Any) -> bool:
        return bool(self._next(title))

    def text(self, title: str, **_kw: Any) -> str:
        return str(self._next(title))

    @contextmanager
    def spinner(self, message: str) -> Iterator[_Spin]:
        yield _Spin(self.log)

    def intro(self, title: str) -> None:
        self.log.append(f"intro: {title}")

    def outro(self, text: str) -> None:
        self.log.append(f"outro: {text}")

    def note(self, title: str, lines: list[str]) -> None:
        self.log.append(f"note: {title}")

    def done(self, title: str, answer: str = "") -> None:
        self.log.append(f"done: {title} {answer}")

    def warn(self, text: str) -> None:
        self.log.append(f"warn: {text}")

    def bar(self, text: str = "", color: str = "") -> None:
        pass


@pytest.fixture
def offline_provider(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    def setup(models: list[str] | None = None, pings: list[Ping] | None = None) -> None:
        monkeypatch.setattr(wizard, "list_models", lambda *_a, **_k: list(models or []))
        queue = list(pings or [Ping(True, 0.4)])
        monkeypatch.setattr(wizard, "ping", lambda *_a, **_k: queue.pop(0) if len(queue) > 1 else queue[0])

    return setup


def test_wizard_stops_for_under_18_and_saves_nothing(offline_provider: Callable[..., None]) -> None:
    offline_provider()
    p = ScriptedPrompter({"18 or older": False})
    assert wizard.run(p, first_run=True) is False  # type: ignore[arg-type]
    assert not home.config_path().exists()
    assert "outro: Then she's not for you yet." in p.log


def test_wizard_first_run_deepseek_happy_path(offline_provider: Callable[..., None]) -> None:
    offline_provider(models=["deepseek-v4-pro", "deepseek-v4-flash"])
    p = ScriptedPrompter(
        {
            "18 or older": True,
            "Which model should run her": "deepseek",
            "API key": "sk-test-0123456789",
            "Which model?": "deepseek-v4-flash",
            "How should her replies arrive": "quick",
        }
    )
    assert wizard.run(p, first_run=True) is True  # type: ignore[arg-type]
    cfg = home.read_config()
    assert cfg["WREN_PROVIDER"] == "deepseek"
    assert cfg["WREN_BASE_URL"] == "https://api.deepseek.com"
    assert cfg["WREN_MODEL"] == "deepseek-v4-flash"
    assert cfg["WREN_SETTLEMENT_MODEL"] == "deepseek-v4-pro"  # 夜里那次用强档
    assert cfg["WREN_PACE"] == "quick"
    assert os.environ["WREN_MODEL"] == "deepseek-v4-flash"  # 存完立刻生效
    assert os.environ["WREN_REPLY_DELAY_SCALE"] == "0.1"
    assert "outro: All set. She doesn't know you yet." in p.log


def test_wizard_still_recommends_her_model_when_the_list_leaves_it_out(
    offline_provider: Callable[..., None],
) -> None:
    offline_provider(models=["deepseek-flash", "deepseek-v4-pro"])  # DeepSeek 2026-12 的真实列表
    p = ScriptedPrompter(
        {
            "18 or older": True,
            "Which model should run her": "deepseek",
            "API key": "sk-test-0123456789",
            "Which model?": "deepseek-v4-flash",
            "How should her replies arrive": "real",
        }
    )
    assert wizard.run(p, first_run=True) is True  # type: ignore[arg-type]
    first = p.options["Which model?"][0]
    assert (first.value, first.hint) == ("deepseek-v4-flash", "recommended")
    assert "ok: 3 models available" in p.log  # 数的是真能选的那几个
    cfg = home.read_config()
    assert cfg["WREN_MODEL"] == "deepseek-v4-flash"
    assert cfg["WREN_SETTLEMENT_MODEL"] == "deepseek-v4-pro"


def test_wizard_retries_after_a_failed_ping(offline_provider: Callable[..., None]) -> None:
    offline_provider(pings=[Ping(False, 0.1, "the key was rejected (401)"), Ping(True, 0.3)])
    p = ScriptedPrompter(
        {
            "Which model should run her": "openai",
            "API key": ["sk-wrong-000000", "sk-right-111111"],
            "Model id": "gpt-test",
            "What now": "key",
            "How should her replies arrive": "real",
        }
    )
    assert wizard.run(p, first_run=False) is True  # type: ignore[arg-type]
    cfg = home.read_config()
    assert cfg["WREN_API_KEY"] == "sk-right-111111"
    assert cfg["WREN_SETTLEMENT_MODEL"] == "gpt-test"  # 没有推荐强档 → 同一个模型
    assert any(line.startswith("fail: the key was rejected") for line in p.log)


def test_wizard_ollama_needs_no_key(offline_provider: Callable[..., None]) -> None:
    offline_provider(models=["llama3.3"])
    p = ScriptedPrompter(
        {
            "Which model should run her": "ollama",
            "Which model?": "llama3.3",
            "How should her replies arrive": "real",
        }
    )
    assert wizard.run(p, first_run=False) is True  # type: ignore[arg-type]
    assert not any("API key" in q for q in p.asked)
    assert home.read_config()["WREN_BASE_URL"] == "http://localhost:11434/v1"


def test_wizard_offers_to_keep_the_saved_key(offline_provider: Callable[..., None]) -> None:
    home.write_config({"WREN_PROVIDER": "deepseek", "WREN_API_KEY": "sk-saved-99999999", "WREN_MODEL": "m"})
    offline_provider(models=[])
    p = ScriptedPrompter(
        {
            "Which model should run her": "deepseek",
            "Keep the DeepSeek key": True,
            "Model id": "deepseek-v4-flash",
            "How should her replies arrive": "real",
        }
    )
    assert wizard.run(p, first_run=False) is True  # type: ignore[arg-type]
    assert home.read_config()["WREN_API_KEY"] == "sk-saved-99999999"
    assert not any(q.endswith("API key") for q in p.asked)
