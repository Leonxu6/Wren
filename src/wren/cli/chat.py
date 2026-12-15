"""`wren` 的聊天界面。非全屏:对话留在终端的滚动区里,退出后还在。

                                         hey. saw your stuff at theo's ▕     ← 你(右对齐)
    wren  9:44 pm
    ▍oh. the warehouse one                                                   ← 她(一句一个气泡,逐个打出来)
                                                            seen 9:43 pm     ← 状态行:delivered / seen / typing
    › _                                                                      ← 输入
      wren · 9:42 pm in brooklyn · shift at the coffee shop        /help     ← 底栏:她此刻在干嘛

一个后台 worker 串行做所有会动到她状态的事(同 Telegram 的 per-chat 锁):
送达到点的回复 → 合并你的连发(你还在打字就再等等)跑一轮 → 闲时看有没有到点的 beat / 欠着的夜结算。
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import select
import shutil
import sys
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, TextIO, TypeVar

from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.output import ColorDepth
from prompt_toolkit.patch_stdout import patch_stdout
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth

from .. import config
from ..onboarding import static_copy
from . import home, presence, theme
from .engine import LocalChat, Pending, TurnResult, parse_ts
from .splash import quiet_keyboard
from .theme import ColorMode

R = TypeVar("R")

DEBOUNCE_S = 1.6  # 你停手这么久,这批话才送到她那儿
HOLD_MAX_S = 20.0  # 你一直在打字,最多替你攒这么久
TYPING_FRESH_S = 4.0  # 最后一次按键在这之内 → 你还在打字
IDLE_CHECK_S = 60.0  # 闲时多久看一眼:到点的 beat / 欠着的夜结算
TICK_S = 0.2
_DOTS = ("·  ", "·· ", "···", " ··", "  ·", "   ")


# ---------- 排版(纯函数,可测)----------


def cells(s: str) -> int:
    return get_cwidth(s)


def wrap(text: str, width: int) -> list[str]:
    """按终端格宽折行(CJK / emoji 算 2 格);保留原有换行;超长的词硬切。"""
    width = max(1, width)
    out: list[str] = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            pieces: list[str] = []
            while cells(word) > width:
                cut, used = 0, 0
                for i, ch in enumerate(word):
                    if used + cells(ch) > width:
                        break
                    used += cells(ch)
                    cut = i + 1
                cut = max(cut, 1)
                pieces.append(word[:cut])
                word = word[cut:]
            pieces.append(word)
            for piece in pieces:
                candidate = f"{line} {piece}" if line else piece
                if cells(candidate) <= width:
                    line = candidate
                else:
                    out.append(line)
                    line = piece
        out.append(line)
    return out


def clip(text: str, width: int) -> str:
    """截到 width 格以内,截了就以「…」结尾。"""
    if cells(text) <= width:
        return text
    out, used = "", 0
    for ch in text:
        if used + cells(ch) > width - 1:
            break
        out += ch
        used += cells(ch)
    return out + "…" if width > 0 else ""


def paint(text: str, color: str, mode: ColorMode, *, bold: bool = False) -> str:
    if mode == "none" or not text:
        return text
    return f"{theme.BOLD if bold else ''}{theme.fg(color, mode)}{text}{theme.RESET}"


def you_block(text: str, width: int, mode: ColorMode) -> list[str]:
    """你的话:右对齐,右侧一道细边(和她左侧那道对称)。"""
    inner = max(12, min(56, width - 14))
    lines = wrap(text, inner)
    out = []
    for ln in lines:
        pad = max(0, width - 3 - cells(ln))
        out.append(" " * pad + paint(ln, theme.YOU, mode) + " " + paint("▕", theme.YOU, mode))
    return out


def wren_header(at: str, mode: ColorMode) -> str:
    return "  " + paint("wren", theme.ROSE, mode, bold=True) + "  " + paint(at, theme.FAINT, mode)


def wren_block(bubble: str, width: int, mode: ColorMode) -> list[str]:
    inner = max(12, min(64, width - 8))
    return ["  " + paint("▍", theme.ROSE, mode) + paint(ln, theme.INK, mode) for ln in wrap(bubble, inner)]


def receipt(text: str, width: int, mode: ColorMode) -> str:
    return " " * max(0, width - 3 - cells(text)) + paint(text, theme.FAINT, mode)


def divider(label: str, width: int, mode: ColorMode) -> str:
    span = max(len(label) + 8, min(width - 4, 56))
    side = (span - cells(label) - 2) // 2
    line = "─" * side + f" {label} " + "─" * (span - side - cells(label) - 2)
    return " " * max(2, (width - span) // 2) + paint(line, theme.FAINT, mode)


def error_block(text: str, width: int, mode: ColorMode, *, fix: str = "wren doctor") -> list[str]:
    """出错:红色 ▲ + 按宽度折行;最后带一句怎么办(灰)。"""
    body = wrap(text, max(10, width - 6))
    out = ["  " + paint(("▲ " if i == 0 else "  ") + ln, theme.BAD, mode) for i, ln in enumerate(body)]
    if fix:
        tail = f"  · {fix}"
        if 4 + cells(body[-1]) + cells(tail) <= width - 1:
            out[-1] += paint(tail, theme.FAINT, mode)
        else:
            out.append("  " + paint("  " + tail.strip(), theme.FAINT, mode))
    return out


def fmt_wait(seconds: float) -> str:
    s = round(seconds)
    if s <= 0:
        return "right away"
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    return f"{m}m {s:02d}s" if s else f"{m}m"


def xray_block(result: TurnResult, width: int, mode: ColorMode, *, proactive: bool = False) -> list[str]:
    """她的私下独白 + 她的决定(/xray 打开时)。她不知道你看得见。"""
    bar = paint("┊", theme.VIOLET, mode)
    inner = max(20, min(72, width - 18))
    rows: list[tuple[str, str]] = []
    if result.thought:
        rows.append(("thinks", result.thought))
    delay = result.outcome.delay_s
    if result.pending is None:
        rows.append(("decides", "to let it pass" if proactive else "to leave it on read"))
    elif proactive:
        rows.append(("decides", "to say something"))
    else:
        wait = config.reply_wait_s(delay)
        said = f"to answer · after {fmt_wait(delay)}"
        if abs(wait - delay) >= 1:
            said += f" (pace: {fmt_wait(wait)})"
        rows.append(("decides", said))
    for memory in result.recalled:
        rows.append(("recalls", memory))
    if result.noted:
        rows.append(("keeps", result.noted))
    out = []
    for label, text in rows:
        for i, ln in enumerate(wrap(text, inner)):
            tag = paint(f"{label:<8}", theme.FAINT, mode) if i == 0 else " " * 8
            out.append(f"  {bar} {tag} {paint(ln, theme.MUTED, mode)}")
    return out


def day_panel(today_md: str, now: datetime, width: int, mode: ColorMode) -> list[str]:
    bar = paint("│", theme.FAINT, mode)
    blocks = presence.day_blocks(today_md)
    if not blocks:
        return ["  " + paint("her day hasn't started yet.", theme.MUTED, mode)]
    current = presence.current_block(blocks, now)
    inner = max(20, min(70, width - 22))
    out = ["  " + paint("┌", theme.FAINT, mode) + " " + paint(f"her day · {now:%A}".lower(), theme.AMBER, mode, bold=True)]
    for b in blocks:
        on = b is current
        span = f"{b.start}–{b.end}"
        # 一段一行(她写的日程常是一整段话);只有她此刻这段整段展开
        lines = wrap(b.text, inner) if on else [presence.short_activity(b.text, inner)]
        for i, ln in enumerate(lines):
            mark = paint("▸ " if on and i == 0 else "  ", theme.AMBER, mode)
            when = paint(f"{span:<12}" if i == 0 else " " * 12, theme.AMBER if on else theme.FAINT, mode)
            out.append(f"  {bar} {mark}{when}{paint(ln, theme.INK if on else theme.MUTED, mode)}")
    feel = presence.first_sentence(presence.mood(today_md))
    if feel:
        out.append(f"  {bar}")
        for i, ln in enumerate(wrap(feel, inner + 2)):
            tag = paint("mood        " if i == 0 else " " * 12, theme.FAINT, mode)
            out.append(f"  {bar}   {tag}{paint(ln, theme.MUTED, mode)}")
    out.append("  " + paint("└ she doesn't know you can see this.", theme.FAINT, mode))
    return out


HELP_ROWS = (
    ("/day", "what her day looks like"),
    ("/xray", "see what she thinks before she answers · on / off"),
    ("/pace", "real · quick — how long her waits really are"),
    ("/delete", "wipe everything and start over"),
    ("/quit", "leave. her day goes on."),
)


def help_panel(mode: ColorMode) -> list[str]:
    bar = paint("│", theme.FAINT, mode)
    out = ["  " + paint("┌", theme.FAINT, mode) + " " + paint("just talk to her. or don't.", theme.AMBER, mode, bold=True)]
    out.append(f"  {bar} " + paint("she answers when she decides to — sometimes not at all.", theme.MUTED, mode))
    out.append(f"  {bar}")
    for cmd, what in HELP_ROWS:
        out.append(f"  {bar} {paint(f'{cmd:<9}', theme.INK, mode)}{paint(what, theme.MUTED, mode)}")
    out.append("  " + paint("└", theme.FAINT, mode))
    return out


# ---------- 界面 ----------


class ChatApp:
    def __init__(self, chat: LocalChat, *, mode: ColorMode | None = None) -> None:
        self.chat = chat
        self.mode = mode or theme.color_mode(sys.stdout)
        self.inbox: list[str] = []
        self.last_sent = 0.0
        self.last_key = 0.0
        self.status = ""  # 你最后那条的回执:delivered / seen 9:43 pm
        self.typing = False
        self.inflight: asyncio.Future[Any] | None = None  # 正在线程里跑的那次调用(退出 / 删除前要等它落盘)
        self.xray = os.getenv("WREN_XRAY", "") == "1"
        self.last_speaker = ""
        self.session: PromptSession[str] | None = None
        self.worker_task: asyncio.Task[None] | None = None
        self.world_task: asyncio.Future[str] | None = None
        self._last_idle = 0.0
        self._presence = ("", 0.0)

    # ---- 输出 ----
    def width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    def emit(self, lines: list[str], *, speaker: str = "") -> None:
        """打到对话区。换了「谁在说」就空一行;x-ray 紧贴着它注解的那句,不空行。"""
        if speaker and speaker != "xray" and speaker != self.last_speaker:
            lines = ["", *lines]
        if speaker:
            self.last_speaker = speaker
        out = sys.stdout  # patch_stdout 期间是代理:必须现取,不能缓存
        out.write("".join(ln + "\n" for ln in lines))
        out.flush()

    def note(self, text: str) -> None:
        self.emit(["  " + paint(text, theme.MUTED, self.mode)], speaker="note")

    def her_time(self, dt: datetime | None = None) -> str:
        now = self.chat.now()
        return presence.clock_time((dt or now).astimezone(now.tzinfo))

    # ---- 开场 ----
    def opening(self, stream: TextIO | None = None, *, animate: bool = True) -> None:
        """第一次见面:那段背景慢慢打出来(按任意键跳过)。她不破冰 —— 你先开口。"""
        out = stream or sys.stdout
        text = static_copy.ONBOARDING_BACKGROUND
        animate = (
            animate and out.isatty() and self.mode != "none" and os.getenv("WREN_NO_ANIMATION", "") != "1"
        )
        skip = not animate
        width = self.width() - 4  # 左缩进 2 + 右边留 2:按格宽折行,不让终端从词中间断开
        with quiet_keyboard(out) if animate else contextlib.nullcontext():
            for raw in text.splitlines():
                line = raw.strip()
                color = theme.FAINT if line.startswith(("———", "(")) else theme.MUTED
                if line == "Wren accepted your message request.":
                    color = theme.AMBER
                for part in wrap(line, width) if line else [""]:
                    out.write("  " + (theme.fg(color, self.mode) if self.mode != "none" else ""))
                    for ch in part:
                        if not skip and _key_pressed():
                            skip = True
                        out.write(ch)
                        if not skip:
                            out.flush()
                            time.sleep(0.014)
                    out.write((theme.RESET if self.mode != "none" else "") + "\n")
                    out.flush()
                if not skip:
                    time.sleep(0.35 if not line else 0.12)
        out.write("\n")
        out.flush()

    def show_history(self) -> None:
        lines = self.chat.history(limit=12)
        if not lines:
            return
        w = self.width()
        last = self.chat.last_talked()
        label = f"last talked {last.astimezone(self.chat.now().tzinfo):%a} {self.her_time(last)}".lower() if last else "earlier"
        self.emit([divider(label, w, self.mode)], speaker="note")
        for line in lines:
            if line.role == "you":
                self.emit(you_block(line.bubbles[0], w, self.mode), speaker="you")
            else:
                body = [ln for b in line.bubbles for ln in wren_block(b, w, self.mode)]
                self.emit([wren_header("", self.mode).rstrip(), *body], speaker="wren")

    def catch_up(self) -> None:
        """你不在的时候她回过的话(到点了但你已经退出),现在补上 —— 带她当时的时间。"""
        overdue = self.chat.due()
        if not overdue:
            return
        w = self.width()
        self.emit([divider("while you were away", w, self.mode)], speaker="note")
        for p in overdue:
            body = [ln for b in p.bubbles for ln in wren_block(b, w, self.mode)]
            self.emit([wren_header(self.her_time(p.due_at), self.mode), *body], speaker="wren")
            self.chat.deliver(p, at=p.due_at)

    # ---- 提示区:状态行 + 输入 + 底栏 ----
    def _status_line(self) -> str:
        if self.typing:
            dots = _DOTS[int(time.monotonic() * 6) % len(_DOTS)]
            return "  " + paint("wren is typing ", theme.MUTED, self.mode) + paint(dots, theme.ROSE, self.mode)
        if self.status:
            return receipt(self.status, self.width(), self.mode)
        return ""

    def _message(self) -> ANSI:
        return ANSI(self._status_line() + "\n" + paint("› ", theme.AMBER, self.mode))

    def _activity(self) -> str:
        text, at = self._presence
        if time.monotonic() - at > 20:
            text = presence.activity_now(self.chat.today(), self.chat.now())
            self._presence = (text, time.monotonic())
        return text

    def _toolbar(self) -> ANSI:
        w = self.width()
        left = f"wren · {self.her_time()} in brooklyn"
        doing = self._activity()
        if doing:
            left += f" · {doing}"
        flags = [f for f in ("x-ray" if self.xray else "", "quick pace" if self._pace() == "quick" else "") if f]
        right = " · ".join([*flags, "/help"])
        gap = 3
        left = clip(left, w - 2 - gap - cells(right) - 1)  # 左边距 2、右边留 1,两段之间至少空 3 格
        pad = max(gap, w - 2 - cells(left) - cells(right) - 1)
        return ANSI("  " + paint(left, theme.MUTED, self.mode) + " " * pad + paint(right, theme.FAINT, self.mode))

    def _pace(self) -> str:
        return os.environ.get("WREN_PACE", "real").strip().lower() or "real"

    # ---- 主循环 ----
    async def run(self, *, animate: bool = True) -> int:
        self.chat.begin()
        loop = asyncio.get_running_loop()
        self.world_task = loop.run_in_executor(None, self.chat.ensure_world)  # 她的一天:首次要写,之后读盘
        if self.chat.first_meeting():
            self.opening(animate=animate)
        else:
            self.show_history()
        self.catch_up()
        waiting = self.chat.outbox()
        if waiting and waiting[0].kind == "reactive":
            read_at = parse_ts(waiting[0].trace.get("ts"))
            self.status = f"seen {self.her_time(read_at)}"  # 你上次说的,她看过了,还在晾着

        self.session = PromptSession(
            erase_when_done=True,
            refresh_interval=0.15,
            bottom_toolbar=self._toolbar,
            placeholder=ANSI(paint("message wren", theme.FAINT, self.mode)),
            style=Style.from_dict({"bottom-toolbar": "noreverse", "bottom-toolbar.text": ""}),
            color_depth=ColorDepth.TRUE_COLOR if self.mode == "truecolor" else ColorDepth.DEPTH_8_BIT,
        )
        self.session.default_buffer.on_text_changed += lambda _buf: setattr(self, "last_key", time.monotonic())
        with patch_stdout(raw=True):
            self.worker_task = asyncio.create_task(self.worker())
            try:
                await self.input_loop()
            finally:
                await self.stop_worker()
        print()
        print("  " + paint("her day goes on.", theme.FAINT, self.mode))
        print()
        return 0

    async def input_loop(self) -> None:
        assert self.session is not None
        while True:
            try:
                text = await self.session.prompt_async(self._message)
            except (EOFError, KeyboardInterrupt):
                return
            text = text.strip()
            if not text:
                continue
            if text.startswith("/"):
                if await self.command(text) == "quit":
                    return
                continue
            self.emit(you_block(text, self.width(), self.mode), speaker="you")
            self.inbox.append(text)
            self.last_sent = time.monotonic()
            self.status = "delivered"

    async def stop_worker(self) -> None:
        if self.worker_task is not None:
            self.worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.worker_task
            self.worker_task = None
        if self.thinking and self.inflight is not None:
            self.note("(letting her finish the thought…)")
            with contextlib.suppress(Exception):
                await self.inflight  # 模型调用在线程里取消不了:等它把 outbox / trace 写完

    # ---- 后台:串行处理一切会动到她状态的事 ----
    async def worker(self) -> None:
        if self.world_task is not None:
            with contextlib.suppress(Exception):
                await self.world_task
        while True:
            try:
                acted = await self.step()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 — 一次失败不能让她整个人停摆
                self.emit(error_block(f"something broke: {e}", self.width(), self.mode), speaker="note")
                self.typing = False
                acted = False
                await asyncio.sleep(2)
            if not acted:
                await asyncio.sleep(TICK_S)

    def user_typing(self) -> bool:
        buffer = self.session.default_buffer.text if self.session is not None else ""
        return bool(buffer.strip()) and time.monotonic() - self.last_key < TYPING_FRESH_S

    def batch_ready(self) -> bool:
        quiet = time.monotonic() - self.last_sent
        if quiet >= HOLD_MAX_S:
            return True
        return quiet >= DEBOUNCE_S and not self.user_typing()

    async def step(self) -> bool:
        pending = self.chat.outbox()
        if pending:
            if pending[0].due_at <= self.chat.wall():
                await self.play(pending[0])
                return True
            return False  # 她正晾着一条回复:别的都等着(同 Telegram 的 per-chat 锁)
        if self.inbox and self.batch_ready():
            text = "\n".join(self.inbox)
            self.inbox.clear()
            await self.turn(text)
            return True
        if not self.inbox and not self.user_typing() and time.monotonic() - self._last_idle >= IDLE_CHECK_S:
            self._last_idle = time.monotonic()
            await self.idle()
            return True
        return False

    @property
    def thinking(self) -> bool:
        return self.inflight is not None and not self.inflight.done()

    async def _in_thread(self, fn: Callable[..., R], *args: Any) -> R:
        """在线程里跑一次会写盘的调用。shield:worker 被取消时线程照跑完,inflight 留着给人等。"""
        fut = asyncio.get_running_loop().run_in_executor(None, fn, *args)
        self.inflight = fut
        result: R = await asyncio.shield(fut)
        return result

    async def turn(self, text: str) -> None:
        result: TurnResult = await self._in_thread(self.chat.send, text)
        if result.error:
            self.status = ""
            self.emit(error_block(result.error, self.width(), self.mode, fix=result.fix), speaker="note")
            return
        seen = f"seen {self.her_time()}"
        if result.pending is None:
            self.status = "delivered" if self.inbox else ""
            self.emit([receipt(seen, self.width(), self.mode)], speaker="you")  # 已读不回:回执留在对话里
        else:
            self.status = seen
        if self.xray:
            self.emit(xray_block(result, self.width(), self.mode), speaker="xray")

    async def play(self, p: Pending) -> None:
        w = self.width()
        for i, bubble in enumerate(p.bubbles):
            wait_ms = p.typing_ms if i == 0 else (p.gaps_ms[i - 1] if i - 1 < len(p.gaps_ms) else 700)
            self.typing = True
            await asyncio.sleep(wait_ms / 1000)
            self.typing = False
            lines = wren_block(bubble, w, self.mode)
            if i == 0:
                lines = [wren_header(self.her_time(), self.mode), *lines]
            self.emit(lines, speaker="wren")
        self.status = "delivered" if self.inbox else ""
        await self._in_thread(self.chat.deliver, p)

    async def idle(self) -> None:
        if self.chat.settlement_due():
            await self._in_thread(self.chat.settle)  # 夜里那次「整理你们」:安静地做,不出声
        beat = self.chat.beat_due()
        if beat is None:
            return
        result: TurnResult = await self._in_thread(self.chat.reach_out, beat)
        if self.xray and not result.error:
            self.emit(xray_block(result, self.width(), self.mode, proactive=True), speaker="xray")

    # ---- 命令 ----
    async def command(self, text: str) -> str | None:
        name, _, arg = text[1:].partition(" ")
        name, arg = name.lower(), arg.strip().lower()
        w = self.width()
        if name in ("quit", "exit", "q"):
            return "quit"
        if name in ("help", "?", "h"):
            self.emit(help_panel(self.mode), speaker="note")
        elif name == "day":
            self.emit(day_panel(self.chat.today(), self.chat.now(), w, self.mode), speaker="note")
        elif name == "xray":
            self.xray = not self.xray if arg not in ("on", "off") else arg == "on"
            self.note(
                "x-ray on — you'll see what she thinks before she answers. she doesn't know."
                if self.xray else "x-ray off."
            )
        elif name == "pace":
            self.set_pace(arg)
        elif name in ("delete", "reset"):
            await self.delete()
        else:
            self.note(f"/{name}? — /help lists what there is.")
        return None

    def set_pace(self, arg: str) -> None:
        if arg not in home.PACES:
            now = self._pace()
            self.note(f"pace: {now}. /pace real — she takes her time.  /pace quick — every wait cut to a tenth.")
            return
        home.write_config({"WREN_PACE": arg})
        os.environ["WREN_PACE"] = arg
        os.environ["WREN_REPLY_DELAY_SCALE"] = str(home.PACES[arg])
        self.note(
            "pace: real — she replies when she decides to." if arg == "real"
            else "pace: quick — same decisions, every wait cut to a tenth."
        )

    async def delete(self) -> None:
        assert self.session is not None
        answer = await self.session.prompt_async(
            ANSI(
                "  " + paint("delete every message and everything she remembers about you? ", theme.BAD, self.mode)
                + paint("no undo. type yes: ", theme.FAINT, self.mode)
            )
        )
        if answer.strip().lower() != "yes":
            self.note("kept.")
            return
        await self.stop_worker()  # 线程里那轮写完再删,免得它把目录又建回来
        self.chat.delete()
        self.inbox.clear()
        self.status = ""
        self.typing = False
        self.note(static_copy.DELETE_CONFIRM)
        self.chat.begin()
        self.emit(
            ["  " + paint(ln, theme.MUTED, self.mode) for ln in static_copy.ONBOARDING_BACKGROUND.splitlines()],
            speaker="note",
        )
        self.worker_task = asyncio.create_task(self.worker())


def _key_pressed() -> bool:
    try:
        return bool(select.select([sys.stdin], [], [], 0)[0])
    except (OSError, ValueError):
        return False


def run(chat: LocalChat | None = None, *, animate: bool = True) -> int:
    app = ChatApp(chat or LocalChat())
    return asyncio.run(app.run(animate=animate))
