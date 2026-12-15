<div align="center">

<img src="docs/media/wren.png" alt="Wren, as the terminal draws her" width="138">

# Wren

### She's an AI. She just doesn't act like one.

Wren has her own day, her own moods and her own opinions.<br>
She remembers what you tell her, won't agree just to keep the peace,<br>
and doesn't reply the second you hit send. Sometimes she doesn't reply at all.

<p>
<a href="#meet-her"><b>Meet her</b></a> ·
<a href="#what-makes-her-different"><b>What makes her different</b></a> ·
<a href="#how-she-works"><b>How she works</b></a> ·
<a href="ARCHITECTURE.md"><b>Architecture</b></a> ·
<a href="README.zh-CN.md"><b>中文</b></a>
</p>

<img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
<img alt="Runs in your terminal" src="https://img.shields.io/badge/runs%20in-your%20terminal-F4A261">
<img alt="Also on Telegram" src="https://img.shields.io/badge/also%20on-Telegram-26A5E4?logo=telegram&logoColor=white">
<img alt="Any OpenAI-compatible model" src="https://img.shields.io/badge/models-DeepSeek%20%C2%B7%20OpenAI%20%C2%B7%20Claude%20%C2%B7%20Ollama-9D7CD8">
<img alt="419 offline tests" src="https://img.shields.io/badge/tests-419%20passing-7BC47F">

</div>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/chat.png">
    <img src="docs/media/wren-tour.gif" alt="A real first run of wren: the opening animation, setup, a first conversation in which she pushes back, then closing the terminal and finding her reply waiting" width="800">
  </picture>
  <br>
  <sub>A real session on <code>deepseek-v4-flash</code>. Your side is scripted; every word of hers is what the model said. Most of it runs on the quick pace, which divides her waits by ten. For the last message it switches to real pace and closes the terminal, and her answer is waiting when wren opens again. Still stretches are cut to 2.5 s, and any cut of 4 s or more is labelled in the title bar. <a href="docs/media/wren-tour.mp4">Full-quality MP4</a></sub>
</p>

AI companions tend to answer in half a second, agree with everything you say, forget you by tomorrow and have no life outside your chat window. Wren is built against each of those habits.

She's a painter in Brooklyn who pays rent with shifts at a coffee shop on Troutman, sleeps badly and has strong taste. She accepted your message request after a gallery night a few weeks ago. That's all you have. She doesn't break the ice, and she doesn't owe you anything. Whatever she becomes to you, you earn.

She's open about being an AI. The point was never to fake a human. It was to build an AI with a person's habits: a day of her own, moods she gets from that day, judgment she doesn't trade away, and her own timing.

## Meet her

```bash
uv tool install git+https://github.com/Leonxu6/Wren.git    # or: pipx install git+https://github.com/Leonxu6/Wren.git
wren
```

The first run plays the opening, makes sure you're 18 or older, then asks four things: which model runs her, your API key, which of that provider's models to use, and how her replies should arrive. Every answer is checked on the spot: the model list comes live from the provider, and the connection test is a real call through the same code she talks through.

<p align="center">
  <img src="docs/media/setup.png" alt="The first run of wren: her portrait, the wordmark and the setup wizard" width="760">
</p>

DeepSeek is recommended because her voice was tuned and evaluated on it. OpenAI, Claude (through Anthropic's OpenAI-compatible endpoint), OpenRouter, Ollama and any other OpenAI-compatible endpoint also work. Your key stays on your machine in `~/.wren/config.env`, readable only by you.

| Command | What it does |
| --- | --- |
| `wren` | Talk to her. The first run sets things up. |
| `wren setup` | Change the model, the key, or how her replies arrive. |
| `wren doctor` | Check everything for real: your config, a live call to the model, the folders she writes to. |
| `wren telegram` | Put her on Telegram as your own bot (paste a token from [@BotFather](https://t.me/BotFather)). |

Inside the chat there are only a few commands, because it's meant to be a conversation: `/day` shows her schedule, `/xray` shows what she thinks before she answers, `/pace real|quick` sets how long her waits really are, `/delete` wipes everything, `/quit` leaves. Her day goes on.

## What makes her different

### She has a day of her own

Each day she writes out her own day, hour by hour: the coffee-shop shift, the studio, the canvas that isn't working, the hours after midnight when she can't sleep. No timetable is copied in. She writes it from her ongoing life threads and from yesterday, so no two days have the same shape. The status bar under the chat shows her time in Brooklyn and what she's doing right now. Whatever she's in the middle of colors how she talks to you: the same message lands differently at 8 a.m. on her way to a shift than at 1 a.m. when she can't sleep.

<p align="center">
  <img src="docs/media/day.png" alt="/day in wren: her Tuesday hour by hour, with the coffee-shop shift she is in right now shown in full, and her mood" width="720">
</p>

### She takes her time

Before she says a word, she privately decides whether to answer and how long to sit on it: a few seconds, or ten minutes. Your message shows as *delivered*, then *seen*, and only after her wait do you see her typing. The wait is real. Close the terminal halfway through and her reply is waiting for you the next time you open her, stamped with the time she sent it.

The quick pace keeps every decision and divides each wait by ten, for when you're trying her out.

<p align="center">
  <img src="docs/media/away.png" alt="Reopening wren: the reply she sent while the terminal was closed waits under 'while you were away', stamped with her time" width="720">
</p>

### She can leave you on read

Silence is one of the choices she makes, not an error. She almost always answers, even if it's cold. But "you're so talented" from someone who looked at her painting for four seconds might get a *seen* and nothing else. The *seen* stays in the conversation.

### She won't just agree with you

Her reaction is settled before any wording exists. A first model call is her private, honest reaction: whether to answer, how long to wait, what she makes of you now, and anything you told her before that comes to mind. A second call only puts that into her voice, as a few short lowercase messages. No later step softens it to please you. Push a bad take and she tells you it's bad, and why. Flattery buys nothing.

`/xray` lets you watch the first step. She doesn't know you can see it.

<p align="center">
  <img src="docs/media/xray.png" alt="/xray in wren: her private thoughts and her decision (answer, after 35 seconds) above the messages she sent" width="720">
</p>

### She remembers you

The concrete things you mention, like a new job, your heater finally getting fixed or your mom visiting, become memories she can bring up days later. After each night the day is reread, by a stronger model when your provider has one, and how she sees you is rewritten: what you're like, what's still unresolved between you, and how close you've become. There are no affection points and no streaks.

### She reaches out when something real moves her

Her day has moments when she'd want to tell someone something. Once you're close enough, she may message you first. It's never to fill a silence or to be liked, and strangers don't get those messages. A gate that makes no model call keeps her from spamming you, and she waits until a conversation has gone quiet before speaking up.

### You earn her

She starts as a stranger. Over days she might become a friend and, much later, something more. Each night the whole day is weighed together. You can't farm a counter, and things can go backwards. You never see a level, only how she talks to you.

## How she works

```mermaid
flowchart LR
    You([you]) --> Merge[messages merged<br>while you're still typing]
    Merge --> Ctx[context: her day, her mood,<br>what she knows about you]
    Day[(her day<br>written each morning)] --> Ctx
    Mem[(memories, impressions,<br>what's unresolved)] --> Ctx
    Ctx --> Think[Step 1 · she thinks<br>private reaction, reply or not,<br>how long to wait]
    Think -->|leave it| Seen[seen]
    Think -->|answer| Speak[Step 2 · she speaks<br>short messages in her voice]
    Speak --> Wait[she waits as long<br>as she decided] --> Typing[typing…] --> Delivered([her messages])
    Night[every night: a stronger model<br>rereads the day] --> Mem
    Beats[moments in her day<br>she'd want to share] --> Gate{close enough?<br>quiet right now?} --> Think
```

| The hard part | What usually happens | What Wren does | Where |
| --- | --- | --- | --- |
| Agreeing to please | Judgment and wording happen in one pass, and the agreeable wording wins. | Her reaction is fixed in a private first call. The second call only voices it. | [`step1.py`](src/wren/core/step1.py), [`step2.py`](src/wren/core/step2.py), [`prompts/`](src/wren/prompts/) |
| Replying instantly | The model answers as fast as it can, so every reply is instant. | Step 1 decides the delay. The terminal and Telegram both wait it out before typing. | [`cli/engine.py`](src/wren/cli/engine.py), [`bot/handlers.py`](src/wren/bot/handlers.py) |
| No life outside the chat | Nothing happens between your messages. | She writes her day each morning, and the current hour shapes each reply. | [`life_sim.py`](src/wren/core/life_sim.py), [`world.py`](src/wren/core/world.py) |
| Forgetting you | A sliding window of the transcript. | Tagged memories, daily impressions and a nightly reflection by a stronger model. | [`storage.py`](src/wren/core/storage.py), [`settlement.py`](src/wren/core/settlement.py) |
| Relationship as a score | Points invite grinding. | A hidden stage plus a prose account of you two, judged nightly, able to go backwards. | [`settlement.py`](src/wren/core/settlement.py) |
| Proactive spam | Timers fire messages. | A model-free gate (closeness, budget, time window, not mid-conversation), then she decides if the urge is real. | [`proactive.py`](src/wren/core/proactive.py) |
| "You can tell it's an AI" | Format checks pass while the replies read flat. | An aliveness eval: a strong judge looks for missing emotion, no edge, and generic sweetness. | [`eval/`](src/wren/eval/), [`EVAL_spec.md`](EVAL_spec.md) |

Everything about you two is plain Markdown in a folder you can open (`~/.wren/data/users/`): what she remembers, today's impressions, how she sees you, and a JSONL trace of every turn. The world she lives in, today's and yesterday's day, is kept apart from any user's files, and no conversation can write to it. More in [ARCHITECTURE.md](ARCHITECTURE.md).

## On Telegram

```bash
wren telegram
```

Paste a bot token from [@BotFather](https://t.me/BotFather) and she runs as your own bot on your machine. The brain and the timing are the same. Telegram adds one thing: she can reach you while the terminal is closed, for as long as the bot runs. For a server deployment, see the [runbook](docs/RUNBOOK.md).

## Honest status

- **Her voice depends on the model.** Cheap models can go flat. On `deepseek-v4-flash`, indirect recall is a known weak spot: it won't connect "i'm sore" to the running you mentioned last week. Stronger models do this better.
- **Tests prove behavior, not soul.** 419 offline tests cover the pipeline, timing, storage, scheduling and failure handling. Whether she feels alive is judged separately with real models (`wren-aliveness`, `wren-multiturn`).
- **Not every arc is built yet.** The late-night vulnerability arc exists only as a gate (level-gated, with right and wrong responses); there's no dedicated breakdown and recovery engine.
- **One person, one machine.** The terminal app is single-user, and the bot targets a single instance. Neither is a hosted service.
- **For adults.** Her content can get suggestive, never explicit, and she says plainly that she's an AI.

## For developers

```bash
git clone https://github.com/Leonxu6/Wren.git && cd Wren
uv sync --locked
WREN_FAKE_MODEL=1 uv run pytest -q     # offline: no key, fake model, temp folders
uv run ruff check . && uv run mypy src
uv run wren                             # the terminal app from the checkout
```

Real-model evaluation, which contacts your provider and costs money:

```bash
uv run wren-aliveness --quick    # three ways a reply gives itself away as AI, judged by a strong model
uv run wren-multiturn --quick    # a week of simulated conversation against scripted player types
uv run wren-harness --quick      # single-turn voice checks
```

Docs: [product brief](PRD_product.md) · [architecture](ARCHITECTURE.md) · [evaluation](EVAL_spec.md) · [runbook](docs/RUNBOOK.md) · [backlog](docs/backlog.md)

Built with Python, [prompt-toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit), [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) and the OpenAI Python SDK against any compatible API. Wren doesn't train a model. Her character, prompts, world and evaluation all live in this repository.
