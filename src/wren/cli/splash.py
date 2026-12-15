"""开场动画:她的像素肖像从下往上溶解浮现 → WREN 字标从左往右亮起 → 她眨一下眼 → 标语打出来。

full ≈ 2 秒(首次运行 / `wren setup`);short ≈ 0.8 秒(每次开聊);static = 只画最后一帧。
非 TTY、NO_COLOR、WREN_NO_ANIMATION=1 → 静态;终端太窄 → 只画字标;再窄 → 一行字。
动画期间关回显、藏光标,结束后丢弃期间误按的键(否则按键会被打到屏幕上 / 混进第一句输入)。
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
from collections.abc import Iterator
from typing import Literal, TextIO

from . import art, theme
from .theme import ColorMode

Style = Literal["full", "short", "static"]

_GAP = 4
_INDENT = 2
_FULL_WIDTH = _INDENT + art.PORTRAIT_WIDTH + _GAP + art.LOGO_WIDTH
_LOGO_TOP = 2  # 字标在肖像右侧从第几行开始(肖像 12 行,字标 6 行,大致居中偏上)


def _right_column(
    mode: ColorMode, *, reveal: float, shine: float | None, typed: int, subline: bool
) -> list[str]:
    rows = [""] * art.PORTRAIT_ROWS
    for i, line in enumerate(art.logo_lines(mode, reveal=reveal, shine=shine)):
        rows[_LOGO_TOP + i] = line
    tag_row = _LOGO_TOP + len(art.LOGO) + 1
    if typed > 0:
        text = art.TAGLINE[:typed]
        rows[tag_row] = f"{theme.fg(theme.AMBER, mode)}{text}{theme.RESET}" if mode != "none" else text
    if subline:
        rows[tag_row + 1] = (
            f"{theme.fg(theme.MUTED, mode)}{art.SUBLINE}{theme.RESET}" if mode != "none" else art.SUBLINE
        )
    return rows


def frame(
    mode: ColorMode,
    *,
    visible: set[tuple[int, int]] | None = None,
    blink: bool = False,
    reveal: float = 1.0,
    shine: float | None = None,
    typed: int = len(art.TAGLINE),
    subline: bool = True,
) -> list[str]:
    """拼一帧:左肖像 + 右字标 / 标语。返回终端行(带 ANSI)。"""
    left = art.halfblock(art.portrait_grid(blink=blink), mode, visible=visible)
    right = _right_column(mode, reveal=reveal, shine=shine, typed=typed, subline=subline)
    pad = " " * _INDENT
    gap = " " * _GAP
    return [f"{pad}{lp}{gap}{rp}" for lp, rp in zip(left, right, strict=True)]


def _logo_only(mode: ColorMode) -> list[str]:
    lines = [" " * _INDENT + ln for ln in art.logo_lines(mode)]
    tag = f"{theme.fg(theme.AMBER, mode)}{art.TAGLINE}{theme.RESET}" if mode != "none" else art.TAGLINE
    return [*lines, "", " " * _INDENT + tag]


def static_lines(mode: ColorMode, columns: int) -> list[str]:
    """最后一帧(按终端宽度降级)。"""
    if columns >= _FULL_WIDTH + 1:
        return frame(mode)
    if columns >= art.LOGO_WIDTH + _INDENT + 1:
        return _logo_only(mode)
    return [f"wren — {art.TAGLINE}"]


@contextlib.contextmanager
def _quiet_keyboard(stream: TextIO) -> Iterator[None]:
    """动画期间:关回显 + 藏光标;结束丢弃期间的按键。非 TTY / 无 termios(Windows)则只藏光标。"""
    fd: int | None = None
    saved = None
    try:
        import termios

        if sys.stdin.isatty():
            fd = sys.stdin.fileno()
            saved = termios.tcgetattr(fd)
            quiet = termios.tcgetattr(fd)
            quiet[3] &= ~(termios.ECHO | termios.ICANON)
            termios.tcsetattr(fd, termios.TCSANOW, quiet)
    except (ImportError, OSError, ValueError):
        fd, saved = None, None
    stream.write(theme.HIDE_CURSOR)
    stream.flush()
    try:
        yield
    finally:
        stream.write(theme.SHOW_CURSOR)
        stream.flush()
        if fd is not None and saved is not None:
            import termios

            termios.tcflush(fd, termios.TCIFLUSH)
            termios.tcsetattr(fd, termios.TCSANOW, saved)


class _Painter:
    """原地重画同一块区域(光标回到块顶 → 逐行清行重写)。"""

    def __init__(self, stream: TextIO, height: int) -> None:
        self.stream = stream
        self.height = height
        self.stream.write("\n" * height)  # 先占位

    def paint(self, lines: list[str]) -> None:
        buf = [f"\x1b[{self.height}F"]
        for ln in lines:
            buf.append(f"\x1b[2K{ln}\n")
        self.stream.write("".join(buf))
        self.stream.flush()


def _animate(stream: TextIO, mode: ColorMode, style: Style) -> None:
    fast = style == "short"
    fps = 30.0
    tick = 1.0 / fps
    order = art.dissolve_order()
    painter = _Painter(stream, art.PORTRAIT_ROWS)

    def show(lines: list[str], hold: float = tick) -> None:
        painter.paint(lines)
        time.sleep(hold)

    # 1) 肖像溶解浮现(字标尚未出现)
    steps = 8 if fast else 22
    for i in range(1, steps + 1):
        visible = set(order[: round(len(order) * i / steps)])
        show(frame(mode, visible=visible, reveal=0.0, typed=0, subline=False))
    # 2) 字标从左往右亮起,高光跟着边缘走
    steps = 8 if fast else 16
    for i in range(1, steps + 1):
        r = i / steps
        show(frame(mode, reveal=r, shine=r, typed=0, subline=False))
    # 3) 她眨一下眼
    show(frame(mode, typed=0, subline=False), 0.05 if fast else 0.18)
    show(frame(mode, blink=True, typed=0, subline=False), 0.11)
    show(frame(mode, typed=0, subline=False), 0.05 if fast else 0.12)
    # 4) 标语打出来
    if fast:
        show(frame(mode))
        return
    for n in range(1, len(art.TAGLINE) + 1, 2):
        show(frame(mode, typed=n, subline=False), 0.016)
    show(frame(mode), 0.25)


def play(
    style: Style = "full",
    *,
    stream: TextIO | None = None,
    mode: ColorMode | None = None,
    columns: int | None = None,
) -> None:
    """播开场动画(或静态画面)。结束时光标停在画面下方的空行。"""
    out = stream or sys.stdout
    m = mode or theme.color_mode(out)
    cols = columns or _terminal_columns()
    animate = (
        style != "static"
        and m != "none"
        and os.getenv("WREN_NO_ANIMATION", "") != "1"
        and cols >= _FULL_WIDTH + 1
        and getattr(out, "isatty", lambda: False)()
    )
    out.write("\n")
    if not animate:
        out.write("\n".join(static_lines(m, cols)) + "\n\n")
        out.flush()
        return
    with _quiet_keyboard(out):
        _animate(out, m, style)
    out.write("\n")
    out.flush()


def _terminal_columns() -> int:
    try:
        return os.get_terminal_size().columns
    except OSError:
        return 80
