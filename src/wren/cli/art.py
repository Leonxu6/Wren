"""她的样子:像素肖像 + WREN 字标。纯数据 + 纯渲染(返回带 ANSI 的行),无 I/O。

肖像用半块字符画:一格字符 = 上下两个像素(`▀` 前景 = 上像素,背景 = 下像素)。
她没有头像(canon:No profile picture)——这张像素画是产品的形象,不是她的自拍:
乱糟糟的丸子头、没睡够的眼睑、脸颊上一抹没洗掉的青绿颜料、旧毛衣上的赭色颜料点。
"""

from __future__ import annotations

import random
from collections.abc import Iterable

from . import theme
from .theme import ColorMode

# 24 行 × 23 列像素;`.` = 透明。
PORTRAIT: tuple[str, ...] = (
    ".........hHHh..........",
    "........HHHHHH.........",
    ".........HrrH..........",
    ".......KHHHHHHK........",
    ".....HHHhHHHHHHHH......",
    "....HHHHHHHHHHHhHH.....",
    "...HHHHHHHHHHHHHHHH....",
    "...HHHHHHHHSSSHHHHHH...",
    "..hHHHHHSSSSSSSSHHHHH..",
    "..HHHHSSSSSSSSSSSSHHH..",
    "..HhHSSSSSSSSSSSSSSHH..",
    "..HHHSlllSSSSSSlllSHH..",
    "..HHHSeeeSSSSSSeeeSHH..",
    "..hHHSSSSSSSSSSSSSSHh..",
    "...HHSbSSSSssSSSpbbH...",
    "...HHSSSSSSSSSSSppSH...",
    "...hHHSSSSSmmSSSSSHH...",
    "....HHHSSSSSSSSSSHH....",
    "....Hh..sSSSSSSs..H....",
    "....H.....SSSS.....h...",
    "..........nSSn.........",
    "..GGGGGGGwSSSSwGGGGGG..",
    ".GGGGGGGGGwwwwGGGGGGGG.",
    "GGgGGGGGGGGGGGGGoGGGgGG",
)

PALETTE: dict[str, str] = {
    "K": "#1A1214",  # 发丝最暗处
    "H": "#2E1F1C",  # 头发
    "h": "#55392C",  # 头发高光 / 散落的发丝
    "S": "#F2CDB0",  # 皮肤
    "s": "#DCA88A",  # 皮肤阴影
    "n": "#CF9F82",  # 脖子阴影
    "l": "#C58F7C",  # 眼睑 —— 没睡够
    "e": "#2B2136",  # 眼睛
    "b": "#E89C8E",  # 脸颊
    "m": "#B4636B",  # 嘴
    "p": theme.TEAL,  # 脸上没洗掉的颜料
    "o": "#E9C46A",  # 毛衣上的赭色颜料点
    "r": "#C8553D",  # 发圈
    "G": "#5E6E5B",  # 旧毛衣
    "g": "#48553F",
    "w": "#E9E1D3",  # 领口
}

# 眨眼:眼睑落下(眼睑行变皮肤,眼睛行变成一道眼睑线)。
_EYE_LID_ROW, _EYE_ROW = 11, 12
BLINK: dict[int, str] = {
    _EYE_LID_ROW: PORTRAIT[_EYE_LID_ROW].replace("l", "S"),
    _EYE_ROW: PORTRAIT[_EYE_ROW].replace("e", "l"),
}

PORTRAIT_WIDTH = max(len(r) for r in PORTRAIT)
PORTRAIT_ROWS = (len(PORTRAIT) + 1) // 2  # 终端里占几行

# ANSI Shadow 字体的 WREN(36 列 × 6 行)。
LOGO: tuple[str, ...] = (
    "██╗    ██╗██████╗ ███████╗███╗   ██╗",
    "██║    ██║██╔══██╗██╔════╝████╗  ██║",
    "██║ █╗ ██║██████╔╝█████╗  ██╔██╗ ██║",
    "██║███╗██║██╔══██╗██╔══╝  ██║╚██╗██║",
    "╚███╔███╔╝██║  ██║███████╗██║ ╚████║",
    " ╚══╝╚══╝ ╚═╝  ╚═╝╚══════╝╚═╝  ╚═══╝",
)
LOGO_WIDTH = max(len(r) for r in LOGO)

TAGLINE = "she's an AI. she just doesn't act like one."
SUBLINE = "her own day · her own moods · she remembers you"


def portrait_grid(*, blink: bool = False) -> list[str]:
    rows = [r.ljust(PORTRAIT_WIDTH, ".") for r in PORTRAIT]
    if blink:
        for i, row in BLINK.items():
            rows[i] = row.ljust(PORTRAIT_WIDTH, ".")
    return rows


def halfblock(grid: list[str], mode: ColorMode, *, visible: set[tuple[int, int]] | None = None) -> list[str]:
    """像素网格 → 终端行(每行两像素高)。visible 给定时只画其中的像素(溶解入场动画用)。"""
    rows = list(grid)
    width = max((len(r) for r in rows), default=0)
    if len(rows) % 2:
        rows.append("." * width)

    def color_at(x: int, y: int) -> str | None:
        if visible is not None and (x, y) not in visible:
            return None
        row = rows[y]
        return PALETTE.get(row[x]) if x < len(row) else None

    out: list[str] = []
    for y in range(0, len(rows), 2):
        cells: list[str] = []
        for x in range(width):
            top, bottom = color_at(x, y), color_at(x, y + 1)
            if mode == "none":
                cells.append("█" if top and bottom else "▀" if top else "▄" if bottom else " ")
            elif top and bottom:
                cells.append(f"{theme.fg(top, mode)}{theme.bg(bottom, mode)}▀{theme.RESET}")
            elif top:
                cells.append(f"{theme.fg(top, mode)}▀{theme.RESET}")
            elif bottom:
                cells.append(f"{theme.fg(bottom, mode)}▄{theme.RESET}")
            else:
                cells.append(" ")
        out.append("".join(cells))
    return out


def portrait_pixels() -> list[tuple[int, int]]:
    """肖像里所有非透明像素的坐标。"""
    return [
        (x, y) for y, row in enumerate(PORTRAIT) for x, c in enumerate(row) if c in PALETTE
    ]


def dissolve_order(seed: int = 23) -> list[tuple[int, int]]:
    """溶解入场的像素出现顺序:随机但可复现(录屏每次一样),整体自下而上浮现。"""
    rng = random.Random(seed)
    pixels = portrait_pixels()
    height = len(PORTRAIT)
    return sorted(pixels, key=lambda p: (height - p[1]) * 0.35 + rng.random() * height)


_SHADOW_CHARS = set("╗║╔═╝╚")


def logo_lines(mode: ColorMode, *, reveal: float = 1.0, shine: float | None = None) -> list[str]:
    """字标:横向渐变上色。reveal ∈ [0,1] = 从左往右露出的比例;shine = 扫过的高光列位置(0..1)。"""
    shown = round(LOGO_WIDTH * max(0.0, min(1.0, reveal)))
    out: list[str] = []
    for row in LOGO:
        cells: list[str] = []
        for x, ch in enumerate(row.ljust(LOGO_WIDTH)):
            if x >= shown or ch == " ":
                cells.append(" ")
                continue
            color = theme.gradient_at(x / (LOGO_WIDTH - 1))
            if ch in _SHADOW_CHARS:
                color = theme.lerp(color, "#1C1A1F", 0.45)  # 阴影笔画压暗,字形更立体
            if shine is not None:
                glow = max(0.0, 1.0 - abs(x / LOGO_WIDTH - shine) * 7)
                color = theme.lerp(color, "#FFF6E8", glow * 0.85)
            cells.append(f"{theme.fg(color, mode)}{ch}{theme.RESET}" if mode != "none" else ch)
        out.append("".join(cells))
    return out


def gradient_text(text: str, mode: ColorMode, stops: Iterable[str] = theme.GRADIENT) -> str:
    """整段文字沿渐变上色(标语用)。"""
    stops_t = tuple(stops)
    if mode == "none" or not text:
        return text
    n = max(1, len(text) - 1)
    return "".join(
        f"{theme.fg(theme.gradient_at(i / n, stops_t), mode)}{ch}" for i, ch in enumerate(text)
    ) + theme.RESET
