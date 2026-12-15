# 待办(延后的事都记在这,别只记在脑子里)

> 中文;按「什么时候该做」分组。做完一条就划掉并写日期。

## 第二阶段:架构瘦身

Leon 2026-12-15:「整个架构有点臃肿……算了，这东西放第二阶段。」这一轮(CLI + README + 录屏)不动架构,下面是这轮顺手记下的味道,第二阶段开工前先读这里。

1. **`prompts/system.py` 里又出现了写死的应答句式**(最该先处理,这条是魂层面的)。#65(`07e1300`,为过 voice gate)加了一批「遇到 X 就说 Y」:陌生人问钱 → 固定发 `do you actually make money` + `🙂`;被当工具 → `i'm not your assistant`;被戳妈妈 → `it's nothing` / `forget it`;聊 Webb 要点名 Carina、gas columns……这正是 CLAUDE.md 里 Leon 否过两次的写法。改法是回到 Step1 让她当场想明白(`prompts/step1.py` + persona/voice canon),删掉这些句式后用 `wren-aliveness` / `wren-multiturn` 真模型 N 次复测,看 voice gate 掉多少、哪里该靠 canon 补。要真模型 + Leon 看效果,不能离线拍板。2026-12-15 录 README 演示时,`/xray` 里她的独白出现了 “not doing 'nm'” —— 正是那条「别回 nm / nothing much」规则的指纹:规则在替她想,而不是她自己想到。
2. **`model/registry.py` 反向依赖 `bot/limits.py`**:`DailyCapModel` 每次调用都 import bot 层的计数器(核心层依赖传输层)。成本护栏应挪到 `model/` 或 `ops/` 自己的模块,bot 和 CLI 都从那里拿。
3. **「送达」逻辑四处复制**:`bot/handlers._handle_and_send`、`bot/scheduler.proactive_tick`、`bot/handlers.cmd_tick`、`cli/engine` 各写了一遍「生成 → 等 → 发 → 成功才落盘 / 失败落 failure trace」。抽一个投递 seam(传输层只实现「发一个气泡」),Telegram 和终端共用。
4. **25 分钟「正在聊就不插嘴」护栏有两份**:`bot/scheduler._recently_active` 和 `cli/engine.RECENCY_GUARD`。挪进 `core/proactive.py`,和 `scan_for_due_beat` 放一起。
5. **本地用户不需要的依赖**:`flask`、`duckdb` 只给运维平台 / 指标用,`wren` 终端用户也全装上了。拆成可选依赖(`wren[ops]`),`python-telegram-bot` 也可以考虑拆成 `wren[telegram]`。
6. **`tasks/` 历史文档太多**:phase 卡片、测试战役日志、发布素材包……真实状态散在 CLAUDE.md / todo.md banner / ARCHITECTURE §12 三处,每次阶段落地都要同步改三处(CLAUDE.md 自己也提醒过漂移)。合并成一处真相源。

7. **DeepSeek 不再列出 `deepseek-v4-flash`**(2026-12-15 发现):`/models` 只返回 `deepseek-flash` 和 `deepseek-v4-pro`,旧 id 目前还能调通。`config.py` 默认值、CLAUDE.md、eval 全写的 v4-flash;向导现在靠「推荐的模型总放进选项」兜着。要确认 `deepseek-flash` 是不是同一个模型的新名字:是,就把默认值和文档整体换过去;不是,就得重新跑 voice eval 再决定。不处理的话,哪天旧 id 下线会全部挂掉。

## CLI 之后可以做的

8. 历史回放里看不到当时的「seen」:`conversation.md` 不记已读不回,`wren` 重新打开时那几句只剩你说的话。可以从 `trace.jsonl` 对齐出来(`step2 is None` 且无 error = 已读不回)。
9. `/` 命令补全(输入 `/` 弹出命令列表)。注意 prompt_toolkit 有补全器时会给菜单预留 8 行。
10. 终端关着的时候她不会主动找你(主动消息只在 `wren` 开着、或 `wren telegram` 常驻时发生)。要「关了也会收到」,只能常驻进程 + 系统通知,先看有没有人要。

## 已决定不做

- ~~数值化的身体 / 激素层(多巴胺之类)~~:2026-12-15 提过,Leon 先说要、随后「算了不做」。情绪继续从她当天的 life-sim + Step1 里涌现(§0①:不做独立 mood scorer),README 也不写激素建模。
