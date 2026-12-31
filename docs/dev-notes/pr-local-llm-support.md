# PR — Local open-weight LLM support

**Base:** `main`  ←  **Compare:** `local-llm-support`

**PR title:**
```
Local open-weight LLM support + first live local smoke test
```

**PR description (copy below):**

---

## Local / open-weight LLM support

Lets FairCall benchmark **local open-weight models** (llama.cpp's `llama-server`,
or any OpenAI-compatible server) alongside cloud API models — same scenarios,
same scoring. Also includes the fixes found while running the first real call on
a local Qwen3.5-4B.

### What changed
- **`AgentConfig`**: `api_base`, `api_key_env` (local endpoint), plus
  `max_tokens` and `extra_body` (pass-through for e.g. toggling a reasoning
  model's thinking).
- **`llm.complete`**: forwards `api_base`/`api_key`/`extra_body`/`max_tokens`;
  injects a dummy key and **skips pricing (cost ₹0)** for local; strips inline
  `<think>` blocks.
- **`runner`/`simulator`/`runs`/CLI**: thread the endpoint + token/thinking
  settings to agent and simulator; fully-local runs **skip the paid-run gate**.
  New flags: `--simulator-api-base`, `--simulator-max-tokens`,
  `--simulator-no-thinking`.
- **`configs/agents/qwen-local.yaml`**, `run_defaults` simulator keys.
- **50 synthetic smoke-test scenarios** in `data/scenarios/harness_test/`
  (disposable; not the benchmark dataset).

### Fixes from the first live local run (one scenario, end to end)
1. **UTF-8 console** — forced `stdout`/`stderr` to UTF-8 and replaced `₹` with
   `INR` in printed output (Windows cp1252 crashed on Devanagari / `₹`).
2. **Kickoff user turn** — the agent speaks first, so its opening request was
   system-only; Qwen's chat template requires a user message ("No user query
   found"). Added a neutral `[call connected… begin]` user turn.
3. **Agent thinking ON** — with thinking OFF the 4B agent emitted empty speech
   and blindly called all six tools; with thinking ON it held a real
   conversation (identified itself, recording notice, offered payment). Agent
   now runs thinking ON (`max_tokens: 2048`); the borrower simulator stays
   thinking-OFF for speed.

### Testing
- `pytest` → **48 passed** (local wiring, extra_body/max_tokens forwarding,
  think-strip, endpoint threading). `ruff` clean.
- One scenario ran green end-to-end on a live local Qwen (`attempted 1 /
  completed 1 / errored 0`), producing a sensible transcript.

### Notes / known model behaviour (not harness bugs)
- 4B agent can repeat itself, drift language, and sometimes *offer* a payment
  link without calling `send_payment_link` (task would score as not completed).
- Full 50-scenario local run is slow (thinking-on, sequential, 6 GB GPU).

### Human tasks (🧑)
- Approve/launch the full 50-scenario smoke run; restart the llama-server first.
