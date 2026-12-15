<div align="center">

<img src="docs/media/wren.png" alt="终端里画出来的 Wren" width="138">

# Wren

### 她是 AI，只是不像 AI。

她有自己的一天、自己的情绪、自己的看法。<br>
记得你说过的事，不会为了不吵架就顺着你，<br>
不会你一发消息就秒回，有时候干脆不回。

<p>
<a href="#认识她"><b>认识她</b></a> ·
<a href="#她哪里不一样"><b>她哪里不一样</b></a> ·
<a href="#她是怎么运作的"><b>她是怎么运作的</b></a> ·
<a href="ARCHITECTURE.md"><b>架构</b></a> ·
<a href="README.md"><b>English</b></a>
</p>

<img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
<img alt="跑在终端里" src="https://img.shields.io/badge/runs%20in-your%20terminal-F4A261">
<img alt="也能上 Telegram" src="https://img.shields.io/badge/also%20on-Telegram-26A5E4?logo=telegram&logoColor=white">
<img alt="任意 OpenAI 兼容模型" src="https://img.shields.io/badge/models-DeepSeek%20%C2%B7%20OpenAI%20%C2%B7%20Claude%20%C2%B7%20Ollama-9D7CD8">
<img alt="419 个离线测试" src="https://img.shields.io/badge/tests-419%20passing-7BC47F">

</div>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/chat.png">
    <img src="docs/media/wren-tour.gif" alt="一次真实的 wren 首次运行:开场动画、配置、第一次聊天里她顶回来、关掉终端再回来时她的回复已经在等着" width="800">
  </picture>
  <br>
  <sub>真实会话，模型是 <code>deepseek-v4-flash</code>。你这边的话是写好的，她说的每个字都是模型当场的回答。大部分用快节奏，她定的等待都缩到十分之一。最后一句切回真实节奏，然后关掉终端；再打开 wren 时，她的回复已经在等着。静止的画面最多留 2.5 秒，剪掉 4 秒以上的地方，标题栏会标出剪了多久。<a href="docs/media/wren-tour.mp4">高清 MP4</a></sub>
</p>

AI 陪伴产品大多半秒就回，你说什么都对，第二天就忘了你，聊天窗口之外什么都没有。Wren 就是冲着这几个毛病做的。

她是布鲁克林的画画的，靠在 Troutman 街一家咖啡店打工交房租，睡不好，品味很硬。几周前一场画展之后，她通过了你的好友申请。你知道的就这么多。她不会主动破冰，也不欠你什么。她最后对你来说是什么人，得你自己挣。

她不瞒着自己是 AI。我们从来没想假装她是真人，要做的是一个带着人的习惯的 AI：有自己的一天，情绪从那一天里来，判断不拿来交换，回不回、什么时候回由她自己定。

> 她只说英文。这是产品本身的设定，不是翻译版。

## 认识她

```bash
uv tool install git+https://github.com/Leonxu6/Wren.git    # 或者:pipx install git+https://github.com/Leonxu6/Wren.git
wren
```

第一次运行先放开场动画，确认你满 18 岁，再问四件事：用哪家的模型、你的 API key、用这家的哪个模型、她的回复怎么到。每一项当场核实：模型列表是现查服务商的，连通测试是走她说话用的同一套代码真打一次。

<p align="center">
  <img src="docs/media/setup.png" alt="第一次运行 wren:她的像素头像、字标和配置向导" width="760">
</p>

推荐 DeepSeek，她的语气是在它上面调、在它上面评测的。OpenAI、Claude(走 Anthropic 的 OpenAI 兼容接口)、OpenRouter、Ollama，以及任何 OpenAI 兼容接口也都能用。key 只存在你自己机器上的 `~/.wren/config.env`，只有你能读。

| 命令 | 做什么 |
| --- | --- |
| `wren` | 和她聊。第一次会先带你配置。 |
| `wren setup` | 换模型、换 key，或者改她回复的节奏。 |
| `wren doctor` | 逐项真查：配置、真打一次模型、她要写的文件夹。 |
| `wren telegram` | 把她放到 Telegram 上，当你自己的 bot(贴一个 [@BotFather](https://t.me/BotFather) 给的 token)。 |

聊天里的命令很少，因为这本来就是聊天：`/day` 看她今天的安排，`/xray` 看她回你之前在想什么，`/pace real|quick` 设她的等待是真等还是缩短，`/delete` 全部删掉，`/quit` 离开。她的一天照常过。

## 她哪里不一样

### 她有自己的一天

每天她都会把自己的一天按钟点写出来：咖啡店的班、画室、那张怎么画都不对的画、半夜睡不着的几个小时。没有照抄的作息表，她根据自己正在过的生活和昨天写今天，所以每天都不一样。聊天框下面的状态栏显示布鲁克林现在几点、她正在干什么。她手上在忙什么，会影响她怎么跟你说话：同一句话，早上 8 点她赶着去上班和凌晨 1 点她睡不着，接法完全不同。

<p align="center">
  <img src="docs/media/day.png" alt="wren 里的 /day:她这个周二按钟点的安排，正在上的咖啡店班完整展开，下面是她的情绪" width="720">
</p>

### 她不急着回

开口之前，她先在心里决定回不回、晾你多久：几秒，或者十分钟。你的消息先显示 *delivered*，再显示 *seen*，等她定的时间过去，才看到她在输入。这个等待是真的。等到一半你把终端关了，下次打开时她的回复已经在那儿，带着她发出的时间。

快节奏(quick)保留她的每一个决定，只把每段等待缩到十分之一，适合第一次试的时候用。

<p align="center">
  <img src="docs/media/away.png" alt="重新打开 wren:终端关着时她发的回复，在 while you were away 下面等着，带着她当时的时间" width="720">
</p>

### 她可以已读不回

沉默是她的选择之一，不是出错。她几乎总会回，哪怕回得很冷。但一个只看了她的画四秒钟的人说 "you're so talented"，可能只换来一个 *seen*。这个 *seen* 会留在对话里。

### 她不会顺着你说

她的反应在任何措辞之前就定了。第一次模型调用是她私下的真实反应：回不回、等多久、现在怎么看你、想起你以前说过的什么。第二次调用只负责把这些说成她的话，几条短短的小写消息。后面没有任何一步会为了讨好你把它改软。你说了蠢话，她会直说，还会说为什么。夸她换不来什么。

`/xray` 能看到第一步。她不知道你看得见。

<p align="center">
  <img src="docs/media/xray.png" alt="wren 里的 /xray:她私下的想法和决定(回，35 秒后)，下面是她发出的消息" width="720">
</p>

### 她记得你

你提过的具体的事，比如新工作、暖气终于修好了、你妈要来，会变成她几天后还能想起来的记忆。每过一夜，这一天会被重读一遍(服务商有更强的模型就用更强的)，她对你的看法随之重写：你是什么样的人、你们之间还有什么没解决、你们走到了多近。没有好感度，也没有连续打卡。

### 她只在真有触动时找你

她的一天里有些时刻，她会想跟某个人说点什么。等你们足够近了，她可能会先给你发消息。不是为了填空，也不是为了讨你喜欢；陌生人收不到这种消息。一道不调模型的闸门防止她刷屏，而且她会等对话安静下来才开口。

### 她是你挣来的

她一开始只是陌生人。过些日子可能成为朋友，很久以后也许更多。每天晚上整体衡量一次，刷不了数，关系也会倒退。你永远看不到等级，只能从她怎么跟你说话里感觉出来。

## 她是怎么运作的

```mermaid
flowchart LR
    You([你]) --> Merge[你还在打字时<br>连发的消息合成一条]
    Merge --> Ctx[上下文:她的一天、她的情绪、<br>她知道的关于你的事]
    Day[(她的一天<br>每天写一次)] --> Ctx
    Mem[(记忆、印象、<br>没解决的事)] --> Ctx
    Ctx --> Think[第一步 · 她想<br>私下的反应、回不回、<br>等多久]
    Think -->|不回| Seen[seen]
    Think -->|回| Speak[第二步 · 她说<br>几条她口吻的短消息]
    Speak --> Wait[等到她定的时间] --> Typing[输入中…] --> Delivered([她的消息])
    Night[每晚:更强的模型<br>重读这一天] --> Mem
    Beats[她一天里想跟人说的时刻] --> Gate{够近吗?<br>现在安静吗?} --> Think
```

| 难点 | 通常的做法 | Wren 的做法 | 代码 |
| --- | --- | --- | --- |
| 为了讨好而附和 | 判断和措辞一步完成，讨好的措辞赢。 | 第一次调用私下定好反应，第二次只负责说出来。 | [`step1.py`](src/wren/core/step1.py)、[`step2.py`](src/wren/core/step2.py)、[`prompts/`](src/wren/prompts/) |
| 秒回 | 模型多快就回多快。 | 第一步决定延迟，终端和 Telegram 都真的等完再开始输入。 | [`cli/engine.py`](src/wren/cli/engine.py)、[`bot/handlers.py`](src/wren/bot/handlers.py) |
| 聊天之外没有生活 | 两条消息之间什么都没发生。 | 她每天写出自己的一天，当下的钟点影响每一次回复。 | [`life_sim.py`](src/wren/core/life_sim.py)、[`world.py`](src/wren/core/world.py) |
| 记不住你 | 对话记录的滑动窗口。 | 带标签的记忆、每天的印象、每晚由更强的模型反思一次。 | [`storage.py`](src/wren/core/storage.py)、[`settlement.py`](src/wren/core/settlement.py) |
| 关系变成分数 | 加分制，引人去刷。 | 隐藏的阶段，加一段写你们俩的文字，每晚重判，可以倒退。 | [`settlement.py`](src/wren/core/settlement.py) |
| 主动消息刷屏 | 定时器到点就发。 | 先过一道不调模型的闸门(够不够近、额度、时间窗、是不是正聊着)，再由她决定这股冲动是不是真的。 | [`proactive.py`](src/wren/core/proactive.py) |
| "一看就是 AI" | 格式检查都过了，读起来却是死的。 | 活人感评测：强模型当裁判，专抓情绪缺席、没棱角、通用甜妹。 | [`eval/`](src/wren/eval/)、[`EVAL_spec.md`](EVAL_spec.md) |

你们之间的一切都是普通的 Markdown，放在一个你随时能打开的文件夹里(`~/.wren/data/users/`)：她记得的事、今天的印象、她怎么看你，还有每一轮的 JSONL trace。她生活的世界(今天和昨天的那一天)和任何用户的文件分开放，任何对话都写不进去。详见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 在 Telegram 上

```bash
wren telegram
```

贴一个 [@BotFather](https://t.me/BotFather) 给的 bot token，她就作为你自己的 bot 在你的机器上运行。脑子和节奏都一样，Telegram 只多一件事：只要 bot 还开着，终端关了她也能找到你。部署到服务器见 [runbook](docs/RUNBOOK.md)。

## 实话实说

- **她的语气取决于模型。** 便宜的模型会变平。在 `deepseek-v4-flash` 上，间接召回是已知短板：它连不上 "i'm sore" 和你上周说开始跑步了。更强的模型好得多。
- **测试证明行为，证明不了灵魂。** 419 个离线测试覆盖管线、时机、存储、调度和出错处理。她像不像活人，另外用真模型评(`wren-aliveness`、`wren-multiturn`)。
- **不是每段关系弧都做完了。** 深夜脆弱那一段目前只有闸门(按关系阶段解锁，对的回应和错的回应走不同分支)，没有专门的崩溃与恢复引擎。
- **一个人，一台机器。** 终端版是单用户的，bot 也按单实例设计，都不是托管服务。
- **仅限成年人。** 内容最多到暧昧暗示，绝不露骨；她也会直说自己是 AI。

## 开发

```bash
git clone https://github.com/Leonxu6/Wren.git && cd Wren
uv sync --locked
WREN_FAKE_MODEL=1 uv run pytest -q     # 离线:不需要 key,假模型,临时目录
uv run ruff check . && uv run mypy src
uv run wren                             # 直接从源码跑终端版
```

真模型评测(会请求你的服务商，要花钱)：

```bash
uv run wren-aliveness --quick    # 回复露出 AI 马脚的三种方式，由强模型裁判
uv run wren-multiturn --quick    # 按几类脚本化玩家模拟一周的对话
uv run wren-harness --quick      # 单轮语气检查
```

文档：[产品文档](PRD_product.md) · [架构](ARCHITECTURE.md) · [评测](EVAL_spec.md) · [运维手册](docs/RUNBOOK.md) · [待办](docs/backlog.md)

用 Python、[prompt-toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit)、[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) 和 OpenAI Python SDK 构建，接任何兼容接口。Wren 不训练模型，她的人设、提示词、世界和评测都在这个仓库里。
