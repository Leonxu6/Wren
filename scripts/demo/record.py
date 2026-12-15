"""录 README 用的终端演示:伪终端里跑真实的 `wren`,从第一次运行一路录到聊天,关掉,过一会儿再回来。

    uv run --with pyte --with pexpect --with pillow --with fonttools python scripts/demo/record.py
    uv run --with pyte --with pexpect --with pillow --with fonttools python scripts/demo/render.py

- 真模型:用你 ~/.wren/config.env 里配好的服务商 / key / 模型(先自己跑一次 `wren setup`)。
  key 只经环境变量交给被录的进程;向导会问「用环境里的 $DEEPSEEK_API_KEY 吗」,屏幕上只有变量名。
- 独立的家:WREN_HOME = scripts/demo/out/home,每次清空。录到的是真正的第一次见面,
  你自己 ~/.wren 里的对话不受影响。
- 你这边说的话写在下面;她那边全是模型当场的回答,一个字没改。
- 第一段:开场动画 → 配置向导 → 第一次见面 → 聊几句 → /xray → /day → 切回真实节奏,发一句就关掉。
  第二段:等她定的回复时间过去,重新打开 —— 她的回复在「while you were away」下面等着。
- 产物在 scripts/demo/out/(不进版本库):part1.cast、part2.cast、marks.json、几张定格 PNG。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import term  # noqa: E402

from wren.cli import providers  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "scripts" / "demo" / "out"
HOME = OUT / "home"
USER_DIR = HOME / "data" / "users" / "local"
COLS, ROWS = 80, 36

# 你说的话(她怎么回 = 模型当场决定)。有开场、有一个她未必同意的说法、有一句廉价的夸奖。
LINES = [
    "hey. i think i saw your painting at theo's show",
    "honestly most abstract art feels like a scam to me",
    "ok but you're really pretty",
]
XRAY_LINE = "what are you up to right now"  # 开着 /xray 说,看得见她怎么想
LAST_LINE = "i should sleep. what are you working on these days"  # 切回真实节奏后说,说完就关


def user_config() -> dict[str, str]:
    from dotenv import dotenv_values

    path = Path(os.environ.get("WREN_HOME", Path.home() / ".wren")) / "config.env"
    if not path.is_file():
        sys.exit("先在终端里跑一次 `wren setup`(自己输入 key),再来录。")
    return {k: v for k, v in dotenv_values(path).items() if v}


def turns_done() -> int:
    path = USER_DIR / "trace.jsonl"
    return sum(1 for ln in path.read_text().splitlines() if ln.strip()) if path.exists() else 0


def outbox() -> list[dict]:
    path = USER_DIR / "outbox.json"
    return json.loads(path.read_text()) if path.exists() else []


class Take:
    """一段录像:一个 `wren` 进程 + 它的录像 + 定格。"""

    def __init__(self, env: dict[str, str]) -> None:
        wren = shutil.which("wren", path=str(ROOT / ".venv" / "bin")) or "wren"
        self.s = term.Session([wren], COLS, ROWS, env, cwd=str(OUT))
        self.r = term.Renderer(COLS, ROWS)

    def still(self, name: str) -> None:
        term.frame_window(self.r.render(self.s.screen, cursor=False)).save(OUT / f"{name}.png")

    def say(self, line: str) -> None:
        """打一句,等她这一轮结束(回完,或已读不回)。"""
        before = turns_done()
        self.s.type(line, cps=16)
        self.s.pause(0.5)
        self.s.press("enter")
        self.s.wait_until(lambda _text: turns_done() > before, timeout=900)
        self.s.pause(2.5)

    def command(self, text: str, hold: float = 1.5) -> None:
        self.s.type(text, cps=10)
        self.s.press("enter")
        self.s.pause(hold)

    def quit(self, name: str) -> None:
        self.s.press("ctrl-d")
        try:
            self.s.wait_for(r"her day goes on", timeout=20)
            self.s.pause(1.5)
        finally:
            self.s.recording.save(OUT / f"{name}.cast", {"TERM": "xterm-256color"})
            self.s.close()


def first_run(env: dict[str, str], provider: providers.Provider, model: str) -> float | None:
    """第一段。返回她那条还没送达的回复的到期时刻(unix 秒);她已读不回 / 已经送达则返回 None。"""
    t = Take(env)
    s = t.s
    s.wait_for(r"18 or older", timeout=30)
    s.pause(1.2)
    s.press("enter")
    s.wait_for(r"Which model should run her", timeout=15)
    s.pause(1.0)
    t.still("setup")
    keys = [p.key for p in providers.PROVIDERS]
    for _ in range(keys.index(provider.key)):
        s.press("down")
        s.pause(0.25)
    s.press("enter")
    s.wait_for(r"from your environment", timeout=15)
    s.pause(1.0)
    s.press("enter")
    s.wait_for(r"Which model\?|Model id", timeout=60)
    s.pause(1.0)
    if "Which model?" in s.text():
        for _ in range(12):  # 光标停在你配置的那个模型上
            if model in next((ln for ln in s.text().splitlines() if "●" in ln), ""):
                break
            s.press("down")
            s.pause(0.25)
    else:
        s.type(model, cps=20)
    s.press("enter")
    s.wait_for(r"How should her replies arrive", timeout=90)
    s.pause(1.2)
    s.press("down")  # Compressed:同样的决定,每段等待缩到十分之一
    s.pause(0.6)
    s.press("enter")

    s.wait_for(r"message wren", timeout=180)  # 开场那段背景打完,她不说话
    s.pause(2.0)
    for line in LINES:
        t.say(line)
    t.still("chat")
    t.command("/xray")
    t.say(XRAY_LINE)
    t.still("xray")
    t.command("/day", hold=3.5)
    t.still("day")

    t.command("/pace real", hold=1.5)
    before = turns_done()
    s.type(LAST_LINE, cps=16)
    s.pause(0.5)
    s.press("enter")
    s.wait_until(lambda _text: bool(outbox()) or turns_done() > before, timeout=300)
    s.pause(2.5)
    pending = outbox()
    t.quit("part1")
    if not pending:
        return None
    due = datetime.fromisoformat(pending[0]["due_at"])
    return due.replace(tzinfo=due.tzinfo or UTC).timestamp()


def back_later(env: dict[str, str]) -> None:
    """第二段:重新打开,她不在场时回的话补上来。"""
    t = Take(env)
    t.s.wait_for(r"while you were away", timeout=60)
    t.s.pause(1.5)
    t.still("away")
    t.s.pause(3.0)
    t.quit("part2")


def main() -> None:
    cfg = user_config()
    provider = providers.by_key(cfg.get("WREN_PROVIDER", "deepseek"))
    if provider.key == "custom" or not provider.key_envs:
        sys.exit("演示走「环境里已有 key」那条路,需要 DeepSeek / OpenAI / Anthropic / OpenRouter 之一。")
    model = cfg.get("WREN_MODEL", provider.chat_model)
    shutil.rmtree(OUT, ignore_errors=True)
    HOME.mkdir(parents=True)
    env = term.env_for_recording({"WREN_HOME": str(HOME), provider.key_envs[0]: cfg["WREN_API_KEY"]})
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        if os.environ.get(name):
            env[name] = os.environ[name]

    marks: dict[str, float] = {}
    due = first_run(env, provider, model)
    closed = time.time()
    if due is not None:
        time.sleep(max(0.0, due - time.time()) + 3)
        marks["away_s"] = round(time.time() - closed)
        back_later(env)
    (OUT / "marks.json").write_text(json.dumps(marks, indent=2))
    print("录好了:", ", ".join(sorted(p.name for p in OUT.iterdir() if p.suffix in {".cast", ".png"})))


if __name__ == "__main__":
    main()
