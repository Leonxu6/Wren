"""`wren doctor`:一眼看出哪儿没接上 —— 配置、模型连通、目录、她的一天、Telegram。

每一项真的去查(模型是真打一通),不是只看变量在不在。有问题返回 1。
"""

from __future__ import annotations

import os
from pathlib import Path

from .. import config
from ..core.world import WorldStore
from . import home, theme
from .prompter import Prompter, mask_secret
from .providers import ping


def _tilde(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".wren-doctor"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        return False
    return True


def run(p: Prompter) -> int:
    p.intro("wren · doctor")
    problems = 0

    def ok(title: str, detail: str = "") -> None:
        p.done(title, detail)

    def bad(title: str, fix: str) -> None:
        nonlocal problems
        problems += 1
        p.warn(title)
        p.bar(fix, theme.MUTED)
        p.bar()

    # 1) 配置
    cfg = home.config_path()
    if cfg.is_file():
        loose = cfg.stat().st_mode & 0o077
        if loose:
            bad(f"{_tilde(cfg)} can be read by other users", f"chmod 600 {cfg}")
        else:
            ok("Config", f"{_tilde(cfg)} · only you can read it")
    elif config.has_api_key():
        ok("Config", "from environment variables (no ~/.wren/config.env)")
    else:
        bad("Not set up yet", "run `wren setup`")

    # 2) 模型:真打一通
    spec = config.primary_model_spec()
    key = spec.api_key or ""
    if config.force_fake():
        ok("Model", "WREN_FAKE_MODEL=1 — offline stand-in, she isn't really there")
    elif not key:
        bad("No API key", "run `wren setup`")
    else:
        with p.spinner(f"Calling {spec.model}…") as sp:
            result = ping(spec.base_url, key, spec.model)
            if result.ok:
                sp.succeed(f"Model · {spec.model} answered in {result.latency_s:.1f}s · key {mask_secret(key)}")
            else:
                sp.fail(f"{spec.model}: {result.error}")
        if not result.ok:
            problems += 1
            p.bar("run `wren setup` to pick another model or key", theme.MUTED)
            p.bar()
        strong = config.settlement_model_spec()
        if result.ok and strong.model != spec.model and strong.api_key:
            with p.spinner(f"Calling {strong.model} (her nightly reflection)…") as sp:
                night = ping(strong.base_url, strong.api_key, strong.model)
                if night.ok:
                    sp.succeed(f"Nightly model · {strong.model} answered in {night.latency_s:.1f}s")
                else:
                    sp.fail(f"{strong.model}: {night.error}")
            if not night.ok:
                problems += 1
                p.bar("set WREN_SETTLEMENT_MODEL in ~/.wren/config.env, or re-run `wren setup`", theme.MUTED)
                p.bar()

    # 3) 节奏
    pace = os.environ.get("WREN_PACE", "real") or "real"
    ok("Pace", "real — she replies when she decides to" if pace == "real" else "quick — every wait cut to a tenth")

    # 4) 目录 + 她的一天
    data, world = config.data_root(), config.world_root()
    if _writable(data):
        ok("Your conversations", _tilde(data))
    else:
        bad(f"Can't write {_tilde(data)}", "check the folder's permissions, or set WREN_HOME")
    if _writable(world):
        today = WorldStore(world).read_today_struct()
        ok("Her day", f"{_tilde(world)} · " + (f"written for {today.date}" if today else "starts the first time you talk"))
    else:
        bad(f"Can't write {_tilde(world)}", "check the folder's permissions, or set WREN_HOME")
    canon = sorted(f.name for f in config.CANON_DIR.glob("*.md"))
    if canon:
        ok("Who she is", f"{len(canon)} canon files · {', '.join(canon)}")
    else:
        bad("Her canon is missing", f"expected markdown files in {config.CANON_DIR} — reinstall wren")

    # 5) Telegram(可选)
    if os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        ok("Telegram", "token saved · `wren telegram` puts her there")
    else:
        ok("Telegram", "optional · `wren telegram` walks you through it")

    p.outro("All good." if not problems else f"{problems} thing{'s' if problems > 1 else ''} to fix.")
    return 0 if not problems else 1
