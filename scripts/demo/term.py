"""终端录屏工具:伪终端里跑真实命令 → 录下输出(asciicast v2)→ pyte 回放 → 渲染成 PNG / 视频。

只用来生成 README 里的演示素材,不是产品运行时的一部分,依赖也不进 uv.lock:

    uv run --with pyte --with pexpect --with pillow --with fonttools python scripts/demo/<script>.py

渲染走 macOS 自带字体(Menlo → Apple Symbols → Arial Unicode → Hiragino → Apple Color Emoji),
半块 / 整块字符直接画成矩形,保证像素画逐像素对齐(字体里的 ▀ 常有缝)。
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pexpect
import pyte
from fontTools.ttLib import TTCollection, TTFont
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path("/System/Library/Fonts")
FALLBACKS: list[tuple[Path, int]] = [
    (FONT_DIR / "Menlo.ttc", 0),
    (FONT_DIR / "Apple Symbols.ttf", 0),
    (FONT_DIR / "Supplemental" / "Arial Unicode.ttf", 0),
    (FONT_DIR / "Hiragino Sans GB.ttc", 0),
]
EMOJI_FONT = FONT_DIR / "Apple Color Emoji.ttc"

DEFAULT_FG = "#E8E3DC"
DEFAULT_BG = "#17161C"
NAMED = {
    "black": "#1E1D24", "red": "#E76F51", "green": "#7BC47F", "brown": "#E9C46A",
    "yellow": "#E9C46A", "blue": "#6C8EBF", "magenta": "#C06C84", "cyan": "#3AAFA9",
    "white": "#D9D4CC", "brightblack": "#5C5853", "brightred": "#F28B70",
    "brightgreen": "#9AD99D", "brightyellow": "#F3D98B", "brightblue": "#8EAEDB",
    "brightmagenta": "#D98AA3", "brightcyan": "#6FD0CA", "brightwhite": "#FFFFFF",
}


def _hex(c: str, default: str) -> str:
    if c in ("default", "", None):
        return default
    if c in NAMED:
        return NAMED[c]
    if re.fullmatch(r"[0-9a-fA-F]{6}", c):
        return "#" + c
    return default


class Fonts:
    """按字符挑能显示它的第一个字体(cmap 查表,缓存)。"""

    def __init__(self, size: int) -> None:
        self.size = size
        self._faces: list[tuple[set[int], dict[str, ImageFont.FreeTypeFont]]] = []
        for path, idx in FALLBACKS:
            if not path.exists():
                continue
            tt = TTCollection(str(path)).fonts[idx] if path.suffix == ".ttc" else TTFont(str(path))
            cmap = set(tt.getBestCmap())
            styles = {"regular": ImageFont.truetype(str(path), size, index=idx)}
            if path.name == "Menlo.ttc":  # Menlo 自带粗 / 斜 / 粗斜
                styles["bold"] = ImageFont.truetype(str(path), size, index=1)
                styles["italic"] = ImageFont.truetype(str(path), size, index=2)
                styles["bolditalic"] = ImageFont.truetype(str(path), size, index=3)
            self._faces.append((cmap, styles))
        self.emoji = ImageFont.truetype(str(EMOJI_FONT), 160) if EMOJI_FONT.exists() else None
        base = self._faces[0][1]["regular"]
        self.cell_w = round(base.getlength("M"))
        ascent, descent = base.getmetrics()
        self.cell_h = round((ascent + descent) * 1.18)
        self.baseline_pad = (self.cell_h - (ascent + descent)) // 2
        self._cache: dict[tuple[str, str], ImageFont.FreeTypeFont | None] = {}

    def pick(self, ch: str, style: str) -> ImageFont.FreeTypeFont | None:
        key = (ch, style)
        if key not in self._cache:
            found = None
            for cmap, styles in self._faces:
                if ord(ch[0]) in cmap:
                    found = styles.get(style, styles["regular"])
                    break
            self._cache[key] = found
        return self._cache[key]


def _is_emoji(ch: str) -> bool:
    cp = ord(ch[0])
    return cp >= 0x1F000 or 0x2600 <= cp <= 0x27BF and cp not in (0x2713, 0x2726, 0x263E)


@dataclass
class Renderer:
    cols: int
    rows: int
    font_size: int = 26
    fonts: Fonts = field(init=False)

    def __post_init__(self) -> None:
        self.fonts = Fonts(self.font_size)
        self._emoji_cache: dict[str, Image.Image] = {}

    @property
    def size(self) -> tuple[int, int]:
        return self.cols * self.fonts.cell_w, self.rows * self.fonts.cell_h

    def _emoji(self, ch: str, height: int) -> Image.Image | None:
        if self.fonts.emoji is None:
            return None
        if ch not in self._emoji_cache:
            img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((0, 0), ch, font=self.fonts.emoji, embedded_color=True)
            bbox = img.getbbox()
            if bbox is None:
                return None
            img = img.crop(bbox)
            scale = height / img.height
            self._emoji_cache[ch] = img.resize(
                (max(1, round(img.width * scale)), height), Image.LANCZOS
            )
        return self._emoji_cache[ch]

    def render(self, screen: pyte.Screen, *, cursor: bool = True) -> Image.Image:
        cw, chh = self.fonts.cell_w, self.fonts.cell_h
        img = Image.new("RGB", self.size, DEFAULT_BG)
        draw = ImageDraw.Draw(img)
        for y in range(self.rows):
            line = screen.buffer[y]
            x = 0
            while x < self.cols:
                cell = line[x]
                ch = cell.data or " "
                fg, bgc = _hex(cell.fg, DEFAULT_FG), _hex(cell.bg, DEFAULT_BG)
                if cell.reverse:
                    fg, bgc = bgc, fg
                px, py = x * cw, y * chh
                wide = x + 1 < self.cols and line[x + 1].data == "" and ch != " "
                width_cells = 2 if wide else 1
                if bgc != DEFAULT_BG:
                    draw.rectangle([px, py, px + cw * width_cells - 1, py + chh - 1], fill=bgc)
                self._glyph(img, draw, ch, px, py, fg, bgc, cell, width_cells)
                x += width_cells
        if cursor and not screen.cursor.hidden:
            cx, cy = screen.cursor.x * cw, screen.cursor.y * chh
            draw.rectangle([cx, cy + 3, cx + max(2, cw // 7), cy + chh - 4], fill="#F4A261")
        return img

    def _glyph(
        self, img: Image.Image, draw: ImageDraw.ImageDraw, ch: str, px: int, py: int,
        fg: str, bgc: str, cell: Any, width_cells: int,
    ) -> None:
        cw, chh = self.fonts.cell_w, self.fonts.cell_h
        half = chh // 2
        blocks = {
            "▀": (0, 0, cw, half), "▄": (0, half, cw, chh), "█": (0, 0, cw, chh),
            "▌": (0, 0, cw // 2, chh), "▐": (cw // 2, 0, cw, chh),
            "▍": (0, 0, round(cw * 3 / 8), chh), "▎": (0, 0, round(cw / 4), chh),
            "▏": (0, 0, max(2, round(cw / 8)), chh), "▕": (cw - max(2, round(cw / 8)), 0, cw, chh),
        }
        if ch in blocks:
            x0, y0, x1, y1 = blocks[ch]
            draw.rectangle([px + x0, py + y0, px + x1 - 1, py + y1 - 1], fill=fg)
            return
        if ch == " ":
            return
        if _is_emoji(ch):
            em = self._emoji(ch, int(chh * 0.82))
            if em is not None:
                ox = px + (cw * width_cells - em.width) // 2
                img.paste(em, (ox, py + (chh - em.height) // 2), em)
                return
        style = (
            "bolditalic" if cell.bold and cell.italics else
            "bold" if cell.bold else "italic" if cell.italics else "regular"
        )
        font = self.fonts.pick(ch, style)
        if font is None:
            return
        draw.text((px, py + self.fonts.baseline_pad), ch, font=font, fill=fg)
        if cell.underscore:
            draw.line([px, py + chh - 3, px + cw * width_cells, py + chh - 3], fill=fg, width=2)


def frame_window(term: Image.Image, title: str = "wren", *, pad: int = 28, scale: float = 1.0) -> Image.Image:
    """套一层 macOS 风格窗口:圆角、标题栏、红黄绿三个点,外面一圈留白背景。"""
    bar = 52
    w, h = term.width + pad * 2, term.height + pad + bar
    margin = 36
    canvas = Image.new("RGB", (w + margin * 2, h + margin * 2), "#0E0D12")
    win = Image.new("RGB", (w, h), DEFAULT_BG)
    d = ImageDraw.Draw(win)
    d.rectangle([0, 0, w, bar], fill="#211F27")
    for i, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = 26 + i * 26
        d.ellipse([cx - 8, bar // 2 - 8, cx + 8, bar // 2 + 8], fill=color)
    title_font = ImageFont.truetype(str(FONT_DIR / "SFNS.ttf"), 22)
    tw = d.textlength(title, font=title_font)
    d.text(((w - tw) / 2, bar // 2 - 13), title, font=title_font, fill="#8E8982")
    win.paste(term, (pad, bar + pad // 2))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=255)
    canvas.paste(win, (margin, margin), mask)
    ImageDraw.Draw(canvas).rounded_rectangle(
        [margin, margin, margin + w - 1, margin + h - 1], radius=18, outline="#2E2B35", width=2
    )
    if scale != 1.0:
        canvas = canvas.resize((round(canvas.width * scale), round(canvas.height * scale)), Image.LANCZOS)
    return canvas


# ---------- 录制 ----------


@dataclass
class Recording:
    cols: int
    rows: int
    events: list[tuple[float, str]] = field(default_factory=list)  # (秒, 输出文本)

    def save(self, path: Path, env: dict[str, str] | None = None) -> None:
        header = {"version": 2, "width": self.cols, "height": self.rows, "env": env or {}}
        with path.open("w", encoding="utf-8") as f:
            f.write(json.dumps(header) + "\n")
            for t, data in self.events:
                f.write(json.dumps([round(t, 4), "o", data]) + "\n")

    @classmethod
    def load(cls, path: Path) -> Recording:
        lines = path.read_text(encoding="utf-8").splitlines()
        header = json.loads(lines[0])
        rec = cls(header["width"], header["height"])
        for ln in lines[1:]:
            t, kind, data = json.loads(ln)
            if kind == "o":
                rec.events.append((float(t), data))
        return rec


class _AnsweringScreen(pyte.Screen):
    """会回答「光标在哪」(CPR)的屏幕。真终端都会答;prompt_toolkit 靠它知道下面还剩几行(底栏要用)。"""

    def __init__(self, cols: int, rows: int, answer: Callable[[str], None]) -> None:
        super().__init__(cols, rows)
        self._answer = answer

    def write_process_input(self, data: str) -> None:
        self._answer(data)


class Session:
    """在伪终端里驱动一个真实进程:像人一样打字、按键、等画面出现某句话。全程录下输出。"""

    def __init__(self, argv: list[str], cols: int, rows: int, env: dict[str, str], cwd: str | None = None) -> None:
        self.cols, self.rows = cols, rows
        self.recording = Recording(cols, rows)
        self.screen = _AnsweringScreen(cols, rows, lambda data: self.child.send(data))
        self.stream = pyte.Stream(self.screen)
        self._lock = threading.Lock()
        self._t0 = time.monotonic()
        self.child = pexpect.spawn(
            argv[0], argv[1:], env=env, cwd=cwd, dimensions=(rows, cols), encoding="utf-8",
            codec_errors="replace",
        )
        self._alive = True
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        while self._alive:
            try:
                data = self.child.read_nonblocking(65536, timeout=0.05)
            except pexpect.TIMEOUT:
                continue
            except pexpect.EOF:
                break
            with self._lock:
                self.recording.events.append((time.monotonic() - self._t0, data))
                self.stream.feed(data)
        self._alive = False

    def text(self) -> str:
        with self._lock:
            return "\n".join(self.screen.display)

    def wait_for(self, pattern: str, timeout: float = 120.0) -> None:
        deadline = time.monotonic() + timeout
        rx = re.compile(pattern)
        while time.monotonic() < deadline:
            if rx.search(self.text()):
                return
            if not self._alive:
                break
            time.sleep(0.05)
        raise TimeoutError(f"画面里一直没出现 {pattern!r}\n----\n{self.text()}")

    def wait_until(self, check: Callable[[str], bool], timeout: float = 120.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if check(self.text()):
                return
            time.sleep(0.05)
        raise TimeoutError(f"条件一直没满足\n----\n{self.text()}")

    def type(self, text: str, cps: float = 14.0, jitter: float = 0.35) -> None:
        """按人的速度打字(每秒 cps 个字,带随机抖动;空格和标点后稍停)。"""
        import random

        rng = random.Random(len(text))
        for ch in text:
            self.child.send(ch)
            pause = 1.0 / cps * (1 + rng.uniform(-jitter, jitter))
            if ch in " ,.?":
                pause *= 1.6
            time.sleep(pause)

    def press(self, key: str) -> None:
        keys = {"enter": "\r", "up": "\x1b[A", "down": "\x1b[B", "ctrl-d": "\x04", "ctrl-c": "\x03"}
        self.child.send(keys.get(key, key))

    def pause(self, seconds: float) -> None:
        time.sleep(seconds)

    def close(self) -> None:
        self._alive = False
        if self.child.isalive():
            self.child.terminate(force=True)


# ---------- 回放 ----------


def replay(rec: Recording, *, idle_cap: float = 1.2, speed: float = 1.0) -> Iterator[tuple[float, pyte.Screen]]:
    """按时间回放:每批输出喂进 pyte 后产出一次 (显示时刻, 屏幕)。长时间无输出被压到 idle_cap 秒。"""
    screen = pyte.Screen(rec.cols, rec.rows)
    stream = pyte.Stream(screen)
    shown = 0.0
    last = 0.0
    for t, data in rec.events:
        gap = (t - last) / speed
        shown += min(gap, idle_cap)
        last = t
        stream.feed(data)
        yield shown, screen


def env_for_recording(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "TERM": "xterm-256color",
        "COLORTERM": "truecolor",
        "LANG": "en_US.UTF-8",
        "LC_ALL": "en_US.UTF-8",
    }
    env.update(extra or {})
    return env
