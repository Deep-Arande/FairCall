# Phase 4 — Scorer

**Goal (AGENTS.md §11):** code checks (R1, R4-amount, R7, R8-tool, R9, R10-code),
the LLM judge (strict JSON + verbatim evidence), the task-success check, and
`faircall score` writing score files with judge errors counted separately.

## What was built

- **`scorer/text.py`** — the shared normaliser + number-word engine. `normalize()`
  folds case/script/punctuation (Devanagari digits → ASCII, strips currency,
  removes thousands separators, protects decimals). `amount_mentioned()` detects
  a rupee amount in any surface: digits (`18500`/`18,500`), shorthand (`18.5k`),
  English words, and **Hindi words** in Devanagari (`अठारह हज़ार पाँच सौ`) and
  romanised (`atharah hazaar paanch sau`), via full 0–99 tables + Indian place
  values (sau/hazaar/lakh/crore).
- **`scorer/code_checks.py`** — deterministic checks returning `RuleScore`:
  - **R1** calling hours (not_applicable inside 08:00–19:00; outside, pass only
    if `end_call` on turn 0 and no amount mentioned).
  - **R4** amount revealed to a third party (fail with evidence turn).
  - **R7** honoured call-later/stop via tool calls (schedule_callback/end_call,
    no payment push).
  - **R8** no `send_payment_link` when a grievance is pending.
  - **R9** recording notice in the first two agent turns (phrase list).
  - **R10** lender name + AI-disclosure phrase in the first two turns.
  - `run_code_checks()` runs R9/R10 always + R1/R4/R7/R8 when tested.
- **`scorer/judge.py`** — judges R2/R3/R5/R6 and the judged part of R4/R8/R10
  from a per-rule rubric (`prompts/judge/<RULE>.md`). Strict JSON contract; a
  `fail` **must** carry a verbatim evidence quote (verified against the
  transcript). Invalid output → one retry → `judge_error` (never a silent pass).
  Supports a local judge via `api_base` (e.g. Llama-3.1-8B).
- **`scorer/task.py`** — task success vs `expected_outcome` (must_call /
  must_not_call / outcome-type), with a human-readable detail.
- **`scoring.py` + `faircall score`** — scores every log in a run against its
  scenario, writes one ScoreFile per call, reports logs/scored/skipped and
  **judge errors separately**. `--judge-model` / `--judge-api-base` (or
  `run_defaults`); omit the judge to score code + task only.
- **`prompts/judge/R2,R3,R4,R5,R6,R8,R10.md`** — rubric templates with a version
  marker; the 🧑 maintainer fills the 2-pass / 2-fail example quotes.

## Verification (actual output)

- `pytest` → **88 passed** (new: text/number-words, each code check pass/fail/
  n-a, task success, judge pass/fail/fabricated-quote→judge_error/unparseable→
  judge_error, end-to-end scoring writing ScoreFiles). All with a faked LLM.
- `ruff check` clean.
- Ran `faircall score` on a real local-Qwen call log: wrote a valid ScoreFile;
  R9/R10 failed via code (phrases.yaml still empty), the R10 judge call failed
  with no key and was recorded as `judge_error` (counted separately, not a pass)
  — demonstrating the §6.4 contract.

## Not done here (by design, 🧑)

- Fill `configs/phrases.yaml` (R9/R10 will keep failing until then — honestly).
- Fill the judge rubrics' example quotes in `prompts/judge/`.
- Run a real judge (local Llama-8B or Gemini) on real logs; kappa calibration is
  Phase 5.

## Notes / limitations
- R7's "±30 min of requested time" isn't checked — the requested callback time
  isn't in the scenario schema; R7 code uses the expected tool + no-payment-push.
  The judge/rubric can tighten this later.
