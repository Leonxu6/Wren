"""wheel 安装 vs 源码 checkout 的路径解析:canon / world 种子与可写数据目录。"""

from __future__ import annotations

from pathlib import Path

import pytest

from wren import config


def test_repo_or_seed_prefers_the_checkout(tmp_path: Path) -> None:
    repo, seed = tmp_path / "repo", tmp_path / "seed"
    (repo / "canon").mkdir(parents=True)
    assert config.repo_or_seed("canon", project_root=repo, seed_dir=seed) == repo / "canon"


def test_repo_or_seed_falls_back_to_the_packaged_seed(tmp_path: Path) -> None:
    repo, seed = tmp_path / "site-packages-parent", tmp_path / "seed"
    assert config.repo_or_seed("canon", project_root=repo, seed_dir=seed) == seed / "canon"


def test_installed_wheel_writes_under_wren_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """wheel 安装时 today.md / 对话绝不写进 site-packages,而是 ~/.wren(WREN_HOME)。"""
    monkeypatch.setattr(config, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setenv("WREN_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("WREN_DATA_ROOT", raising=False)
    monkeypatch.delenv("WREN_WORLD_ROOT", raising=False)
    assert config.data_root() == tmp_path / "home" / "data" / "users"
    assert config.world_root() == tmp_path / "home" / "world"


def test_explicit_roots_still_win(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setenv("WREN_DATA_ROOT", str(tmp_path / "d"))
    monkeypatch.setenv("WREN_WORLD_ROOT", str(tmp_path / "w"))
    assert config.data_root() == tmp_path / "d"
    assert config.world_root() == tmp_path / "w"


def test_canon_is_readable_from_this_checkout() -> None:
    assert (config.CANON_DIR / "backstory.md").is_file()
    assert (config.WORLD_DIR / "life_arcs.md").is_file()
