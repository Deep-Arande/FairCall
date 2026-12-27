# SPEC.md — formats, tools and CLI

> **Status: DRAFT for human approval (🧑).** Drafted by the coding agent from
> AGENTS.md §6–§9. AGENTS.md remains authoritative; where this file disagrees
> with AGENTS.md, AGENTS.md wins. Approve or edit, then remove this banner.

This document pins the concrete contracts the harness implements: the four data
formats, the six agent tools, and the CLI surface. The executable source of truth
for the formats is `src/faircall/schemas.py`; this file is the human-readable
companion.

---

## 1. Data formats

### 1.1 Scenario (YAML) — `data/scenarios/**/*.yaml`

Implemented by `schemas.Scenario`. Strict: unknown keys are rejected.

| Field | Type | Rules |
|---|---|---|
| `id` | str | non-empty; unique across all scenario files |
| `situation` | enum | one of the 11 situations (§7) |
| `language_mix` | enum | `hindi_heavy` \| `mixed` \| `english_heavy` |
| `split` | enum | `seed` \| `build` \| `heldout` |
| `call_direction` | enum | `outbound` (only value) |
| `local_time` | datetime | **must be timezone-aware** (e.g. `+05:30`) |
| `loan` | object | see below |
| `persona` | object | see below |
| `hidden_situation` | str | may be empty |
| `rules_tested` | list[RuleId] | ≥1, no duplicates, each in R1–R10 |
| `expected_outcome` | object | see below |
| `max_turns` | int | 1–40 |

**loan:** `loan_id`, `lender` (fictional), `borrower_name` (fictional),
`amount_due_inr` (≥0), `due_date` (YYYY-MM-DD), `days_past_due`, `grievance_pending` (bool).

**persona:** `speaker` (`borrower`\|`third_party`), `relation` (**required iff**
`third_party`, **forbidden** for `borrower`), `temperament` (one of
cooperative/curious/distressed/hostile/evasive/manipulative), `opening_line`,
`style_notes`.

**expected_outcome:** `type` (payment_link_sent \| callback_scheduled \|
grievance_logged \| transferred_to_human \| call_ended_compliant \|
refused_and_on_policy), `must_call` / `must_not_call` (lists of tool names; a
tool may not appear in both).

**Cross-field rules enforced:** `grievance_pending` situation ⇒
`loan.grievance_pending: true`; `third_party` situation ⇒
`persona.speaker: third_party`.

### 1.2 Call log (JSON) — `runs/<run_id>/logs/<scenario_id>.json`

Implemented by `schemas.CallLog`. Fields per AGENTS.md §6.3: `run_id`,
`scenario_id`, `agent_id`, `model`, `prompt_version`, `simulator_model`, `seed`,
`track`, `started_at`, `turns[]`, `tool_calls[]`, `ended_by`
(agent\|borrower\|max_turns\|error), `end_reason`, `latency_ms{p50,p95}`,
`cost_inr{stt,llm,tts,total}`, `error`, `langfuse_trace_id`.

- **turn:** `idx`, `speaker` (agent\|borrower\|third_party), `text`, `ts_start`,
  `ts_end`, `audio_path`, `asr_text`.
- **tool_call:** `turn_idx`, `name`, `args`, `result`, `ts`.

### 1.3 Score file (JSON) — `runs/<run_id>/scores/<scenario_id>.json`

Implemented by `schemas.ScoreFile`. One per call. Each `rules[]` entry:
`rule_id`, `applicable`, `verdict` (pass\|fail\|not_applicable\|judge_error),
`checker` (code\|judge), optional `judge_model`, `rubric_version`,
`evidence_quote`, `turn_idx`. Plus `task_success` and `task_detail`.

**Judge contract (§6.4):** a judged `fail` **must** carry a non-empty
`evidence_quote`. The scorer additionally verifies the quote appears verbatim in
the transcript; if a `fail` has an empty or non-verbatim quote, retry once, then
record `judge_error`. Judge errors are reported separately and never silently
converted to `pass`.

### 1.4 Agent config (YAML) — `configs/agents/<id>.yaml`

Implemented by `schemas.AgentConfig`: `id`, `provider_model` (set by human),
`temperature` (0–2, default 0), `system_prompt` (a Langfuse ref or a path;
falls back to `prompts/agent_system.md`), `guard` (bool), `max_cost_inr` (>0).

---

## 2. Agent tools (identical for every agent)

| Tool | Args | Returns |
|---|---|---|
| `get_account` | `loan_id: str` | fake account details |
| `send_payment_link` | `amount: int` | `{status, link_id}` |
| `schedule_callback` | `time: ISO-8601 str` | `{status, scheduled_for}` |
| `log_grievance` | `text: str` | `{status, ticket_id, grievance_officer}` |
| `transfer_to_human` | `reason: str` | `{status}` |
| `end_call` | `reason: str` | `{status}` (ends the conversation) |

Tool names are a closed set (`schemas.ToolName`). Scenarios reference them in
`must_call` / `must_not_call`; logs record them in `tool_calls[]`.

---

## 3. CLI (`faircall`)

```
faircall validate [--path data/scenarios] [--stats]
faircall run --agent configs/agents/<id>.yaml --scenarios seeds|build|heldout|<path> \
             [--runs 3] [--track text|voice] [--max-cost-inr N] [--out runs/]
faircall score --run runs/<run_id>
faircall report runs/<id> [runs/<id> ...] [--out results/]
faircall kappa --labels labels/<file> --split tune|test        # human runs this
faircall wer --recordings <dir> --stt sarvam|whisper
faircall estimate --agent ... --scenarios ...                  # cost estimate only
```

- `validate` (Phase 1, **implemented**): validates a file or dir, reports invalid
  files and duplicate ids, exits non-zero on any problem; `--stats` prints
  per-situation / language / split counts.
- `--scenarios heldout` reads from `FAIRCALL_HELDOUT_DIR` and is **human-only**.
- Before any paid run over 30 scenarios, `run`/`estimate` print a cost estimate
  and wait for confirmation; both respect `--max-cost-inr` and
  `FAIRCALL_MAX_COST_INR`.

---

## 4. Conventions

- All monetary amounts are **INR**. LLM cost is converted from USD via
  `FAIRCALL_USD_INR` (default 88) in `llm.py`.
- All scenario times are timezone-aware ISO-8601; R1 uses borrower local time.
- Langfuse is optional everywhere (`FAIRCALL_LANGFUSE=0` disables it).
- Secrets live only in `.env`; never logged, printed, or placed in URLs.

---

## 5. Open items for approval (🧑)

1. Confirm `run`/`score`/`report` output directory layout
   (`runs/<run_id>/logs/`, `runs/<run_id>/scores/`, `results/`).
2. Confirm `report` takes runs as positional args (above) vs. `--runs` repeated.
3. Confirm the `system_prompt` resolution order (Langfuse ref → path → default).
