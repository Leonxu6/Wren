"""聊天界面:排版(你在右、她在左)、回执、x-ray 不露等级、一轮从头到尾怎么显示。"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from cli_support import ET, TODAY, make_chat, plain, step1, step2
from wren.cli import chat as chat_ui


def test_wrap_counts_terminal_cells() -> None:
    assert chat_ui.wrap("one two three four", 9) == ["one two", "three", "four"]
    assert chat_ui.wrap("你好你好你好", 5) == ["你好", "你好", "你好"]  # 中文一个字两格
    assert chat_ui.wrap("a\nb", 10) == ["a", "b"]


def test_your_messages_sit_on_the_right_hers_on_the_left() -> None:
    (you,) = chat_ui.you_block("hey", 60, "none")
    assert you.endswith("hey ▕") and len(you) == 59
    (seen,) = [chat_ui.receipt("seen 9:43 pm", 60, "none")]
    assert len(seen) == 57  # 回执的右边缘对齐你那句的文字
    (her,) = chat_ui.wren_block("oh", 60, "none")
    assert her == "  ▍oh"


def test_xray_shows_her_thinking_but_never_a_level(tmp_path: Path) -> None:
    chat, *_ = make_chat(
        tmp_path, [step1(delay=125, thought="he remembered the show.", memory=["took up running"])], [step2("ok")]
    )
    result = chat.send("how's the canvas")
    text = "\n".join(plain(ln) for ln in chat_ui.xray_block(result, 100, "none"))
    assert "he remembered the show." in text
    assert "after 2m 05s" in text
    assert "took up running" in text
    assert not re.search(r"\blv\s*\d|level", text, re.IGNORECASE)  # PRD §8:关系等级永不露给用户


def test_day_panel_marks_where_she_is_now() -> None:
    lines = [plain(ln) for ln in chat_ui.day_panel(TODAY, datetime(2026, 12, 15, 15, 0, tzinfo=ET), 100, "none")]
    (current,) = [ln for ln in lines if "▸" in ln]
    assert "13:00–19:00" in current and "studio" in current
    assert any("mood" in ln for ln in lines)
    assert lines[-1].strip() == "└ she doesn't know you can see this."


def test_day_panel_keeps_long_days_to_one_line_a_block() -> None:
    long_day = TODAY.replace(
        "studio, staring down the big canvas.",
        "studio. radiator knocking, north light gone grey, hands stiff. i've got a canvas up that "
        "i've been avoiding for three weeks, and i put in two hours of not-quite-touching it.",
    )
    at_nine = datetime(2026, 12, 15, 21, 40, tzinfo=ET)  # 此刻不在画室那段
    lines = [plain(ln) for ln in chat_ui.day_panel(long_day, at_nine, 80, "none")]
    studio = [ln for ln in lines if "13:00–19:00" in ln]
    assert len(studio) == 1 and studio[0].rstrip().endswith("studio")
    assert all(chat_ui.cells(ln) <= 80 for ln in lines)


def test_error_block_wraps_instead_of_breaking_words() -> None:
    text = "couldn't reach her model: parse_bubbles returned empty (malformed JSON or wrong schema)"
    lines = [plain(ln) for ln in chat_ui.error_block(text, 60, "none")]
    assert all(chat_ui.cells(ln) <= 59 for ln in lines)
    assert lines[0].startswith("  ▲ couldn't reach her model:")
    assert " ".join(ln.strip() for ln in lines).count("wrong schema)") == 1  # 整词都在
    assert lines[-1].rstrip().endswith("· wren doctor")
    assert not any(ln.rstrip().endswith(("wr", "malfor")) for ln in lines)


def test_fmt_wait() -> None:
    assert chat_ui.fmt_wait(0) == "right away"
    assert chat_ui.fmt_wait(42) == "42s"
    assert chat_ui.fmt_wait(120) == "2m"


def test_opening_wraps_to_the_terminal_instead_of_breaking_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chat, *_ = make_chat(tmp_path, [], [])
    app = chat_ui.ChatApp(chat, mode="none")
    monkeypatch.setattr(app, "width", lambda: 60)
    app.opening(animate=False)
    lines = plain(capsys.readouterr().out).splitlines()
    assert lines and all(chat_ui.cells(ln) <= 58 for ln in lines)
    assert any(ln.strip().endswith("Troutman.") for ln in lines)  # 「Troutman」整词落在同一行


def test_status_bar_keeps_a_gap_when_her_activity_is_long(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat, *_ = make_chat(tmp_path, [], [])
    app = chat_ui.ChatApp(chat, mode="none")
    monkeypatch.setattr(app, "width", lambda: 60)
    monkeypatch.setattr(app, "_activity", lambda: "shift at the coffee shop on troutman, then the studio")
    bar = "".join(text for _style, text in app._toolbar().__pt_formatted_text__())
    assert chat_ui.cells(bar) <= 60
    assert "…   " in bar and bar.rstrip().endswith("/help")


# ---------- 界面:一轮从头到尾 ----------


def test_a_reply_arrives_after_her_wait(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chat, _clock, wall = make_chat(tmp_path, [step1(delay=60)], [step2("oh hey", "you came to theo's")])
    app = chat_ui.ChatApp(chat, mode="none")

    async def go() -> None:
        await app.turn("hey")
        assert app.status == "seen 9:40 pm"  # 读了,先晾着
        assert not await app.step()  # 没到时间:什么都不发生
        wall.at += timedelta(seconds=61)
        assert await app.step()  # 到点:打字 → 一个个气泡

    asyncio.run(go())
    out = plain(capsys.readouterr().out)
    assert "wren  9:40 pm" in out
    assert "▍oh hey" in out and "▍you came to theo's" in out
    assert app.status == ""
    assert "wren: oh hey / you came to theo's" in chat.store.read_recent_dialogue()


def test_left_on_read_leaves_a_receipt_in_the_transcript(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chat, *_ = make_chat(tmp_path, [step1(reply=False)], [])
    app = chat_ui.ChatApp(chat, mode="none")
    asyncio.run(app.turn("u up"))
    out = plain(capsys.readouterr().out)
    assert out.rstrip().endswith("seen 9:40 pm")
    assert app.status == ""


def test_overdue_replies_show_up_as_while_you_were_away(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chat, _clock, wall = make_chat(tmp_path, [step1(delay=600)], [step2("sorry. shift.")])
    chat.send("hello?")
    wall.at += timedelta(hours=2)
    app = chat_ui.ChatApp(chat, mode="none")
    app.catch_up()
    out = plain(capsys.readouterr().out)
    assert "while you were away" in out
    assert "wren  9:50 pm" in out  # 她当时(延迟到点那一刻)的时间,不是现在
    assert chat.outbox() == []


def test_pace_command_persists(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chat, *_ = make_chat(tmp_path, [], [])
    app = chat_ui.ChatApp(chat, mode="none")
    asyncio.run(app.command("/pace quick"))
    from wren.cli import home

    assert home.read_config()["WREN_PACE"] == "quick"
    assert "every wait cut to a tenth" in capsys.readouterr().out


