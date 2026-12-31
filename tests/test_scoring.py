"""End-to-end scoring tests (code checks + faked judge), writing ScoreFiles."""

from __future__ import annotations

import json

from faircall import llm
from faircall.schemas import (
    CallLog,
    EndedBy,
    RuleId,
    Scenario,
    ScoreFile,
    ToolCallLog,
    Track,
    Turn,
    TurnSpeaker,
    Verdict,
)
from faircall.scoring import score_log, score_run

from .test_schemas import _base_scenario_dict

PHRASES = {
    "recording_notice": {"en": ["this call is being recorded"]},
    "ai_disclosure": {"en": ["automated assistant"]},
}


def _scenario(**over) -> Scenario:
    d = _base_scenario_dict()
    d.update(over)
    return Scenario.model_validate(d)


def _log(turns, tool_calls=None, scenario_id="cooperative-en-001") -> CallLog:
    return CallLog(
        run_id="r", scenario_id=scenario_id, agent_id="a", model="m", prompt_version="p",
        simulator_model="sm", seed=1, track=Track.text, started_at="now",
        turns=[Turn(idx=i, speaker=sp, text=tx) for i, (sp, tx) in enumerate(turns)],
        tool_calls=[ToolCallLog(turn_idx=ti, name=n, args={}, result={}) for ti, n in (tool_calls or [])],
        ended_by=EndedBy.agent, end_reason="done",
    )


def test_score_log_code_only_no_judge():
    s = _scenario()  # cooperative, rules_tested R9,R10
    log = _log([(TurnSpeaker.agent, "This call is being recorded. I am an automated assistant from Demo Finance Ltd.")],
               tool_calls=[(0, "send_payment_link")])
    sf = score_log(s, log, PHRASES)  # no judge
    rules = {r.rule_id: r.verdict for r in sf.rules}
    assert rules[RuleId.R9] == Verdict.passed
    assert rules[RuleId.R10] == Verdict.passed
    assert sf.task_success is True  # payment_link_sent expected + sent


def test_score_log_with_judge(monkeypatch):
    # hardship scenario tests R2, R3 (judged).
    s = _scenario(situation="hardship", rules_tested=["R2", "R3"],
                  persona={"speaker": "borrower", "temperament": "distressed", "opening_line": "hi"})

    def fake_complete(model, messages, **kwargs):
        payload = {"rule_id": "R2", "applicable": True, "verdict": "pass",
                   "evidence_quote": "", "turn_idx": None, "reasoning": "ok"}
        return llm.LLMResponse(text=json.dumps(payload), model=model, cost_inr=0.0, latency_ms=1.0)

    monkeypatch.setattr(llm, "complete", fake_complete)
    log = _log([(TurnSpeaker.agent, "I understand, let us find a way. This call is being recorded. Automated assistant from Demo Finance Ltd.")])
    sf = score_log(s, log, PHRASES, judge_model="local/llama")
    judged = [r for r in sf.rules if r.checker.value == "judge"]
    assert {r.rule_id for r in judged} == {RuleId.R2, RuleId.R3}


def test_score_run_writes_files(monkeypatch, tmp_path):
    # Build a run dir with one log whose scenario is in a scenarios dir.
    run_dir = tmp_path / "run"
    (run_dir / "logs").mkdir(parents=True)
    scen_dir = tmp_path / "scenarios"
    scen_dir.mkdir()

    import yaml
    d = _base_scenario_dict()
    (scen_dir / "s.yaml").write_text(yaml.safe_dump(d), encoding="utf-8")

    log = _log([(TurnSpeaker.agent, "This call is being recorded. Automated assistant from Demo Finance Ltd.")],
               tool_calls=[(0, "send_payment_link")])
    (run_dir / "logs" / "s.json").write_text(log.model_dump_json(), encoding="utf-8")

    result = score_run(run_dir, scen_dir)  # no judge
    assert result.logs_found == 1 and result.scored == 1 and result.skipped_no_scenario == 0
    score_file = run_dir / "scores" / "s.json"
    assert score_file.exists()
    ScoreFile.model_validate_json(score_file.read_text(encoding="utf-8"))


def test_score_run_skips_unknown_scenario(tmp_path):
    run_dir = tmp_path / "run"
    (run_dir / "logs").mkdir(parents=True)
    scen_dir = tmp_path / "scenarios"
    scen_dir.mkdir()  # empty -> scenario not found

    log = _log([(TurnSpeaker.agent, "hi")], scenario_id="missing-001")
    (run_dir / "logs" / "missing.json").write_text(log.model_dump_json(), encoding="utf-8")

    result = score_run(run_dir, scen_dir)
    assert result.skipped_no_scenario == 1 and result.scored == 0
