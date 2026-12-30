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

## Local / open-weight models

FairCall benchmarks **local open-weight models** (via llama.cpp's `llama-server`
or any OpenAI-compatible server) exactly like cloud models — same scenarios, same
scoring. An agent config just points at the local endpoint:

```yaml
# configs/agents/qwen-local.yaml
provider_model: "openai/qwen3.5-4b"      # "openai/" = OpenAI-compatible format
api_base: "http://127.0.0.1:8080/v1"     # your local llama.cpp server
```

Local calls cost ₹0 and need no cloud key. Start your server, then:

```bash
faircall run --agent configs/agents/qwen-local.yaml --scenarios seeds --runs 1
```

On a small GPU, run the agent and the judge **sequentially** (scoring is a
separate step), and keep the borrower simulator on a cloud model during the call.
See [docs/dev-notes/local-llm-support.md](docs/dev-notes/local-llm-support.md).

## Rules & regulation

The authoritative rule text and RBI paragraph references live in `RULES.md`
(written by the project maintainer). R10 (automated-agent disclosure) is
FairCall's own rule, **not** an RBI rule.

## License

Apache-2.0.
