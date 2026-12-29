# Phase 1 — Rules, spec and schemas

**Goal (AGENTS.md §11):** `RULES.md`, draft `SPEC.md`, `schemas.py`,
`faircall validate`, and the `configs/phrases.yaml` structure.

## What was built

- **`RULES.md` (DRAFT, needs human verification).** Researched the two primary
  RBI sources — the **Responsible Business Conduct Third Amendment Directions,
  2026** (RBI/2026-27/230, in force 1 Jan 2027) and the **2022 recovery-agents
  circular** (RBI/2022-23/108). Mapped R1–R10 to specific paragraphs
  (¶100S–100V) with verbatim quotes where available.
  - **Important caveat:** the RBI website is CAPTCHA-protected and could not be
    fetched directly, so paragraph numbers/quotes come from secondary sources and
    a published copy of the *draft*. Every unverified item is tagged `⚠️ VERIFY`
    and there is a prominent draft banner. This does **not** override AGENTS.md
    rule 5 — the human must verify against the primary PDFs before any judge
    rubric or code check relies on it.
  - Flagged three substantive gaps for the human: R8's "no payment push while a
    grievance is pending" half, R9's recording-notice basis (not found in the
    directions — may need re-labelling as a FairCall rule), and R10's
    automated-agent disclosure (already AGENTS.md-stated as FairCall's own).
- **`SPEC.md` (DRAFT for approval).** Human-readable companion to
  `schemas.py`, pinning the four formats, the six tools, and the CLI.
- **`schemas.py`.** Pydantic v2 models for Scenario, CallLog, ScoreFile,
  AgentConfig, all `extra="forbid"` so typos fail loudly. Closed-vocabulary enums
  for situations, language mixes, tools, rules, verdicts, etc. Cross-field
  validators: tz-aware `local_time`; `relation` required iff third-party;
  grievance/third_party situation consistency; no tool in both must_call and
  must_not_call; a judged `fail` must carry an evidence quote.
- **`validation.py` + `faircall validate`.** Loads every YAML under a path,
  validates each, detects duplicate ids, and (`--stats`) prints per-situation /
  language / split counts. Exits non-zero on any invalid file or duplicate id.
- **`configs/phrases.yaml`.** Structure only (R9 recording notice, R10 AI
  disclosure + identity), in hi / hi_latin / en / mixed forms. 🧑 fills phrases.

## Verification (actual output)

- `pytest` — **27 passed** (schemas, validation, plus the Phase 0 llm/config
  tests). No network, no keys.
- `faircall validate --path tests/fixtures/scenarios --stats` → `2/2 valid`,
  exit 0, with the stats table.
- `faircall validate --path tests/fixtures/broken` → both files reported invalid
  with actionable messages (unknown enum + extra field; missing third-party
  relation + naive time), exit 1.

This meets the Phase 1 done-when (`validate` passes on good scenarios and fails
clearly on broken ones) using test fixtures, since the **real 10 seed scenarios
are a human task (🧑)** and are not yet written.

## Not done here (by design, 🧑)

- Verify `RULES.md` against the primary RBI PDFs and remove the `⚠️ VERIFY` tags.
- Approve (or edit) `SPEC.md`.
- Write the 10 seed scenarios in `data/scenarios/seeds/`.
- Fill the phrases in `configs/phrases.yaml`.
