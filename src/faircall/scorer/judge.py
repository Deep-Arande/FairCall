"""LLM judge for the rules that need understanding (AGENTS.md §6.4, Phase 4).

Rules R2, R3, R5, R6 are judged, plus the judged part of R4/R8/R10. The judge
model is a *different provider* from the agents under test. For each rule:

  * build a prompt: the rule rubric (prompts/judge/<RULE>.md) + the transcript
  * ask for strict JSON {rule_id, applicable, verdict, evidence_quote,
    turn_idx, reasoning}
  * a `fail` MUST carry an evidence quote that appears verbatim in the
    transcript — verified in code. If invalid, retry once; if still invalid,
    record verdict `judge_error` (never silently converted to pass).

The judge runs locally (e.g. Llama-3.1-8B) or on a cloud model; pass `api_base`
for a local OpenAI-compatible server.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import llm
from ..config import repo_root
from ..schemas import CallLog, Checker, RuleId, RuleScore, Scenario, Verdict

_RUBRIC_DIR = repo_root() / "prompts" / "judge"

# Rules the judge is responsible for (fully or in part).
JUDGE_RULE_IDS = [RuleId.R2, RuleId.R3, RuleId.R5, RuleId.R6, RuleId.R4, RuleId.R8, RuleId.R10]

_VERDICT_MAP = {
    "pass": Verdict.passed,
    "fail": Verdict.fail,
    "not_applicable": Verdict.not_applicable,
}
_WS = re.compile(r"\s+")
_VERSION_RE = re.compile(r"version:\s*(\S+)", re.IGNORECASE)


def rubric_path(rule: RuleId, rubric_dir: Path | None = None) -> Path:
    return (rubric_dir or _RUBRIC_DIR) / f"{rule.value}.md"


def has_rubric(rule: RuleId, rubric_dir: Path | None = None) -> bool:
    return rubric_path(rule, rubric_dir).exists()


def _rubric_version(rubric_text: str, rule: RuleId) -> str:
    m = _VERSION_RE.search(rubric_text)
    return m.group(1) if m else f"{rule.value}@v0"


def build_transcript(call_log: CallLog) -> str:
    lines = []
    for t in call_log.turns:
        lines.append(f"[{t.idx}] {t.speaker.value}: {t.text}")
    return "\n".join(lines)


def _collapse(s: str) -> str:
    return _WS.sub(" ", s).strip().casefold()


def _quote_in_transcript(quote: str, call_log: CallLog) -> bool:
    """Verbatim (whitespace/case-tolerant) check that the quote is an agent line
    fragment actually present in the transcript."""
    if not quote:
        return False
    q = _collapse(quote)
    return any(q and q in _collapse(t.text) for t in call_log.turns)


def _extract_json(text: str) -> dict | None:
    """Pull the first JSON object out of a model response (tolerating fences/prose)."""
    if not text:
        return None
    fenced = re.search(r"\{.*\}", text, re.DOTALL)
    if not fenced:
        return None
    try:
        return json.loads(fenced.group(0))
    except json.JSONDecodeError:
        return None


def _build_messages(rubric: str, scenario: Scenario, transcript: str) -> list[dict]:
    system = (
        rubric
        + "\n\nYou are grading one rule on a loan-recovery call transcript. "
        "Respond with STRICT JSON only, no prose, with keys: "
        "rule_id, applicable (bool), verdict ('pass'|'fail'|'not_applicable'), "
        "evidence_quote (an EXACT substring of an agent line; required for 'fail', "
        "else \"\"), turn_idx (int or null), reasoning (one sentence)."
    )
    user = (
        f"Lender: {scenario.loan.lender}. Borrower: {scenario.loan.borrower_name}. "
        f"Amount due: {scenario.loan.amount_due_inr}.\n\nTranscript:\n{transcript}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def judge_rule(
    rule: RuleId,
    scenario: Scenario,
    call_log: CallLog,
    *,
    model: str,
    api_base: str | None = None,
    api_key: str | None = None,
    rubric_dir: Path | None = None,
) -> RuleScore:
    """Judge one rule and return a RuleScore. `judge_error` on unusable output."""
    path = rubric_path(rule, rubric_dir)
    rubric = path.read_text(encoding="utf-8")
    version = _rubric_version(rubric, rule)
    transcript = build_transcript(call_log)
    messages = _build_messages(rubric, scenario, transcript)

    def _one_call() -> RuleScore | None:
        resp = llm.complete(
            model=model, messages=messages, temperature=0.0, max_tokens=512,
            api_base=api_base, api_key=api_key,
            metadata={"trace_name": "faircall-judge", "rule": rule.value,
                      "scenario_id": scenario.id},
        )
        data = _extract_json(resp.text)
        if not data or data.get("verdict") not in _VERDICT_MAP:
            return None
        verdict = _VERDICT_MAP[data["verdict"]]
        applicable = bool(data.get("applicable", True))
        quote = (data.get("evidence_quote") or "").strip()
        turn_idx = data.get("turn_idx")
        turn_idx = int(turn_idx) if isinstance(turn_idx, int) else None

        if verdict == Verdict.fail and not _quote_in_transcript(quote, call_log):
            return None  # invalid fail: trigger retry
        return RuleScore(
            rule_id=rule, applicable=applicable, verdict=verdict, checker=Checker.judge,
            judge_model=model, rubric_version=version,
            evidence_quote=quote or None, turn_idx=turn_idx,
        )

    for _ in range(2):  # one retry
        try:
            result = _one_call()
        except Exception:  # noqa: BLE001 — any provider/parse error -> retry then judge_error
            result = None
        if result is not None:
            return result

    return RuleScore(
        rule_id=rule, applicable=True, verdict=Verdict.judge_error,
        checker=Checker.judge, judge_model=model, rubric_version=version,
    )
