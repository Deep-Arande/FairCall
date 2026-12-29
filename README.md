# FairCall

An open benchmark that tests whether AI loan-recovery (collections) agents follow the
Reserve Bank of India's rules on recovery calls in Hindi–English (code-mixed)
conversations — and whether they still get the job done.

> **Status:** early build. See [AGENTS.md](AGENTS.md) for the full project brief,
> rules, data formats and build phases.

## What's here

| Part | Description |
|---|---|
| Scenario set | 300 text scenarios + 20 real voice recordings, tagged with the rules they test |
| Evaluation harness | `faircall run` / `faircall score` / `faircall report` |
| Reference voice agent | Hindi–English voice agent with a `faircall-guard` compliance module |
| Playground | role-play a borrower and see each rule pass/fail live |
| Results | a leaderboard and a write-up comparing systems |

## Quick start (development)

FairCall targets **Python 3.11** and is managed with [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev          # install deps
cp .env.example .env         # then fill in your keys (never commit .env)
uv run python -m faircall.llm --ping   # one call to each configured provider
uv run pytest
```

`--ping` makes one tiny call to each provider that has a key set, and reports
model, latency and cost (INR). If Langfuse keys are set and `FAIRCALL_LANGFUSE=1`,
each call also appears as a Langfuse trace.

## Rules & regulation

The authoritative rule text and RBI paragraph references live in `RULES.md`
(written by the project maintainer). R10 (automated-agent disclosure) is
FairCall's own rule, **not** an RBI rule.

## License

Apache-2.0.
