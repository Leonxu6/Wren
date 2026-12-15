"""`wren`:在终端里认识她。

    wren              开聊(第一次:开场动画 → 配置向导 → 开聊)
    wren setup        重新配置:模型 / key / 她回消息的节奏
    wren doctor       体检:配置、连通、目录、她的一天
    wren telegram     把她接到 Telegram(要一个 @BotFather 的 token)
"""

from __future__ import annotations

import argparse
import os
import sys

from .. import __version__, config
from . import home, splash, theme, wizard
from .prompter import Prompter

_EPILOG = """\
inside the chat:  /day  /xray  /pace  /delete  /quit
config lives in ~/.wren (set WREN_HOME to move it)."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wren",
        description="She's an AI. She just doesn't act like one.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"wren {__version__}")
    parser.add_argument("--no-intro", action="store_true", help="skip the opening animation")
    sub = parser.add_subparsers(dest="cmd", metavar="command")
    sub.add_parser("chat", help="talk to her (the default)")
    sub.add_parser("setup", help="pick the model, the key and how her replies arrive")
    sub.add_parser("doctor", help="check that everything is wired up")
    sub.add_parser("telegram", help="run her as your own Telegram bot")
    return parser


def _ready() -> bool:
    return config.force_fake() or config.has_api_key()


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _chat(no_intro: bool) -> int:
    if not _interactive():
        print("wren needs an interactive terminal.", file=sys.stderr)
        return 2
    if not _ready():
        splash.play("static" if no_intro else "full")
        if not wizard.run(Prompter(), first_run=True):
            return 1
    elif not no_intro:
        splash.play("short")
    from .chat import run  # prompt_toolkit 的聊天界面:只在真开聊时才加载

    return run(animate=not no_intro)


def _setup(no_intro: bool) -> int:
    if not _interactive():
        print("wren setup needs an interactive terminal.", file=sys.stderr)
        return 2
    first = not home.is_configured()
    splash.play("static" if no_intro else ("full" if first else "short"))
    p = Prompter()
    if not wizard.run(p, first_run=first):
        return 1
    p.write("  " + p.c("run `wren` to talk to her.", theme.MUTED))
    p.write()
    return 0


def _telegram() -> int:
    p = Prompter()
    if not _ready():
        p.warn("Set up her model first: run `wren setup`.")
        return 1
    if not os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        if not _interactive():
            print("TELEGRAM_BOT_TOKEN is not set.", file=sys.stderr)
            return 2
        p.intro("wren · telegram")
        p.note(
            "Put her on Telegram",
            [
                "Message @BotFather, send /newbot, and copy the token it gives you.",
                "She runs on this machine for as long as this command runs.",
            ],
        )
        token = p.text(
            "Bot token",
            secret=True,
            validate=lambda s: None if ":" in s and len(s.strip()) > 20 else "that doesn't look like a bot token",
        )
        home.write_config({"TELEGRAM_BOT_TOKEN": token})
        os.environ["TELEGRAM_BOT_TOKEN"] = token
        p.outro("Saved. Starting her up…")
    from ..bot.app import main as bot_main  # 只有这条路需要 telegram 依赖

    bot_main()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home.activate()
    try:
        if args.cmd == "setup":
            return _setup(args.no_intro)
        if args.cmd == "doctor":
            from . import doctor

            return doctor.run(Prompter())
        if args.cmd == "telegram":
            return _telegram()
        return _chat(args.no_intro)
    except KeyboardInterrupt:
        sys.stdout.write("\n")
        return 130


if __name__ == "__main__":
    sys.exit(main())
