"""本地聊天引擎:晾着的回复怎么等、已读不回、她什么时候主动、夜结算什么时候补。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from cli_support import ET, make_chat, step1, step2
from wren.cli.engine import CHAT_ID, LocalChat
from wren.core.storage import Relationship
from wren.core.trace import TurnTrace, read_traces, write_trace


def test_reply_waits_in_the_outbox_until_she_decides_to_send(tmp_path: Path) -> None:
    chat, _clock, wall = make_chat(tmp_path, [step1(delay=120)], [step2("oh", "the warehouse one")])
    result = chat.send("hey. saw your stuff at theo's show")
    assert result.pending is not None and not result.error
    assert result.pending.due_at == wall.at + timedelta(seconds=120)
    assert chat.due() == []  # 还没到她想开口的时候
    dialogue = chat.store.read_recent_dialogue()
    assert "user: hey. saw your stuff" in dialogue and "wren:" not in dialogue  # 没送达就不算说过

    wall.at += timedelta(seconds=121)
    (due,) = chat.due()
    chat.deliver(due)
    assert chat.outbox() == []
    assert "wren: oh / the warehouse one" in chat.store.read_recent_dialogue()
    (trace,) = read_traces(chat.store.dir)
    assert trace["sent"]["bubbles"] == ["oh", "the warehouse one"]
    assert trace["sent"]["delivered_at"]


def test_quick_pace_compresses_the_wait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WREN_REPLY_DELAY_SCALE", "0.1")
    chat, _clock, wall = make_chat(tmp_path, [step1(delay=300)], [step2("later")])
    result = chat.send("you around?")
    assert result.pending is not None
    assert result.pending.due_at == wall.at + timedelta(seconds=30)


def test_pending_reply_survives_quitting(tmp_path: Path) -> None:
    chat, clock, wall = make_chat(tmp_path, [step1(delay=600)], [step2("sorry. shift.")])
    chat.send("hello?")
    again = LocalChat(clock=clock, models=chat.models, root=tmp_path / "users", world=chat.world, wall=wall)
    (waiting,) = again.outbox()
    assert waiting.bubbles == ["sorry. shift."]


def test_left_on_read_writes_the_trace_and_queues_nothing(tmp_path: Path) -> None:
    chat, *_ = make_chat(tmp_path, [step1(reply=False, thought="no.")], [])
    result = chat.send("...")
    assert result.pending is None and not result.error
    assert result.thought == "no."
    assert chat.outbox() == []
    assert read_traces(chat.store.dir)[0]["step2"] is None


def test_model_failure_is_reported_not_disguised_as_silence(tmp_path: Path) -> None:
    chat, *_ = make_chat(tmp_path, [], [])  # 空脚本 → Step1 抛
    result = chat.send("hi")
    assert result.pending is None
    assert result.error.startswith("couldn't reach her model") and "script" in result.error
    assert result.fix == "wren doctor"


def test_an_unreadable_answer_is_not_called_unreachable(tmp_path: Path) -> None:
    chat, *_ = make_chat(tmp_path, [step1()], ["   "])  # 她决定回,但 Step2 只回了空白
    result = chat.send("hi")
    assert result.pending is None
    assert result.error == "her model answered with something wren couldn't read"
    assert result.fix == "say it again"


def test_history_reads_back_the_conversation(tmp_path: Path) -> None:
    chat, *_ = make_chat(tmp_path, [], [])
    chat.begin()
    chat.store.append_dialogue("user", "two lines\nin one")
    chat.store.append_dialogue("wren", "ha / which one")
    you, her = chat.history()
    assert (you.role, you.bubbles) == ("you", ["two lines\nin one"])
    assert (her.role, her.bubbles) == ("wren", ["ha", "which one"])
    assert not chat.first_meeting()


# ---------- 引擎:她主动 ----------


def _close_enough(chat: LocalChat) -> None:
    chat.begin()
    chat.store.write_relationship(Relationship(level=3, prose="you like them more than you'd admit."))


def test_no_reaching_out_to_a_stranger(tmp_path: Path) -> None:
    chat, *_ = make_chat(tmp_path, [], [])
    chat.begin()  # Lv0:她不会先开口
    assert chat.beat_due() is None


def test_she_reaches_out_when_a_beat_is_due(tmp_path: Path) -> None:
    chat, _clock, wall = make_chat(tmp_path, [step1(thought="it moved. i want to tell them.")], [step2("the canvas moved")])
    _close_enough(chat)
    beat = chat.beat_due()
    assert beat is not None and "canvas" in beat.intent
    result = chat.reach_out(beat)
    assert result.pending is not None and result.pending.kind == "proactive"
    assert result.pending.due_at == wall.at  # 想说就说,不晾
    assert chat.beat_due() is None  # 有话在路上 / 这条今天判过了


def test_no_interrupting_a_live_conversation(tmp_path: Path) -> None:
    chat, _clock, wall = make_chat(tmp_path, [step1(reply=False)], [])
    _close_enough(chat)
    chat.send("hey")  # 刚聊过(trace 就在此刻)
    assert chat.beat_due() is None
    wall.at += timedelta(minutes=26)
    assert chat.beat_due() is not None


# ---------- 引擎:夜结算补跑 ----------


def _trace_at(chat: LocalChat, ts: str) -> None:
    write_trace(chat.store.dir, TurnTrace("x-1", CHAT_ID, ts, "hi", {"lv": 0, "freeze": False}, {}, None, None))


def test_settlement_catches_up_after_a_missed_night(tmp_path: Path) -> None:
    morning = datetime(2026, 12, 16, 10, 0, tzinfo=ET)
    settle_out = json.dumps({"level": 1, "freeze": False, "prose": "they're alright.", "core": "", "unresolved": []})
    chat, *_ = make_chat(tmp_path, [], [], at=morning, settle=[settle_out])
    chat.begin()
    chat.store.append_impression("kind of funny, actually")
    _trace_at(chat, "2026-12-16T04:00:00Z")  # 前一晚 11 点(ET)聊过,早于今天 02:30
    assert chat.last_boundary() == datetime(2026, 12, 16, 2, 30, tzinfo=ET)
    assert chat.settlement_due()
    assert chat.settle()
    assert chat.store.read_relationship().level == 1
    assert not chat.settlement_due()  # 印象清空了


def test_no_settlement_for_today_s_fresh_talk(tmp_path: Path) -> None:
    morning = datetime(2026, 12, 16, 10, 0, tzinfo=ET)
    chat, *_ = make_chat(tmp_path, [], [], at=morning)
    chat.begin()
    chat.store.append_impression("new today")
    _trace_at(chat, "2026-12-16T14:30:00Z")  # 今天 09:30 ET,02:30 之后
    assert not chat.settlement_due()


