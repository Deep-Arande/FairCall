# Phase 0 — Setup

**Goal (AGENTS.md §11):** repo structure, `pyproject.toml`, `.gitignore`,
`.env.example`, pre-commit, and `llm.py` — a LiteLLM wrapper with retries,
per-call INR cost tracking and optional Langfuse tracing.

## What was built

- **Repo scaffold** matching §4: the `src/faircall/` package with subpackages
  (`agent`, `scorer`, `metrics`, `guard`, `voice`) and the module files named in
  §4. Everything except `llm.py`, `config.py` and `cli.py` is a docstring stub
  that names the phase it is implemented in — no faked behaviour.
- **`pyproject.toml`** — `uv`/hatchling project targeting Python 3.11, runtime
  deps (typer, pydantic v2, pyyaml, litellm, python-dotenv, httpx, tenacity) and
  optional extras (`langfuse`, `metrics`, `voice`, `dev`). Console script
  `faircall = faircall.cli:app`. Ruff + black + pytest config live here too.
- **`.gitignore`** excludes `.env`, `runs/`, `labels/` (§4) plus the usual
  Python/Node/editor noise.
- **`.env.example`** — variable names only, no values (§10).
- **`.pre-commit-config.yaml`** — ruff (lint + format), black, and hygiene hooks
  including `detect-private-key` so a key can never be committed.
- **`config.py`** — loads `.env` once, exposes `get_env` / `require_env`,
  `langfuse_enabled()` (honours `FAIRCALL_LANGFUSE`), and `configured_providers()`
  (which providers currently have a key). Nothing else reads `os.environ`.
- **`llm.py`** — the core deliverable (see below).
- **`cli.py`** — the Typer app with every §9 command present but reporting
  "not implemented yet" (with the phase) instead of faking output.

## How `llm.py` works, and why

- **Lazy litellm import (`_litellm()`).** litellm is heavy; importing the
  package should not require it. It is imported and configured once, on first
  use. This also keeps unit tests fast and dependency-free — tests inject a fake
  litellm via `_litellm`.
- **Retries (tenacity).** Only *transient* errors retry (rate-limit, timeout,
  connection, 5xx), matched by exception class name so we don't import litellm's
  exception hierarchy eagerly. Auth/validation errors fail fast. Exponential
  backoff, 4 attempts.
- **Cost in INR.** litellm returns USD; `usd_to_inr()` converts with a single
  configurable rate (`FAIRCALL_USD_INR`, default 88) so the conversion is
  explicit and auditable. Every published FairCall number is in INR. If litellm
  has no price data for a model, cost is recorded as 0 rather than crashing a run.
- **Langfuse tracing** is wired via litellm's native callback and is enabled only
  when `FAIRCALL_LANGFUSE=1` *and* both Langfuse keys are present. The harness
  runs fully with it off.
- **`--ping`** calls each configured provider once with a tiny prompt and prints
  model, latency, INR cost and trace id. A failing provider is reported, not
  swallowed, and sets a non-zero exit code.

## Verification

- `pytest` — 12 tests pass (`tests/test_config.py`, `tests/test_llm.py`), with no
  network calls and no API keys. `complete()` is exercised through a fake litellm
  covering the happy path, missing-price cost fallback, and non-retryable errors.
- `python -m faircall.llm --ping` with no keys prints a clear "no providers
  configured" message and exits 1 (confirmed).
- `faircall --help` lists all §9 commands.

## Not done here (by design)

The `--ping` "done when" requires real provider keys and a live Langfuse
project — those are 🧑 human tasks (§11 Phase 0): create accounts, set spending
caps, fill `.env`. Once keys are in `.env`, run:

```bash
uv sync --extra dev --extra langfuse
uv run python -m faircall.llm --ping
```

and confirm each provider returns and appears as a Langfuse trace.

> Note: this machine has Python 3.14 and no `uv`; tests were verified in a local
> venv with the minimal dep set. The project still targets Python 3.11 + `uv` as
> per the brief.
