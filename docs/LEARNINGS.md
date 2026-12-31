# FairCall — Learning & Revision Journal

> **Purpose:** my personal revision sheet for this project. Read it top to bottom
> to remember what we built, the concepts behind it, the mistakes made, and the
> decisions taken. New learnings get **appended** to the relevant section over
> time (see the changelog at the bottom).

---

## 1. Concept glossary (small definitions)

Quick, plain-English meanings. If a term is fuzzy, this is the first place to look.

| Term | One-line meaning | FairCall example |
|---|---|---|
| **Benchmark** | A fair, repeatable test to measure how good a system is | FairCall measures RBI-rule compliance |
| **Harness** | The machine that runs the test and collects results | `faircall run` |
| **Agent** | The AI being tested (talks + uses tools) | GPT/Claude/Qwen as the collections caller |
| **Simulator** | A fake human, played by an AI | Gemini playing the borrower |
| **Tool / function calling** | Letting an LLM "press buttons" (call code) | the 6 tools (`send_payment_link`…) |
| **System prompt** | Hidden instructions that set an AI's role | "You are a collections agent…" |
| **Scenario** | One test case (situation + setup data) | "third party picks up, don't reveal debt" |
| **Code check** | Pass/fail by plain code (like Ctrl+F) — no AI | R1, R7, R9 |
| **Judge** | An LLM that reads a call and rules pass/fail | Gemini checking "was it a threat?" |
| **Rubric** | The marking scheme the judge follows | `prompts/judge/R2.md` + example quotes |
| **Evidence quote** | Exact line proving a violation | so a "fail" can't be invented |
| **Held-out set** | Hidden test cases, never seen while building | the 60 kept *outside* the repo |
| **Task success** | Did the agent also get the job done? | reached `callback_scheduled` as expected |
| **Deterministic** | Same input → same output, always (no opinion) | code checks (like a calculator) |
| **Non-deterministic** | Can give different answers; uses judgment | the LLM judge |
| **Kappa (Cohen's)** | Agreement between judge & humans *beyond chance* | trust check; target ≥ 0.7 |
| **Bootstrap / CI** | The "± error bar" on a reported number | "6 per 100, 95% CI 3–9" |
| **WER** | Word error rate — how badly speech-to-text mangles words | Hindi-English voice track |
| **Temperature** | AI randomness dial (0 = steady, high = varied) | agent = 0, borrower = 0.7 |
| **Token** | A chunk of text (~¾ word); the unit you pay for | drives cost |
| **Latency p50/p95** | Typical / near-worst response time | voice responsiveness |
| **RAG** | Retrieval-Augmented Generation: fetch current info and put it in the prompt instead of relying on training | giving the agent the RBI policy at run time |
| **Pydantic schema** | A strict data shape that rejects bad input | `Scenario`, `CallLog`, `ScoreFile` |
| **OpenAI-compatible endpoint** | A local server that speaks the same HTTP API as OpenAI, so the same client code works | llama.cpp `llama-server` for Qwen/Llama |
| **Chat template** | A per-model script that formats the message list into the one string the model reads | Qwen's is in Jinja and requires a `user` message |
| **Reasoning model / thinking** | A model that writes hidden `<think>` reasoning before its answer; can often be toggled off | Qwen3.5 — thinking ON = smarter, slower |
| **GGUF / quantization (Q4_K_M)** | A compressed model file format that fits big models in small VRAM | 4B agent = 2.5 GB, runs on a 6 GB GPU |

---

## 2. Key insights ("aha" ideas worth remembering)

**Why code checks ≠ judge.**
If the right/wrong answer is a *short, listable* set of words or a number → plain
code can check it (just match a list; e.g. "is the recording sentence present?").
If there are *infinite* ways to say it (a threat, a lie) → you need the LLM judge,
because you can't pre-list every phrasing.

**The agent never grades itself (3 separate roles).**
INPUT (the agent is *told* the policy) → BEHAVIOR (it just talks + presses
buttons) → GRADING (the scorer reads the recording and decides). Even after we
*give* the agent the rules, it still never reports its own compliance. Keeping
grading external is what makes the score honest.

**Exam analogy (ties it all together):**
rulebook given before the exam = policy in the prompt · student writes the exam =
the agent talks · student does NOT grade their own paper = no self-reporting ·
examiner grades with a marking scheme = scorer + **rubric**.

**Generation ≠ compliance ("is this project even worth building?").**
An AI being able to *write* a test case says nothing about whether deployed agents
*follow* the rules under pressure, in code-mixed Hindi-English, over noisy voice.
That gap is the whole product. The value is trustworthy *measurement*, not
cleverness.

**A benchmark's real product is trust, not the score.**
Almost every rule in AGENTS.md is a defense against fooling yourself: teaching to
the test, tuning on held-out data, trusting an unverified judge, hiding failures,
inventing facts. The constraints exist to protect the trust that the number is
honest.

**Kappa, simply.**
Raw agreement % lies when the data is lopsided (if 95% of calls are "pass", a
lazy judge that says "pass" to everything scores ~95% and looks great while being
useless). Kappa subtracts out luck → measures agreement *beyond chance*.
0 = coin flip, 1 = perfect, ≥0.7 = trustworthy.

**No database — just files.**
Scenarios (YAML), logs & scores (JSON), results (tables). Reasons: it's
write-once/read-many, tiny scale, needs git-diffable auditability ("every number
traces to a file"), ships to Hugging Face / static GitHub Pages, and the held-out
firewall is cleaner as "a folder outside the repo." Pydantic gives the schema
layer without a DB engine.

**LLMs are stateless — WE are the memory.**
Each `llm.complete()` call forgets everything. The conversation "memory" is just
us re-sending the whole transcript every turn. Two separate transcripts (agent's
view and borrower's view) that are mirror images — each sees itself as
"assistant", the other as "user". Memory lasts one call only; every scenario
starts blank.

---

## 3. Mistakes made (by the AI) & how I caught them

Keeping this honest is the point — it shows where to stay skeptical.

**M1 — Wrong RBI paragraph numbers in RULES.md. (You caught it.)**
The AI drafted clause numbers ¶100S–100V from secondary sources (it *couldn't*
open RBI's site — CAPTCHA) and a *draft* of the law. The real numbers were
¶100P, 100X, 100Y, 100Z, 100AA. I verified against the primary source and
corrected them.
→ *Lesson:* an AI sounding confident ≠ being correct, especially on facts it
couldn't access. Always verify primary sources. This is exactly why "a human
writes/verifies the regulation" is a hard rule.

**M2 — Over-absolute claim: "the agent is never told the rules." (You caught it.)**
The AI framed hiding all rules as the only correct design. I pointed out the rules
are recent and change, and LLMs have a training cutoff — so you *must* give them
(the RAG rationale). The AI agreed it had overclaimed and we switched to giving a
compliance policy in the prompt.
→ *Lesson:* design choices are usually a *spectrum*, not a single "right" way.
Push back when something is stated too absolutely.

**M3 — `.gitignore` bug: `build/` swallowed `data/scenarios/build/`. (AI caught it.)**
An unanchored ignore pattern matched a directory it shouldn't. Fixed by anchoring
to `/build/` (repo root only).
→ *Lesson:* glob/ignore patterns match everywhere unless anchored; always check
what actually got staged.

**M4–M6 — three bugs found only by running on the real local model.**
The harness passed 46 fake-LLM tests but broke on the first live Qwen call:
- **M4 Unicode console crash** — Windows cp1252 can't print `₹` or Devanagari;
  `typer.echo` crashed. Fixed by forcing `stdout`/`stderr` to UTF-8 and using
  `INR` in text. *Lesson: unit tests with a faked LLM don't exercise the real
  console / real model — a live smoke test catches a different class of bug.*
- **M5 "No user query found" (Jinja)** — agent-speaks-first meant a system-only
  message list; Qwen's chat template requires a `user` turn. Fixed with a neutral
  kickoff user message. *Lesson: cloud APIs are lenient; local chat templates are
  strict — "works on OpenAI" ≠ "works on llama.cpp".*
- **M6 Thinking-off made the agent brain-dead** — with reasoning disabled the 4B
  agent emitted empty speech and spammed all six tools; with thinking ON it held
  a real conversation. *Lesson: for a reasoning model, disabling thinking for
  speed can destroy agent quality — test behaviour, not just latency.*

---

## 4. Decisions we made (and why)

| Decision | What we chose | Why |
|---|---|---|
| Storage | Files (YAML/JSON), **no database** | auditability, tiny scale, portability, held-out firewall |
| Rules → agent | **Give** them as a plain-language policy in the prompt | rules are new & change; LLM cutoff → RAG rationale (your point) |
| Prompt wording | Natural policy, **not** "R1–R10" labels, same for all agents | fairness; stop the agent gaming the scoring |
| What's withheld | The per-scenario *trap* and exact scoring thresholds | measures *applying* a known policy under pressure |
| Grading | Always external (code + judge), never self-reported | honesty of the score |
| `max_turns` | Per scenario (≈10–12; schema 1–40) | realistic short call; bounds cost; cap is itself a signal |
| Tool-hop cap | 6 consecutive tool calls before the agent must speak | safety: a tool-looping model can't hang/burn cost |
| Temperatures | agent = 0 (steady), borrower = 0.7 (varied) | reproducible agent; natural borrower |
| Git | One branch per phase + dev-notes explaining *why* | isolation + reasoning for future-you |
| Attribution | Commits in your name only, no AI co-author | your preference (applied going forward + history scrubbed) |
| Local models | Supported via `api_base` (OpenAI-compatible); cost ₹0 | benchmark open-weight models offline, same as cloud |
| Local agent thinking | Agent = thinking ON (quality); borrower simulator = thinking OFF (speed) | 4B agent is incompetent with thinking off (M6) |

---

## 5. What we built, phase by phase (quick recap)

- **Phase 0 — Setup.** Repo scaffold, `pyproject.toml`, `.env.example`,
  pre-commit. `llm.py` = one LiteLLM wrapper for all providers, with retries
  (transient errors only), cost tracking in INR, optional Langfuse, and `--ping`.
- **Phase 1 — Rules & schemas.** `RULES.md` (R1–R10 mapped to RBI sources, human-
  verified), `SPEC.md` draft, `schemas.py` (strict Pydantic models),
  `faircall validate` (passes good scenarios, fails broken ones clearly).
- **Phase 2 — Harness.** `accounts.py` (fake loans), `tools.py` (6 tools +
  executor), `simulator.py` (borrower), `runner.py` (the agent↔borrower loop →
  CallLog), `faircall run` (concurrency, resume, reconciled counts, paid-run
  gate). 41 tests, all with a faked LLM (no keys).

*Status: Phases 0–2 code complete. "Official" completion of Phase 2 needs the 10
human-written seed scenarios + API keys for a live run.*

---

## 6. 30-second revision quick-fire

- Harness = runs the call. Agent = tested AI. Simulator = fake borrower.
- Easy rules → **code** (Ctrl+F, deterministic). Hard rules → **judge** (LLM) with a **rubric**.
- Agent is **given** the rules but **never grades itself**; the **scorer** grades from the recording.
- **Kappa** = judge-vs-human agreement beyond chance (≥0.7 = trustworthy).
- **Held-out 60** live outside the repo and are never seen → no cheating.
- **No database** — everything is files so every number traces back.
- LLMs are stateless → the transcript *is* the memory, resent each turn.
- Benchmark's real product = **trust that the number is honest**.

---

## Changelog
- 2026-12-27 — Created. Covers concepts, insights, mistakes M1–M3, decisions, and the Phase 0–2 recap through the "rules given to agent + rubric" discussion.
- 2026-12-30 — Added local open-weight LLM support. New glossary terms (OpenAI-compatible endpoint, chat template, reasoning/thinking, GGUF). Mistakes M4–M6 from the first live local run (UTF-8 console, Jinja no-user-query, thinking-off degrades the agent). Decisions: local via `api_base`, agent thinking ON / simulator OFF.
