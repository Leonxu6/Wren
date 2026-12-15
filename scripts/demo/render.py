"""把 record.py 录下的两段终端会话渲染成 README 用的 GIF + MP4,外加给「减少动效」用的静帧。

    uv run --with pyte --with pexpect --with pillow --with fonttools python scripts/demo/render.py

时间轴按「画面有没有变」来压缩,不按输出字节:
- 画面在变(开场动画、打字、她的气泡一个个出来)→ 真实速度;
- 画面静止超过 HOLD 秒(模型在想、她决定的等待)→ 剪到 HOLD,标题栏右侧写明剪掉了多久。
  第二段开头写明你关掉后过了多久才回来。录像不假装她回得快。

产物写进 docs/media/:wren-tour.gif(内嵌)、wren-tour.mp4(高清全程)。定格 PNG 由 record.py 生成,
这里一并拷过去。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pyte
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import term  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "scripts" / "demo" / "out"
MEDIA = ROOT / "docs" / "media"
FFMPEG = shutil.which("ffmpeg") or "/Users/leon/bin/ffmpeg"

FPS = 10
HOLD = 2.5  # 静止画面最多留几秒
NOTE_FROM = 4.0  # 剪掉超过这么多秒才标出来
BURST = 0.03  # 间隔小于这个的输出算同一次重绘
GIF_WIDTH = 880
GIF_COLORS = 160
STILLS = ("setup", "chat", "xray", "day", "away")


@dataclass
class Segment:
    key: int  # 画面指纹
    start: float  # 真实时间(秒)
    end: float
    note: str = ""  # 标题栏右侧的说明


def screen_key(screen: pyte.Screen, rows: dict[int, int]) -> int:
    """整屏指纹:只重算 pyte 标脏的行。"""
    for y in screen.dirty:
        line = screen.buffer[y]
        rows[y] = hash(tuple(line[x] for x in range(screen.columns)))
    screen.dirty.clear()
    c = screen.cursor
    return hash((tuple(rows.get(y, 0) for y in range(screen.lines)), c.x, c.y, c.hidden))


def segments(rec: term.Recording) -> list[Segment]:
    """把录像切成「画面不变」的段。一次重绘可能分几块到达,BURST 内的算一块。"""
    screen = pyte.Screen(rec.cols, rec.rows)
    stream = pyte.Stream(screen)
    rows: dict[int, int] = {}
    out: list[Segment] = []
    events = rec.events
    i = 0
    while i < len(events):
        t = events[i][0]
        while i < len(events) and events[i][0] - t <= BURST:
            stream.feed(events[i][1])
            i += 1
        start = events[i - 1][0]
        end = events[i][0] if i < len(events) else start + HOLD
        key = screen_key(screen, rows)
        if out and out[-1].key == key:
            out[-1].end = end
        else:
            out.append(Segment(key, start, end))
    return out


def fmt_skip(seconds: float) -> str:
    return f"{round(seconds)}s skipped" if seconds < 90 else f"{round(seconds / 60)} min skipped"


def compress(segs: list[Segment]) -> list[tuple[Segment, float]]:
    """(段, 显示时长)。长静止剪到 HOLD,并在那一段上写明剪了多少。"""
    out = []
    for s in segs:
        real = s.end - s.start
        shown = min(real, HOLD)
        if real - shown >= NOTE_FROM:
            s.note = fmt_skip(real - shown)
        out.append((s, shown))
    return out


def frames(parts: list[tuple[term.Recording, str]]) -> Iterator[tuple[term.Recording, Segment, int]]:
    """按 FPS 采样压缩后的时间轴,产出 (录像, 段, 帧数);相邻同画面合并成一帧多拍。"""
    for rec, opening_note in parts:
        timeline = compress(segments(rec))
        if timeline and opening_note:
            timeline[0][0].note = opening_note
        clock, emitted = 0.0, 0
        last: Segment | None = None
        run = 0
        for seg, shown in timeline:
            clock += shown
            due = round(clock * FPS) - emitted
            if due <= 0:
                continue
            emitted += due
            if last is not None and last.key == seg.key and last.note == seg.note:
                run += due
                continue
            if last is not None:
                yield rec, last, run
            last, run = seg, due
        if last is not None:
            yield rec, last, run + FPS  # 每段结尾多停一秒


class Painter:
    """把段渲染成带窗口框的图;同一画面只渲染一次。"""

    def __init__(self) -> None:
        self.cache: dict[tuple[int, str], Image.Image] = {}
        self.font = ImageFont.truetype(str(term.FONT_DIR / "SFNS.ttf"), 20)

    def collect(self, parts: list[tuple[term.Recording, str]], wanted: set[int]) -> None:
        """重放一遍,只在需要的画面上停下来渲染。"""
        for rec, _ in parts:
            renderer = term.Renderer(rec.cols, rec.rows)
            screen = pyte.Screen(rec.cols, rec.rows)
            stream = pyte.Stream(screen)
            rows: dict[int, int] = {}
            events = rec.events
            i = 0
            while i < len(events):
                t = events[i][0]
                while i < len(events) and events[i][0] - t <= BURST:
                    stream.feed(events[i][1])
                    i += 1
                key = screen_key(screen, rows)
                if key in wanted and (key, "") not in self.cache:
                    self.cache[(key, "")] = term.frame_window(renderer.render(screen))

    def image(self, seg: Segment) -> Image.Image:
        if (seg.key, seg.note) not in self.cache:
            base = self.cache[(seg.key, "")].copy()
            if seg.note:
                d = ImageDraw.Draw(base)
                w = d.textlength(seg.note, font=self.font)
                # frame_window:外边距 36 + 标题栏高 52;字放在标题栏右侧
                d.text((base.width - 36 - 24 - w, 36 + 26 - 12), seg.note, font=self.font, fill="#E9C46A")
            self.cache[(seg.key, seg.note)] = base
        return self.cache[(seg.key, seg.note)]


def write_gif(images: list[Image.Image], counts: list[int], path: Path) -> None:
    scale = GIF_WIDTH / images[0].width
    size = (GIF_WIDTH, round(images[0].height * scale))
    small = [im.resize(size, Image.LANCZOS) for im in images]
    # 全局调色板:避免逐帧调色板导致的闪烁
    sample = small[:: max(1, len(small) // 24)]
    sheet = Image.new("RGB", (size[0], size[1] * len(sample)))
    for n, im in enumerate(sample):
        sheet.paste(im, (0, size[1] * n))
    palette = sheet.quantize(colors=GIF_COLORS, method=Image.Quantize.MEDIANCUT)
    quantized = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in small]
    durations = [round(1000 * n / FPS) for n in counts]
    quantized[0].save(
        path, save_all=True, append_images=quantized[1:], duration=durations, loop=0, optimize=False, disposal=1
    )


def write_mp4(images: list[Image.Image], counts: list[int], path: Path) -> None:
    w, h = images[0].size
    w, h = w - w % 2, h - h % 2
    proc = subprocess.Popen(
        [
            FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-tune", "stillimage",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path),
        ],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None
    for im, n in zip(images, counts, strict=True):
        raw = im.crop((0, 0, w, h)).convert("RGB").tobytes()
        for _ in range(n):
            proc.stdin.write(raw)
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg 失败")


def main() -> None:
    marks = json.loads((OUT / "marks.json").read_text()) if (OUT / "marks.json").exists() else {}
    parts: list[tuple[term.Recording, str]] = [(term.Recording.load(OUT / "part1.cast"), "")]
    if (OUT / "part2.cast").exists():
        away = marks.get("away_s", 0)
        note = f"closed it · back {round(away / 60)} min later" if away >= 90 else f"closed it · back {away}s later"
        parts.append((term.Recording.load(OUT / "part2.cast"), note))

    plan = list(frames(parts))
    painter = Painter()
    painter.collect(parts, {seg.key for _, seg, _ in plan})
    images = [painter.image(seg) for _, seg, _ in plan]
    counts = [n for _, _, n in plan]

    MEDIA.mkdir(parents=True, exist_ok=True)
    write_gif(images, counts, MEDIA / "wren-tour.gif")
    write_mp4(images, counts, MEDIA / "wren-tour.mp4")
    for name in STILLS:
        if (OUT / f"{name}.png").exists():
            shutil.copy(OUT / f"{name}.png", MEDIA / f"{name}.png")
    seconds = sum(counts) / FPS
    for f in ("wren-tour.gif", "wren-tour.mp4"):
        print(f"{f}: {(MEDIA / f).stat().st_size / 1e6:.1f} MB")
    print(f"{len(images)} 帧,{seconds:.0f} 秒")


if __name__ == "__main__":
    main()
