"""CLI 测试共用:一个离线的 LocalChat(脚本化模型 + 钉死的时钟 + 可拨的真实时间)。"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from wren.core.clock import MockClock
from wren.core.world import WorldStore
from wren.model.fake import FakeChatModel

if TYPE_CHECKING:
    from wren.cli.engine import LocalChat

ET = ZoneInfo("America/New_York")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

TODAY = """\
date: 2026-12-15

## her day
07:30–08:00 — up too early, coffee, scrolling in bed.
08:00–13:00 — shift at the coffee shop on troutman. autopilot.
13:00–19:00 — studio, staring down the big canvas.
19:00–23:00 — home, paint still on her hands.
23:00–02:00 — can't sleep; phone in the dark, brain looping.

## mood
tired + wired + self-doubting. a little raw about the canvas.

## weighing on her
the group show deadline.

## beats
- [window: 21:00–22:30] wants to tell someone the canvas finally moved
"""


def plain(s: str) -> str:
    return ANSI_RE.sub("", s)


def step1(*, reply: bool = True, delay: int = 30, thought: str = "hm.", memory: list[str] | None = None) -> str:
    return json.dumps(
        {"monologue": thought, "reply": reply, "delay_s": delay, "impression": "", "memory": memory or []}
    )


def step2(*bubbles: str) -> str:
    return json.dumps({"messages": list(bubbles)})


class Wall:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


def make_chat(
    tmp_path: Path, s1: list[str], s2: list[str], *, at: datetime | None = None, settle: list[str] | None = None
) -> tuple[LocalChat, MockClock, Wall]:
    from wren.cli.engine import LocalChat, Models

    when = at or datetime(2026, 12, 15, 21, 40, tzinfo=ET)
    clock = MockClock(when)
    wall = Wall(when.astimezone(UTC))
    world = WorldStore(tmp_path / "world")
    world.write_today(TODAY)
    models = Models(
        FakeChatModel(script=s1), FakeChatModel(script=s2), FakeChatModel(script=[]), FakeChatModel(script=settle or [])
    )
    return LocalChat(clock=clock, models=models, root=tmp_path / "users", world=world, wall=wall), clock, wall


