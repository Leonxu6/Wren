"""CLI 的样子:色板降级、像素肖像、字标、开场动画的静态帧(不碰真终端)。"""

from __future__ import annotations

import io
import re

import pytest

from wren.cli import art, splash, theme

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def visible(s: str) -> str:
    return _ANSI.sub("", s)


def test_to_256_maps_the_extremes() -> None:
    assert theme.to_256("#000000") == 16
    assert theme.to_256("#FFFFFF") == 231
    assert 232 <= theme.to_256("#808080") <= 255  # 中灰落在灰阶


def test_fg_follows_color_mode() -> None:
    assert theme.fg("#F4A261", "truecolor") == "\x1b[38;2;244;162;97m"
    assert theme.fg("#F4A261", "256").startswith("\x1b[38;5;")
    assert theme.fg("#F4A261", "none") == ""


def test_gradient_endpoints() -> None:
    assert theme.gradient_at(0.0) == theme.GRADIENT[0]
    assert theme.gradient_at(1.0) == theme.GRADIENT[-1]


def test_no_color_and_non_tty_mean_plain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    assert theme.color_mode(io.StringIO()) == "none"
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert theme.color_mode(io.StringIO()) == "none"


def test_portrait_renders_two_pixels_per_row() -> None:
    lines = art.halfblock(art.portrait_grid(), "truecolor")
    assert len(lines) == art.PORTRAIT_ROWS == 12
    assert all(len(visible(ln)) == art.PORTRAIT_WIDTH for ln in lines)


def test_blink_only_touches_the_eyes() -> None:
    open_, closed = art.portrait_grid(), art.portrait_grid(blink=True)
    changed = [i for i, (a, b) in enumerate(zip(open_, closed, strict=True)) if a != b]
    assert changed == [11, 12]
    assert "e" not in closed[12]


def test_logo_reveal_goes_left_to_right() -> None:
    hidden = art.logo_lines("none", reveal=0.0)
    assert all(not ln.strip() for ln in hidden)
    full = art.logo_lines("none")
    assert full[0].startswith("██╗") and len(full[0]) == art.LOGO_WIDTH


def test_dissolve_order_is_reproducible() -> None:
    assert art.dissolve_order() == art.dissolve_order()
    assert set(art.dissolve_order()) == set(art.portrait_pixels())


def test_frame_lines_line_up() -> None:
    """肖像列每行等宽,右侧字标 / 标语才能对齐在同一列起笔。"""
    lines = [visible(ln) for ln in splash.frame("truecolor")]
    logo_cols = {ln.index("█") for ln in lines if "█" in ln[2 + art.PORTRAIT_WIDTH :]}
    assert len(lines) == art.PORTRAIT_ROWS
    assert all(c >= 2 + art.PORTRAIT_WIDTH for c in logo_cols)
    starts = {ln.find("she's") for ln in lines if "she's" in ln}
    assert starts == {2 + art.PORTRAIT_WIDTH + 4}


@pytest.mark.parametrize(
    ("columns", "expect"),
    [(100, "she's an AI"), (50, "██╗"), (30, "wren —")],
)
def test_static_frame_degrades_with_width(columns: int, expect: str) -> None:
    text = "\n".join(visible(ln) for ln in splash.static_lines("truecolor", columns))
    assert expect in text


def test_play_on_a_pipe_is_static_and_quick() -> None:
    out = io.StringIO()
    splash.play("full", stream=out, columns=100)
    text = visible(out.getvalue())
    assert art.TAGLINE in text
    assert "\x1b[?25l" not in out.getvalue()  # 没有动画:不藏光标、不重画
