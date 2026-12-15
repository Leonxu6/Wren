"""终端里的那条命:与 Telegram 同一条 think→speak 管线,只是「送达」换成了本地终端。

- 一位本地用户:chat_id = "local",数据在 ~/.wren/data/users/local/(/delete 整个删掉)。
- 她决定晾你多久(Step1 delay_s)就真晾多久:生成好的回复先进 outbox.json(带到期时刻),到点才算
  「送达」并落盘(conversation + trace)。中途退出不丢 —— 下次打开时补发(while you were away)。
- 主动找你:与 bot/scheduler 同一道零-LLM 门(scan_for_due_beat)+ 25 分钟新近护栏(你们正聊着就不插嘴)。
- 夜结算:CLI 不常驻,错过 ET 02:30 就在下次打开时补一次(有未结算的印象、且最后一次互动早于那个 02:30)。

本模块不碰终端,同步、可注入(clock / models / wall),UI 在 chat.py 里用线程调用它。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .. import config
from ..core.atomicio import atomic_write_text
from ..core.clock import Clock, runtime_clock
from ..core.life_sim import ensure_world_today
from ..core.pipeline import TurnOutcome, handle_proactive_turn, handle_turn, persist_delivered_reply
from ..core.proactive import beat_fingerprint, scan_for_due_beat
from ..core.settlement import settle_nightly
from ..core.storage import UserStore
from ..core.trace import TurnTrace, read_settlements, read_traces
from ..core.world import Beat, WorldStore
from ..model.base import ChatModel
from ..model.registry import get_model

CHAT_ID = "local"
RECENCY_GUARD = timedelta(minutes=25)  # 与 bot/scheduler 同一条:最近 25 分钟聊过 → 她不主动插嘴
_SETTLE_AT = (2, 30)  # ET 02:30,与 bot/scheduler 一致


def parse_ts(raw: object) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Pending:
    """一条已经想好、还没「送达」的回复(或她主动发起的话)。"""

    due_at: datetime  # 真实 UTC:她打算开口的时刻(延迟按真实秒数走,与她的时钟无关)
    bubbles: list[str]
    typing_ms: int
    gaps_ms: list[int]
    trace: dict[str, Any]
    kind: str = "reactive"

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        d["due_at"] = self.due_at.isoformat()
        return d

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Pending | None:
        due = parse_ts(d.get("due_at"))
        if due is None or not isinstance(d.get("bubbles"), list) or not isinstance(d.get("trace"), dict):
            return None
        return cls(
            due_at=due,
            bubbles=[str(b) for b in d["bubbles"]],
            typing_ms=int(d.get("typing_ms") or 0),
            gaps_ms=[int(g) for g in d.get("gaps_ms") or []],
            trace=d["trace"],
            kind=str(d.get("kind") or "reactive"),
        )


@dataclass
class TurnResult:
    """一轮的结局,给 UI 用。pending=None 且 error 为空 → 她已读不回。"""

    outcome: TurnOutcome
    pending: Pending | None
    error: str = ""
    fix: str = ""  # 出错时建议怎么办

    @property
    def thought(self) -> str:
        return str(self.outcome.trace.step1.get("inner_voice_after") or "")

    @property
    def recalled(self) -> list[str]:
        mem = self.outcome.trace.step1.get("selected_memory") or []
        return [str(m) for m in mem] if isinstance(mem, list) else [str(mem)]

    @property
    def noted(self) -> str:
        ev = self.outcome.trace.step1.get("event_stored")
        return str(ev.get("text", "")) if isinstance(ev, dict) else ""


@dataclass
class Line:
    role: str  # "you" | "wren"
    bubbles: list[str] = field(default_factory=list)


@dataclass
class Models:
    step1: ChatModel
    step2: ChatModel
    primary: ChatModel
    settlement: ChatModel

    @classmethod
    def from_env(cls) -> Models:
        return cls(get_model("step1"), get_model("step2"), get_model("primary"), get_model("settlement"))


# 模型答了、但答出来的东西读不成她的话(JSON 坏了 / 字段不对)。别的异常都算没连上。
_UNREADABLE = frozenset({"ValueError", "JSONDecodeError", "KeyError", "TypeError"})


def _failure(outcome: TurnOutcome) -> tuple[str, str]:
    """这一轮为什么没出来:(给人看的一句话, 该怎么办)。没出错 → ("", "")。"""
    for step in (outcome.trace.step1, outcome.trace.step2 or {}):
        if isinstance(step, dict) and step.get("error"):
            if step.get("error_type") in _UNREADABLE:
                return "her model answered with something wren couldn't read", "say it again"
            return f"couldn't reach her model: {step['error']}", "wren doctor"
    return "", ""


class LocalChat:
    def __init__(
        self,
        *,
        clock: Clock | None = None,
        models: Models | None = None,
        root: Path | None = None,
        world: WorldStore | None = None,
        wall: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.clock = clock or runtime_clock()
        self.store = UserStore(CHAT_ID, root)
        self.world = world or WorldStore()
        self.wall = wall  # 真实时间(延迟、到期);她的时钟 self.clock 只管「她这天在哪」
        self._models = models

    @property
    def models(self) -> Models:
        if self._models is None:
            self._models = Models.from_env()
        return self._models

    # ---- 她这个人 / 她的一天 ----
    def first_meeting(self) -> bool:
        return not self.store.read_recent_dialogue(limit=1).strip()

    def begin(self) -> None:
        if not self.store.exists():
            self.store.init_user()

    def ensure_world(self) -> str:
        """今天的 world/today.md(同日幂等;跨天才调一次模型写她的新一天)。"""
        return ensure_world_today(self.clock, self.world, self.models.primary)

    def today(self) -> str:
        return self.world.read_today()

    def now(self) -> datetime:
        return self.clock.now()

    # ---- 历史 ----
    def history(self, limit: int = 10) -> list[Line]:
        lines: list[Line] = []
        for raw in self.store.read_recent_dialogue(limit=limit).splitlines():
            role, _, text = raw.partition(": ")
            text = text.replace("\\n", "\n")
            if role == "user":
                lines.append(Line("you", [text]))
            elif role == "wren":
                lines.append(Line("wren", [b for b in text.split(" / ") if b.strip()]))
        return lines

    def last_talked(self) -> datetime | None:
        traces = read_traces(self.store.dir)
        return parse_ts(traces[-1].get("ts")) if traces else None

    # ---- 一轮 ----
    def send(self, text: str) -> TurnResult:
        """你说了一句(已合并连发)。同步:Step1 →(已读不回 | Step2 → 进 outbox,等她自己定的时间)。"""
        self.begin()
        world = self.ensure_world()
        outcome = handle_turn(
            CHAT_ID, text, self.store, self.models.step1, self.models.step2,
            clock=self.clock, world=world, persist_reply=False,
        )
        err, fix = _failure(outcome)
        if err or not (outcome.replied and outcome.bubbles):
            return TurnResult(outcome, None, err, fix)
        wait = config.reply_wait_s(outcome.delay_s)
        pending = self._queue(outcome, self.wall() + timedelta(seconds=wait), "reactive")
        return TurnResult(outcome, pending)

    def _queue(self, outcome: TurnOutcome, due_at: datetime, kind: str) -> Pending:
        p = Pending(due_at, list(outcome.bubbles), outcome.typing_ms, list(outcome.bubble_gaps_ms),
                    asdict(outcome.trace), kind)
        self._write_outbox([*self.outbox(), p])
        return p

    # ---- outbox:想好了、还没送达的话 ----
    @property
    def _outbox_path(self) -> Path:
        return self.store.dir / "outbox.json"

    def outbox(self) -> list[Pending]:
        try:
            raw = json.loads(self._outbox_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        items = [Pending.from_json(d) for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []
        return sorted((p for p in items if p is not None), key=lambda p: p.due_at)

    def _write_outbox(self, items: list[Pending]) -> None:
        if not items:
            self._outbox_path.unlink(missing_ok=True)
            return
        atomic_write_text(self._outbox_path, json.dumps([p.to_json() for p in items], ensure_ascii=False))

    def due(self) -> list[Pending]:
        now = self.wall()
        return [p for p in self.outbox() if p.due_at <= now]

    def deliver(self, p: Pending, *, at: datetime | None = None) -> None:
        """送达:落进 conversation + trace(带送达时刻),从 outbox 拿掉。"""
        trace = TurnTrace(**p.trace)
        trace.sent = {**(trace.sent or {}), "delivered_at": (at or self.wall()).isoformat()}
        persist_delivered_reply(self.store, TurnOutcome(True, p.bubbles, 0, p.typing_ms, p.gaps_ms, trace))
        key = (p.trace.get("turn_id"), p.due_at)
        self._write_outbox([q for q in self.outbox() if (q.trace.get("turn_id"), q.due_at) != key])

    # ---- 她主动 ----
    def beat_due(self) -> Beat | None:
        """零-LLM 门:此刻有没有一条到点、没判过、预算内的 beat。对话进行中(25 分钟内)不插嘴。"""
        if self.outbox() or not self.store.exists():
            return None
        last = self.last_talked()
        if last is not None and self.wall() - last < RECENCY_GUARD:
            return None
        today = self.world.read_today_struct()
        if today is None or not today.beats:
            return None
        decision = scan_for_due_beat(
            self.clock.now(), today.beats, self.store.read_relationship().level,
            self.store.read_proactive_state(), tier=self.store.read_tier(),
        )
        return decision.beat

    def reach_out(self, beat: Beat) -> TurnResult:
        """到点轻判:Step1 决定这股冲动是真要说出口,还是过去了。说出口 → 立刻进 outbox。"""
        world = self.ensure_world()
        outcome = handle_proactive_turn(
            CHAT_ID, beat, self.store, self.models.step1, self.models.step2,
            clock=self.clock, world=world, persist_reply=False,
        )
        now = self.clock.now()
        self.store.mark_considered(now, beat_fingerprint(beat))
        err, fix = _failure(outcome)
        if err or not (outcome.replied and outcome.bubbles):
            return TurnResult(outcome, None, err, fix)
        self.store.bump_proactive_count(now)
        return TurnResult(outcome, self._queue(outcome, self.wall(), "proactive"))

    # ---- 夜结算 ----
    def last_boundary(self) -> datetime:
        now = self.clock.now()
        boundary = now.replace(hour=_SETTLE_AT[0], minute=_SETTLE_AT[1], second=0, microsecond=0)
        return boundary if now >= boundary else boundary - timedelta(days=1)

    def settlement_due(self) -> bool:
        if not self.store.exists() or not self.store.read_impressions():
            return False
        boundary = self.last_boundary()
        last = self.last_talked()
        if last is None or last >= boundary:
            return False
        settlements = read_settlements(self.store.dir)
        done = parse_ts(settlements[-1].get("ts")) if settlements else None
        return done is None or done < boundary

    def settle(self) -> bool:
        return settle_nightly(self.store, self.models.settlement, clock=self.clock).ran

    # ---- /delete ----
    def delete(self) -> None:
        self.store.delete()
