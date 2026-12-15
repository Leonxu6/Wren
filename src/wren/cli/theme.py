"""终端色板与颜色能力探测。

她的色板从日落走到深夜:咖啡店的灯(琥珀)→ 颜料(陶土 / 玫瑰)→ 失眠的夜(紫 / 蓝)。
truecolor 终端原样输出;只有 256 色的终端(如老版 Terminal.app)自动降到最近的 xterm-256 色;
NO_COLOR / 非 TTY → 不上色。
"""

from __future__ import annotations

import os
import sys
from typing import Literal

ColorMode = Literal["truecolor", "256", "none"]

AMBER = "#F4A261"  # 咖啡店的灯 / 颜料里的赭 —— 她的主色
CORAL = "#E07A5F"
ROSE = "#C06C84"
VIOLET = "#9D7CD8"  # 夜 / 星云
DUSK = "#6C8EBF"
TEAL = "#3AAFA9"  # 她脸上那抹颜料
YOU = "#8ECAE6"  # 你的气泡
INK = "#E8E3DC"
MUTED = "#8E8982"
FAINT = "#5C5853"
OK = "#7BC47F"
WARN = "#E9C46A"
BAD = "#E76F51"

GRADIENT: tuple[str, ...] = (AMBER, CORAL, ROSE, VIOLET, DUSK)

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
ITALIC = "\x1b[3m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

_CUBE = (0, 95, 135, 175, 215, 255)


def color_mode(stream: object = None) -> ColorMode:
    """NO_COLOR > 非 TTY > COLORTERM=truecolor/24bit > 其余一律 256 色(几乎所有现代终端都支持)。"""
    if os.getenv("NO_COLOR"):
        return "none"
    out = stream if stream is not None else sys.stdout
    isatty = getattr(out, "isatty", None)
    if not (callable(isatty) and isatty()) and not os.getenv("FORCE_COLOR"):
        return "none"
    if os.getenv("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return "truecolor"
    return "256"


def hex_rgb(color: str) -> tuple[int, int, int]:
    h = color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02X}{g:02X}{b:02X}"


def to_256(color: str) -> int:
    """hex → 最近的 xterm-256 色号(6×6×6 色立方 vs 24 级灰阶取距离更近者)。"""
    r, g, b = hex_rgb(color)

    def nearest(v: int) -> int:
        return min(range(6), key=lambda i: abs(_CUBE[i] - v))

    ci = (nearest(r), nearest(g), nearest(b))
    cube_rgb = tuple(_CUBE[i] for i in ci)
    cube_idx = 16 + 36 * ci[0] + 6 * ci[1] + ci[2]
    gray_level = max(0, min(23, round((r + g + b) / 3 - 8) // 10))
    gray_v = 8 + 10 * gray_level

    def dist(c: tuple[int, ...]) -> int:
        return (c[0] - r) ** 2 + (c[1] - g) ** 2 + (c[2] - b) ** 2

    if dist((gray_v, gray_v, gray_v)) < dist(cube_rgb):
        return 232 + gray_level
    return cube_idx


def fg(color: str, mode: ColorMode) -> str:
    if mode == "none":
        return ""
    if mode == "truecolor":
        r, g, b = hex_rgb(color)
        return f"\x1b[38;2;{r};{g};{b}m"
    return f"\x1b[38;5;{to_256(color)}m"


def bg(color: str, mode: ColorMode) -> str:
    if mode == "none":
        return ""
    if mode == "truecolor":
        r, g, b = hex_rgb(color)
        return f"\x1b[48;2;{r};{g};{b}m"
    return f"\x1b[48;5;{to_256(color)}m"


def lerp(a: str, b: str, t: float) -> str:
    """两色之间线性插值(t ∈ [0, 1])。"""
    t = max(0.0, min(1.0, t))
    ra, ga, ba = hex_rgb(a)
    rb, gb, bb = hex_rgb(b)
    return rgb_hex(round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def gradient_at(t: float, stops: tuple[str, ...] = GRADIENT) -> str:
    """沿多段渐变取色(t ∈ [0, 1])。"""
    if len(stops) == 1:
        return stops[0]
    t = max(0.0, min(1.0, t))
    seg = t * (len(stops) - 1)
    i = min(int(seg), len(stops) - 2)
    return lerp(stops[i], stops[i + 1], seg - i)
