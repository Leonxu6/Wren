"""clack 风格的终端提问(OpenClaw / Hermes 同款手感):

    ┌   wren · setup
    │
    ◆  Which model should run her?          ← 进行中的一步
    │  ● DeepSeek  recommended · what she's tuned on
    │  ○ OpenAI
    └
    ◇  Which model should run her?          ← 答完折叠成一行
    │  DeepSeek

方向键 / j k / 数字键选择,回车确认,Ctrl-C 退出(抛 KeyboardInterrupt,由调用方收尾)。
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Generic, TextIO, TypeVar

from prompt_toolkit import PromptSession
from prompt_toolkit.application import Application
from prompt_toolkit.formatted_text import StyleAndTextTuples
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.processors import PasswordProcessor
from prompt_toolkit.output import ColorDepth
from prompt_toolkit.validation import ValidationError, Validator

from . import theme
from .theme import ColorMode

T = TypeVar("T")

BAR = "│"
STEP = "◆"
DONE = "◇"
WARN = "▲"
SPIN_FRAMES = "◒◐◓◑"


@dataclass(frozen=True)
class Option(Generic[T]):
    value: T
    label: str
    hint: str = ""


def _depth(mode: ColorMode) -> ColorDepth:
    return {
        "truecolor": ColorDepth.TRUE_COLOR,
        "256": ColorDepth.DEPTH_8_BIT,
        "none": ColorDepth.MONOCHROME,
    }[mode]


class _FnValidator(Validator):
    def __init__(self, fn: Callable[[str], str | None]) -> None:
        self.fn = fn

    def validate(self, document: object) -> None:
        text = getattr(document, "text", "")
        err = self.fn(text)
        if err:
            raise ValidationError(message=err, cursor_position=len(text))


class Prompter:
    def __init__(self, stream: TextIO | None = None, mode: ColorMode | None = None) -> None:
        self.out = stream or sys.stdout
        self.mode = mode or theme.color_mode(self.out)

    # ---- 输出小工具 ----
    def c(self, text: str, color: str, *, bold: bool = False) -> str:
        if self.mode == "none":
            return text
        return f"{theme.BOLD if bold else ''}{theme.fg(color, self.mode)}{text}{theme.RESET}"

    def write(self, line: str = "") -> None:
        self.out.write(line + "\n")
        self.out.flush()

    def bar(self, text: str = "", color: str = theme.INK) -> None:
        self.write(f"{self.c(BAR, theme.FAINT)}  {self.c(text, color) if text else ''}".rstrip())

    def intro(self, title: str) -> None:
        self.write(f"{self.c('┌', theme.FAINT)}   {self.c(title, theme.AMBER, bold=True)}")
        self.bar()

    def outro(self, text: str) -> None:
        self.write(f"{self.c('└', theme.FAINT)}  {self.c(text, theme.AMBER)}")
        self.write()

    def done(self, title: str, answer: str = "") -> None:
        self.write(f"{self.c(DONE, theme.MUTED)}  {self.c(title, theme.MUTED)}")
        if answer:
            self.bar(answer, theme.INK)
        self.bar()

    def warn(self, text: str) -> None:
        self.write(f"{self.c(WARN, theme.BAD)}  {self.c(text, theme.BAD)}")

    def note(self, title: str, lines: Sequence[str]) -> None:
        """clack note:带标题的说明块(不需要回答)。"""
        self.write(f"{self.c(DONE, theme.MUTED)}  {self.c(title, theme.INK, bold=True)}")
        for ln in lines:
            self.bar(ln, theme.MUTED)
        self.bar()

    # ---- 提问 ----
    def _style_frag(self, color: str, *, bold: bool = False) -> str:
        if self.mode == "none":
            return "bold" if bold else ""
        return f"fg:{color}{' bold' if bold else ''}"

    def select(self, title: str, options: Sequence[Option[T]], *, default: int = 0, hint: str = "") -> T:
        if not options:
            raise ValueError("select() 需要至少一个选项")
        state = {"i": max(0, min(default, len(options) - 1))}

        def render() -> StyleAndTextTuples:
            frags: StyleAndTextTuples = [
                (self._style_frag(theme.AMBER), f"{STEP}  "),
                (self._style_frag(theme.INK, bold=True), title),
                ("", "\n"),
            ]
            if hint:
                frags += [(self._style_frag(theme.FAINT), f"{BAR}  "), (self._style_frag(theme.MUTED), hint), ("", "\n")]
            for i, opt in enumerate(options):
                on = i == state["i"]
                frags += [
                    (self._style_frag(theme.FAINT), f"{BAR}  "),
                    (self._style_frag(theme.AMBER if on else theme.FAINT), "● " if on else "○ "),
                    (self._style_frag(theme.INK if on else theme.MUTED, bold=on), opt.label),
                ]
                if opt.hint and on:
                    frags.append((self._style_frag(theme.MUTED), f"  {opt.hint}"))
                frags.append(("", "\n"))
            frags.append((self._style_frag(theme.FAINT), "└"))
            return frags

        kb = KeyBindings()

        @kb.add("up")
        @kb.add("k")
        @kb.add("s-tab")
        def _up(_e: KeyPressEvent) -> None:
            state["i"] = (state["i"] - 1) % len(options)

        @kb.add("down")
        @kb.add("j")
        @kb.add("tab")
        def _down(_e: KeyPressEvent) -> None:
            state["i"] = (state["i"] + 1) % len(options)

        for n in range(1, min(9, len(options)) + 1):

            @kb.add(str(n))
            def _jump(_e: KeyPressEvent, n: int = n) -> None:
                state["i"] = n - 1

        @kb.add("enter")
        def _ok(e: KeyPressEvent) -> None:
            e.app.exit(result=state["i"])

        @kb.add("c-c")
        @kb.add("c-d")
        def _quit(e: KeyPressEvent) -> None:
            e.app.exit(exception=KeyboardInterrupt())

        app: Application[int] = Application(
            layout=Layout(Window(FormattedTextControl(render, show_cursor=False), dont_extend_height=True)),
            key_bindings=kb,
            full_screen=False,
            erase_when_done=True,
            color_depth=_depth(self.mode),
            output=None,
        )
        idx = app.run()
        chosen = options[idx]
        self.done(title, chosen.label)
        return chosen.value

    def confirm(self, title: str, *, default: bool = True, yes: str = "Yes", no: str = "No") -> bool:
        return self.select(
            title, [Option(True, yes), Option(False, no)], default=0 if default else 1
        )

    def text(
        self,
        title: str,
        *,
        default: str = "",
        hint: str = "",
        placeholder: str = "",
        secret: bool = False,
        validate: Callable[[str], str | None] | None = None,
        shown_as: Callable[[str], str] | None = None,
    ) -> str:
        """单行输入;secret=True 时屏幕上只显示圆点,答完折叠成「•••• 尾 4 位」。"""
        msg: StyleAndTextTuples = [
            (self._style_frag(theme.AMBER), f"{STEP}  "),
            (self._style_frag(theme.INK, bold=True), title),
            ("", "\n"),
        ]
        if hint:
            msg += [(self._style_frag(theme.FAINT), f"{BAR}  "), (self._style_frag(theme.MUTED), hint), ("", "\n")]
        msg.append((self._style_frag(theme.FAINT), f"{BAR}  "))
        session: PromptSession[str] = PromptSession(
            erase_when_done=True,
            color_depth=_depth(self.mode),
            input_processors=[PasswordProcessor(char="•")] if secret else None,
        )
        value: str = session.prompt(
            msg,
            default=default,
            placeholder=[(self._style_frag(theme.FAINT), placeholder)] if placeholder else None,
            validator=_FnValidator(validate) if validate else None,
            validate_while_typing=False,
        ).strip()
        if shown_as is not None:
            display = shown_as(value)
        elif secret:
            display = mask_secret(value)
        else:
            display = value
        self.done(title, display)
        return value

    @contextmanager
    def spinner(self, message: str) -> Iterator[Spinner]:
        sp = Spinner(self, message)
        sp.start()
        try:
            yield sp
        finally:
            sp.stop()


def mask_secret(value: str) -> str:
    if not value:
        return "(none)"
    tail = value[-4:] if len(value) >= 12 else ""
    return "•" * 10 + tail


class Spinner:
    """◒ ◐ ◓ ◑ 转圈 + 文案;结束时落成 ◇ 成功行或 ▲ 失败行。非 TTY 只打一行。"""

    def __init__(self, p: Prompter, message: str) -> None:
        self.p = p
        self.message = message
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._final: str | None = None
        self._tty = bool(getattr(p.out, "isatty", lambda: False)())
        self.started = time.monotonic()

    def start(self) -> None:
        if not self._tty:
            self.p.write(f"{STEP}  {self.message}")
            return
        self.p.out.write(theme.HIDE_CURSOR)
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def _spin(self) -> None:
        i = 0
        while not self._stop.is_set():
            frame = SPIN_FRAMES[i % len(SPIN_FRAMES)]
            self.p.out.write(f"\r\x1b[2K{self.p.c(frame, theme.AMBER)}  {self.message}")
            self.p.out.flush()
            i += 1
            self._stop.wait(0.09)

    def update(self, message: str) -> None:
        self.message = message

    def succeed(self, text: str) -> None:
        self._final = f"{self.p.c(DONE, theme.OK)}  {text}"

    def fail(self, text: str) -> None:
        self._final = f"{self.p.c(WARN, theme.BAD)}  {self.p.c(text, theme.BAD)}"

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self.p.out.write("\r\x1b[2K" + theme.SHOW_CURSOR)
        if self._final is not None:
            self.p.write(self._final)
            self.p.bar()
        self.p.out.flush()
