"""`wren` 入口:非交互终端、版本号、doctor 离线体检、本地用户住在 ~/.wren。"""

from __future__ import annotations

from pathlib import Path

import pytest

from wren.cli import main as cli_main
from wren.cli.engine import CHAT_ID
from wren.core.storage import UserStore


def test_cli_refuses_a_non_interactive_terminal(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_main.main(["--no-intro"]) == 2  # pytest 的 stdin 不是 TTY
    assert "interactive terminal" in capsys.readouterr().err


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli_main.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("wren ")


def test_doctor_runs_offline(capsys: pytest.CaptureFixture[str]) -> None:
    from wren.cli import doctor
    from wren.cli.prompter import Prompter

    code = doctor.run(Prompter(mode="none"))
    out = capsys.readouterr().out
    assert "WREN_FAKE_MODEL=1" in out
    assert "Not set up yet" in out and code == 1  # 没 config、没 key:指给你 `wren setup`
    assert "Who she is" in out


def test_local_user_lives_under_the_wren_home(tmp_path: Path) -> None:
    from wren.cli import home

    home.activate(override=True)
    assert UserStore(CHAT_ID).dir.is_relative_to(home.home())
