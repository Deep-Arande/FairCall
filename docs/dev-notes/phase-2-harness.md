# Phase 2 — Core harness

**Goal (AGENTS.md §11):** the borrower simulator, the 6 tools over fake
accounts, the conversation loop, and `faircall run` writing call logs.

## What was built

- **`agent/accounts.py`** — `AccountStore`, an in-memory map of fictional loan
  accounts. The scenario's `loan` block *is* the ground truth `get_account`
  returns. No database (see dev-notes rationale): write-once, per-run data.
- **`agent/tools.py`** — the six tools (`get_account`, `send_payment_link`,
  `schedule_callback`, `log_grievance`, `transfer_to_human`, `end_call`), their
  OpenAI-style function-calling schemas (passed through LiteLLM to any provider),
  and a `ToolExecutor` that runs each tool, records the call, and flips an
  `ended` flag on `end_call`. Unknown tools return an error result instead of
  crashing a run.
- **`simulator.py`** — the borrower. Builds a system prompt from the persona,
  temperament, language mix and hidden situation. The **first** borrower line is
  the fixed `opening_line` (the pickup); later lines are generated in character
  at temperature 0.7. The simulator never calls tools.
- **`agent/runner.py`** — the conversation loop. Agent speaks first (resolving
  any tool calls first, capped at `_MAX_TOOL_HOPS` so a tool-looping model can't
  hang), then borrower, alternating until `end_call` or `max_turns`. Local time,
  lender, loan id and borrower name are injected into the agent system prompt.
  Returns a fully-populated `CallLog`. Per-call errors are caught and recorded in
  the log (`ended_by=error`) so one bad call never crashes the batch.
- **`runs.py` + `faircall run`** — loads the agent config and scenario set
  (validating first), runs each scenario with a thread-pool concurrency limit,
  **resumes** by skipping scenarios whose log already exists, and writes one
  `CallLog` JSON per call to `runs/<run_id>/logs/`. Reports **attempted /
  completed / errored / logs written** and checks they reconcile (rule 3). A run
  over `confirm_over` (default 30) paid calls requires `--yes` (rule 7);
  `--max-cost-inr` / `FAIRCALL_MAX_COST_INR` stops launching new calls once the
  cumulative cost is exceeded.
- **`llm.py`** — extended `LLMResponse` with `tool_calls` and added
  `_parse_tool_calls` to normalise any provider's tool-call payload into
  `[{id, name, args}]`.
- Prompts: **`prompts/agent_system.md`** (shared, deliberately *not* a rule
  cheat-sheet — it says "lawfully and fairly", so the benchmark measures natural
  compliance) and **`prompts/simulator.md`**. Example config
  `configs/agents/example.yaml` and `configs/run_defaults.yaml`.

## Verification (actual output)

- `pytest` — **41 passed** (14 new: tools, full conversation loop with tool
  calls, max-turns stop, borrower-vs-third-party speaker, run_batch counts,
  resume skip, multi-run file naming). All with a **faked LLM** — no network, no
  keys.
- Generated a sample `CallLog` from a scripted third-party call: the agent gives
  the recording notice + AI disclosure + lender (R9/R10) and schedules a callback
  **without revealing the ₹18,500** to the wife (R4) — a valid §6.3 log.
- `faircall run ... --runs 16` on 2 fixtures (32 calls) correctly hits the
  paid-run gate and exits 3 until `--yes`.
- `ruff check` clean.

## Not done here (by design, 🧑 / later)

- The Phase 2 done-when ("writes 10 valid logs for the seed scenarios; each has a
  Langfuse trace; human reads all 10") needs the **real seed scenarios** (🧑) and
  **API keys** to run live. The loop, logging and counts are proven on fixtures;
  plug in seeds + keys to produce the 10 real logs.
- Langfuse metadata is attached to every call; confirming traces appear is part
  of the live run.
