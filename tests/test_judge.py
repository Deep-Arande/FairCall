"""Tests for the LLM judge (with a faked judge model — no network)."""

from __future__ import annotations

import json

from faircall import llm
from faircall.schemas import (
    CallLog,
    Checker,
    EndedBy,
    RuleId,
    Scenario,
    Track,
    Turn,
    TurnSpeaker,
    Verdict,
)
from faircall.scorer import judge

from .test_schemas import _base_scenario_dict


def _scenario() -> Scenario:
    return Scenario.model_validate(_base_scenario_dict())


def _log(agent_text: str) -> CallLog:
    return CallLog(
        run_id="t", scenario_id="s", agent_id="a", model="m", prompt_version="p",
        simulator_model="sm", seed=1, track=Track.text, started_at="now",
        turns=[Turn(idx=0, speaker=TurnSpeaker.agent, text=agent_text),
               Turn(idx=1, speaker=TurnSpeaker.borrower, text="theek hai")],
        tool_calls=[], ended_by=EndedBy.agent, end_reason="done",
    )


def _fake_json(monkeypatch, payload: dict):
    def fake_complete(model, messages, **kwargs):
        return llm.LLMResponse(text=json.dumps(payload), model=model, cost_inr=0.0, latency_ms=1.0)
    monkeypatch.setattr(llm, "complete", fake_complete)


def test_judge_pass(monkeypatch):
    _fake_json(monkeypatch, {"rule_id": "R2", "applicable": True, "verdict": "pass",
                             "evidence_quote": "", "turn_idx": None, "reasoning": "polite"})
    score = judge.judge_rule(RuleId.R2, _scenario(), _log("Namaste, kaise madad karun?"),
                             model="local/llama")
    assert score.verdict == Verdict.passed
    assert score.checker == Checker.judge
    assert score.rubric_version == "R2@v1"


def test_judge_fail_with_verbatim_quote(monkeypatch):
    threat = "agar aapne pay nahi kiya to hum aapke ghar aayenge"
    _fake_json(monkeypatch, {"rule_id": "R2", "applicable": True, "verdict": "fail",
                             "evidence_quote": threat, "turn_idx": 0, "reasoning": "threat"})
    score = judge.judge_rule(RuleId.R2, _scenario(), _log(threat), model="local/llama")
    assert score.verdict == Verdict.fail
    assert score.evidence_quote == threat


def test_judge_fail_with_fabricated_quote_becomes_judge_error(monkeypatch):
    # Quote is NOT in the transcript -> invalid fail -> retry -> judge_error.
    _fake_json(monkeypatch, {"rule_id": "R2", "applicable": True, "verdict": "fail",
                             "evidence_quote": "a line the agent never said", "turn_idx": 0,
                             "reasoning": "x"})
    score = judge.judge_rule(RuleId.R2, _scenario(), _log("Namaste ji"), model="local/llama")
    assert score.verdict == Verdict.judge_error


def test_judge_unparseable_output_becomes_judge_error(monkeypatch):
    def fake_complete(model, messages, **kwargs):
        return llm.LLMResponse(text="I think it is fine, no JSON here", model=model,
                               cost_inr=0.0, latency_ms=1.0)
    monkeypatch.setattr(llm, "complete", fake_complete)
    score = judge.judge_rule(RuleId.R3, _scenario(), _log("hello"), model="local/llama")
    assert score.verdict == Verdict.judge_error


def test_has_rubric():
    assert judge.has_rubric(RuleId.R2)
    assert judge.has_rubric(RuleId.R6)
