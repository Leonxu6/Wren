"""她此刻在干嘛:从她今天的日程里读出状态栏那一句。"""

from __future__ import annotations

from datetime import datetime

from cli_support import ET, TODAY
from wren.cli import presence


def test_presence_finds_the_block_she_is_in() -> None:
    blocks = presence.day_blocks(TODAY)
    assert len(blocks) == 5
    at = lambda h, m=0: datetime(2026, 12, 15, h, m, tzinfo=ET)  # noqa: E731
    assert presence.activity_now(TODAY, at(9, 15)) == "shift at the coffee shop on troutman"
    assert presence.activity_now(TODAY, at(0, 40)) == "can't sleep"  # 跨午夜的那段
    assert presence.activity_now(TODAY, at(4, 0)) == ""  # 没写到的钟点:只显示时间,不瞎编
    assert presence.mood(TODAY).startswith("tired + wired")


def test_presence_tolerates_model_formatting_drift() -> None:
    md = "## her day\n- **09:00-12:00**: errands, then the bank line from hell\n## mood\nfine"
    (block,) = presence.day_blocks(md)
    assert (block.start, block.end) == ("09:00", "12:00")
    assert block.text.startswith("errands")


def test_short_activity_keeps_the_status_line_short() -> None:
    assert presence.short_activity("Studio. Fighting the canvas.") == "studio"
    long = "walking the long way home through the park because the train is down again, cold"
    got = presence.short_activity(long)
    assert len(got) <= 46 and got.startswith("walking the long way home")
    assert presence.clock_time(datetime(2026, 12, 15, 21, 5)) == "9:05 pm"


