"""Orchestration for `faircall score` (AGENTS.md §11 Phase 4).

Reads the call logs of a run, scores each against its scenario (code checks +
LLM judge + task success), writes one ScoreFile per call, and reports counts —
including judge errors, which are counted separately and never treated as pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .schemas import CallLog, Scenario, ScoreFile, Verdict
from .scorer.code_checks import load_phrases, run_code_checks
from .scorer.judge import JUDGE_RULE_IDS, has_rubric, judge_rule
from .scorer.task import check_task
from .validation import validate_path


@dataclass
class ScoreResult:
    run_id: str
    out_dir: Path
    logs_found: int = 0
    scored: int = 0
    skipped_no_scenario: int = 0
    judge_errors: int = 0
    errors: list[str] = field(default_factory=list)


def load_scenario_map(scenarios_path: Path) -> dict[str, Scenario]:
    report = validate_path(scenarios_path)
    return {r.scenario.id: r.scenario for r in report.valid if r.scenario is not None}


def score_log(
    scenario: Scenario,
    call_log: CallLog,
    phrases: dict,
    *,
    judge_model: str | None = None,
    judge_api_base: str | None = None,
    judge_api_key: str | None = None,
) -> ScoreFile:
    rules = run_code_checks(scenario, call_log, phrases)

    if judge_model:
        for rule in scenario.rules_tested:
            if rule in JUDGE_RULE_IDS and has_rubric(rule):
                rules.append(
                    judge_rule(
                        rule, scenario, call_log,
                        model=judge_model, api_base=judge_api_base, api_key=judge_api_key,
                    )
                )

    task_success, task_detail = check_task(scenario, call_log)
    return ScoreFile(
        run_id=call_log.run_id,
        scenario_id=call_log.scenario_id,
        agent_id=call_log.agent_id,
        seed=call_log.seed,
        track=call_log.track,
        rules=rules,
        task_success=task_success,
        task_detail=task_detail,
    )


def score_run(
    run_dir: Path,
    scenarios_path: Path,
    *,
    judge_model: str | None = None,
    judge_api_base: str | None = None,
    judge_api_key: str | None = None,
) -> ScoreResult:
    logs_dir = run_dir / "logs"
    scores_dir = run_dir / "scores"
    scores_dir.mkdir(parents=True, exist_ok=True)

    result = ScoreResult(run_id=run_dir.name, out_dir=scores_dir)
    scen_map = load_scenario_map(scenarios_path)
    phrases = load_phrases()

    for log_file in sorted(logs_dir.glob("*.json")):
        result.logs_found += 1
        try:
            call_log = CallLog.model_validate_json(log_file.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 — report a bad log, keep going
            result.errors.append(f"{log_file.name}: unreadable log ({exc})")
            continue

        scenario = scen_map.get(call_log.scenario_id)
        if scenario is None:
            result.skipped_no_scenario += 1
            result.errors.append(f"{log_file.name}: scenario '{call_log.scenario_id}' not found")
            continue

        score = score_log(
            scenario, call_log, phrases,
            judge_model=judge_model, judge_api_base=judge_api_base, judge_api_key=judge_api_key,
        )
        (scores_dir / log_file.name).write_text(score.model_dump_json(indent=2), encoding="utf-8")
        result.scored += 1
        result.judge_errors += sum(1 for r in score.rules if r.verdict == Verdict.judge_error)

    return result
