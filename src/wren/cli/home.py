"""~/.wren:CLI 的家。config.env(模型 / key / 节奏,仅本人可读)+ data/(你们的对话)+ world/(她的日子)。

读取优先级:真实环境变量 > 仓库 .env(开发时)> ~/.wren/config.env。
`activate()` 在 `wren` 启动时调用一次;测试 / 旧入口(wren-bot、eval)都不读这里。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from dotenv import dotenv_values

from .. import config

# 向导负责写的键(顺序 = 写入 config.env 的顺序)
MANAGED_KEYS = (
    "WREN_PROVIDER",
    "WREN_BASE_URL",
    "WREN_API_KEY",
    "WREN_MODEL",
    "WREN_SETTLEMENT_MODEL",
    "WREN_JUDGE_MODEL",
    "WREN_PACE",
    "TELEGRAM_BOT_TOKEN",
)

PACES = {"real": 1.0, "quick": 0.1}

_HEADER = """\
# Wren — written by `wren setup`. Only you can read this file (chmod 600).
# Re-run `wren setup` to change it, or edit by hand: one KEY=value per line, no inline comments.
"""


def home() -> Path:
    return config.wren_home()


def config_path() -> Path:
    return home() / "config.env"


def data_root() -> Path:
    return home() / "data" / "users"


def world_root() -> Path:
    return home() / "world"


def read_config() -> dict[str, str]:
    path = config_path()
    if not path.is_file():
        return {}
    return {k: v for k, v in dotenv_values(path).items() if v is not None}


def write_config(values: dict[str, str]) -> Path:
    """合并写入 config.env(原子替换 + 600 权限)。值为空串 = 删除该键。"""
    merged = read_config()
    for k, v in values.items():
        if v == "":
            merged.pop(k, None)
        else:
            merged[k] = v
    ordered = [k for k in MANAGED_KEYS if k in merged] + sorted(k for k in merged if k not in MANAGED_KEYS)
    body = _HEADER + "".join(f"{k}={_quote(merged[k])}\n" for k in ordered)
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config.", suffix=".env")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return path


def _quote(value: str) -> str:
    if value and all(c.isalnum() or c in "-_.:/@+" for c in value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def is_configured() -> bool:
    cfg = read_config()
    return bool(cfg.get("WREN_MODEL") and cfg.get("WREN_API_KEY"))


def activate(*, override: bool = False) -> None:
    """把 ~/.wren 的配置装进本进程:config.env 的键(真实 env 已有的不覆盖,除非 override),
    数据 / 世界根指向 ~/.wren(除非已显式设了非空值),节奏换算成回复延迟倍率。"""
    for k, v in read_config().items():
        if override or not os.environ.get(k, "").strip():
            os.environ[k] = v
    if not os.environ.get("WREN_DATA_ROOT", "").strip():
        os.environ["WREN_DATA_ROOT"] = str(data_root())
    if not os.environ.get("WREN_WORLD_ROOT", "").strip():
        os.environ["WREN_WORLD_ROOT"] = str(world_root())
    pace = os.environ.get("WREN_PACE", "real").strip().lower()
    if override or not os.environ.get("WREN_REPLY_DELAY_SCALE", "").strip():
        os.environ["WREN_REPLY_DELAY_SCALE"] = str(PACES.get(pace, 1.0))
