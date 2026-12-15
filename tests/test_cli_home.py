"""`wren` 的家:~/.wren/config.env 怎么写、谁优先、怎么在本进程生效。"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from wren import config
from wren.cli import home
from wren.cli.prompter import mask_secret


def test_write_config_is_private_and_round_trips(tmp_path: Path) -> None:
    path = home.write_config({"WREN_MODEL": "deepseek-v4-flash", "WREN_API_KEY": "sk-abc def#1"})
    assert path == home.config_path()
    assert path.is_relative_to(tmp_path)  # conftest 把 WREN_HOME 指进了 tmp
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert home.read_config() == {"WREN_MODEL": "deepseek-v4-flash", "WREN_API_KEY": "sk-abc def#1"}


def test_write_config_merges_and_empty_value_deletes() -> None:
    home.write_config({"WREN_MODEL": "a", "WREN_PACE": "real"})
    home.write_config({"WREN_PACE": "quick", "TELEGRAM_BOT_TOKEN": "1:x"})
    home.write_config({"TELEGRAM_BOT_TOKEN": ""})
    assert home.read_config() == {"WREN_MODEL": "a", "WREN_PACE": "quick"}


def test_is_configured_needs_model_and_key() -> None:
    assert not home.is_configured()
    home.write_config({"WREN_MODEL": "m"})
    assert not home.is_configured()
    home.write_config({"WREN_API_KEY": "k" * 12})
    assert home.is_configured()


def test_activate_fills_env_but_real_env_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    home.write_config({"WREN_MODEL": "from-file", "WREN_API_KEY": "file-key-123", "WREN_PACE": "quick"})
    monkeypatch.setenv("WREN_MODEL", "from-env")
    monkeypatch.delenv("WREN_DATA_ROOT", raising=False)
    monkeypatch.delenv("WREN_WORLD_ROOT", raising=False)
    home.activate()
    assert os.environ["WREN_MODEL"] == "from-env"  # 显式环境变量优先
    assert os.environ["WREN_API_KEY"] == "file-key-123"
    assert os.environ["WREN_REPLY_DELAY_SCALE"] == "0.1"  # quick 节奏 = 每段等待缩到十分之一
    assert config.data_root() == home.data_root()
    assert config.world_root() == home.world_root()


def test_activate_override_lets_the_wizard_take_effect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WREN_MODEL", "stale")
    monkeypatch.setenv("WREN_REPLY_DELAY_SCALE", "0.1")
    home.write_config({"WREN_MODEL": "fresh", "WREN_PACE": "real"})
    home.activate(override=True)
    assert os.environ["WREN_MODEL"] == "fresh"
    assert os.environ["WREN_REPLY_DELAY_SCALE"] == "1.0"


def test_mask_secret_shows_only_the_tail() -> None:
    assert mask_secret("sk-1234567890abcd") == "••••••••••abcd"
    assert mask_secret("short") == "••••••••••"  # 太短就一位也不露
    assert mask_secret("") == "(none)"


