"""她此刻在干嘛:从今天的 world/today.md「## her day」里找到包含当前时刻的那一段。

life-sim 每天用她自己的口吻把一天按钟点写出来(`08:00–13:00 — shift at the coffee shop on troutman.
autopilot.`)。状态栏只取那一段的头一句:「shift at the coffee shop on troutman」。
这是她的日子在界面上的常驻露出 —— 不是关系进度(PRD §8:关系等级对用户隐藏)。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

# `08:00–13:00 — text`;容忍 bullet / 加粗 / 不同破折号 / 冒号(模型写法会飘)
_DAY_LINE = re.compile(
    r"^\s*(?:[-*•]\s*)?\**\s*(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})\s*\**\s*[—–:\-]*\s*(.+?)\s*$"
)
_SENTENCE_END = re.compile(r"\.\s|;\s|\s[—–]\s|\s-\s|\.$")


def _minutes(hm: str) -> int:
    h, _, m = hm.partition(":")
    return (int(h) % 24) * 60 + int(m)


@dataclass(frozen=True)
class Block:
    start: str
    end: str
    text: str

    def contains(self, minute_of_day: int) -> bool:
        s, e = _minutes(self.start), _minutes(self.end)
        if s == e:
            return False
        if s < e:
            return s <= minute_of_day < e
        return minute_of_day >= s or minute_of_day < e  # 跨午夜(23:00–02:00)


def section(today_md: str, title: str) -> str:
    """取 `## title` 段的正文(到下一个 `## ` 为止)。"""
    out: list[str] = []
    inside = False
    for line in today_md.splitlines():
        if line.lstrip().startswith("## "):
            inside = line.strip()[3:].strip().lower() == title.lower()
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip()


def day_blocks(today_md: str) -> list[Block]:
    blocks: list[Block] = []
    for line in section(today_md, "her day").splitlines():
        m = _DAY_LINE.match(line)
        if m:
            blocks.append(Block(m.group(1), m.group(2), m.group(3)))
    return blocks


def current_block(blocks: list[Block], now: datetime) -> Block | None:
    minute = now.hour * 60 + now.minute
    for b in blocks:
        if b.contains(minute):
            return b
    return None


def first_sentence(text: str) -> str:
    """头一句(只在句号 / 分号 / 问号处断;破折号后面的半句留着)。"""
    return re.split(r"(?<=[.;!?])\s", " ".join(text.split()), maxsplit=1)[0].strip()


def short_activity(text: str, limit: int = 46) -> str:
    """一段日程 → 状态栏短语:头一句、小写、去尾标点;还长就先在逗号处断,再按词截断。"""
    first = _SENTENCE_END.split(text.strip(), maxsplit=1)[0].strip().rstrip(".,;:!").lower()
    if len(first) <= limit:
        return first
    head = first.split(", ", 1)[0]
    if 12 <= len(head) <= limit:
        return head
    cut = first[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def activity_now(today_md: str, now: datetime) -> str:
    """她此刻那一段的短语;今天的日程没覆盖到此刻 → 空串(界面就只显示她的时间)。"""
    block = current_block(day_blocks(today_md), now)
    return short_activity(block.text) if block else ""


def mood(today_md: str) -> str:
    return " ".join(section(today_md, "mood").split())


def clock_time(dt: datetime) -> str:
    """9:42 pm(跨平台,不用 %-I)。"""
    return dt.strftime("%I:%M %p").lstrip("0").lower()
