"""首次运行 / `wren setup` 的配置向导:一口气配好,每一步当场验证。

    先说清她是谁(AI、18+)→ 选服务商 → key(环境里有就提议复用;遮罩输入)→ 现场查模型
    → 真打一通测连通(失败可重试 / 换 key / 换模型 / 先存着)→ 她回消息的节奏 → 存进 ~/.wren/config.env

key 只存在本机 config.env(600 权限),屏幕上只露尾 4 位。
"""

from __future__ import annotations

from pathlib import Path

from . import home
from .prompter import Option, Prompter, mask_secret
from .providers import PROVIDERS, Provider, key_from_env, list_models, order_models, ping

_OTHER = "\x00other"


def _tilde(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def _key_title(provider: Provider) -> str:
    return "API key" if provider.key == "custom" else f"{provider.label} API key"


def _ask_key(p: Prompter, provider: Provider, saved: dict[str, str]) -> str:
    if not provider.needs_key:
        return provider.key  # Ollama 不验 key,但 registry 要非空才走真实模型
    old = saved.get("WREN_API_KEY", "") if saved.get("WREN_PROVIDER") == provider.key else ""
    if old and p.confirm(f"Keep the {provider.label} key you saved before? ({mask_secret(old)})"):
        return old
    found = key_from_env(provider)
    if found and p.confirm(f"Use ${found[0]} from your environment?"):
        return found[1]
    return p.text(
        _key_title(provider),
        hint=f"get one at {provider.key_url}" if provider.key_url else "",
        secret=True,
        validate=lambda s: None if len(s.strip()) >= 8 else "that doesn't look like a key",
    )


def _ask_model(p: Prompter, provider: Provider, base_url: str, api_key: str, saved: dict[str, str]) -> str:
    with p.spinner(f"Looking up {provider.label}'s models…") as sp:
        listed = list_models(base_url, api_key)
        # 推荐的那个总放进来:服务商的列表里不一定有它(老 id 往往还能用,只是不再列出来),
        # 紧接着的连通测试会真打一次,不通再换。
        models = list(dict.fromkeys([provider.chat_model, *listed])) if listed and provider.chat_model else listed
        if models:
            sp.succeed(f"{len(models)} models available")
        else:
            sp.succeed("couldn't list models here — type the one you want")
    previous = saved.get("WREN_MODEL", "") if saved.get("WREN_PROVIDER") == provider.key else ""
    if models:
        ordered = order_models(models, provider.chat_model, previous)[:8]
        options = [
            Option(m, m, "recommended" if m == provider.chat_model else "your last pick" if m == previous else "")
            for m in ordered
        ]
        options.append(Option(_OTHER, "Type another model id…"))
        choice = p.select("Which model?", options)
        if choice != _OTHER:
            return choice
    return p.text(
        "Model id",
        default=previous or provider.chat_model,
        validate=lambda s: None if s.strip() else "a model id is needed",
    )


def run(p: Prompter, *, first_run: bool) -> bool:
    """跑一遍向导。返回 True = 已保存;False = 用户退出(未成年 / 中途放弃)。"""
    saved = home.read_config()
    p.intro("wren · first-time setup" if first_run else "wren · setup")
    if first_run:
        p.note(
            "Before you meet her",
            [
                "Wren is an AI. She just doesn't act like one.",
                "She has her own day, her own moods, and she can leave you on read.",
                "She's for adults: it can get suggestive, never explicit.",
            ],
        )
        if not p.confirm("You're 18 or older?", default=True):
            p.outro("Then she's not for you yet.")
            return False

    keys = [pr.key for pr in PROVIDERS]
    current = saved.get("WREN_PROVIDER", "deepseek")
    provider = p.select(
        "Which model should run her?",
        [Option(pr, pr.label, pr.hint) for pr in PROVIDERS],
        default=keys.index(current) if current in keys else 0,
    )
    base_url = provider.base_url
    if provider.key == "custom":
        base_url = p.text(
            "Base URL",
            default=saved.get("WREN_BASE_URL", ""),
            placeholder="https://example.com/v1",
            validate=lambda s: None if s.startswith(("http://", "https://")) else "should start with https://",
        )

    api_key = _ask_key(p, provider, saved)
    model = _ask_model(p, provider, base_url, api_key, saved)

    while True:
        with p.spinner(f"Saying hi to {model}…") as sp:
            result = ping(base_url, api_key, model)
            if result.ok:
                sp.succeed(f"Connected · {model} answered in {result.latency_s:.1f}s")
            else:
                sp.fail(result.error)
        if result.ok:
            break
        action = p.select(
            "That didn't work. What now?",
            [
                Option("retry", "Try again"),
                Option("key", "Enter a different key"),
                Option("model", "Pick another model"),
                Option("save", "Save anyway and fix it later", "`wren doctor` checks it again"),
            ],
        )
        if action == "key":
            api_key = p.text(_key_title(provider), secret=True)
        elif action == "model":
            model = _ask_model(p, provider, base_url, api_key, saved)
        elif action == "save":
            break

    pace = p.select(
        "How should her replies arrive?",
        [
            Option("real", "On her own time", "she replies when she decides to — sometimes minutes later"),
            Option("quick", "Compressed", "same decisions, every wait cut to a tenth — good for a first try"),
        ],
        default=1 if saved.get("WREN_PACE") == "quick" else 0,
    )

    strong = provider.strong_model if provider.strong_model and model == provider.chat_model else model
    path = home.write_config(
        {
            "WREN_PROVIDER": provider.key,
            "WREN_BASE_URL": base_url,
            "WREN_API_KEY": api_key,
            "WREN_MODEL": model,
            "WREN_SETTLEMENT_MODEL": strong,  # 夜里整理你们关系的那一次调用
            "WREN_JUDGE_MODEL": strong,  # 只有 eval 用
            "WREN_PACE": pace,
        }
    )
    home.activate(override=True)
    p.done("Saved", f"{_tilde(path)} · only you can read it")
    # 「Wren accepted your message request.」留给聊天开场那段,这里不抢先说
    p.outro("All set. She doesn't know you yet." if first_run else "All set.")
    return True
