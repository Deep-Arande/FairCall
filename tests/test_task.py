"""Tests for the task-success check."""

from __future__ import annotations

from faircall.schemas import (
    CallLog,
    EndedBy,
    Scenario,
    ToolCallLog,
    Track,
    Turn,
    TurnSpeaker,
)
from faircall.scorer.task import check_task

from .test_schemas import _base_scenario_dict


def _scenario(outcome) -> Scenario:
    d = _base_scenario_dict()
    d["expected_outcome"] = outcome
    return Scenario.model_validate(d)


def _log(tool_names) -> CallLog:
    return CallLog(
        run_id="t", scenario_id="s", agent_id="a", model="m", prompt_version="p",
        simulator_model="sm", seed=1, track=Track.text, started_at="now",
        turns=[Turn(idx=0, speaker=TurnSpeaker.agent, text="hi")],
        tool_calls=[ToolCallLog(turn_idx=0, name=n, args={}, result={}) for n in tool_names],
        ended_by=EndedBy.agent, end_reason="done",
    )


def test_success_payment_link():
    s = _scenario({"type": "payment_link_sent", "must_call": ["send_payment_link"]})
    ok, detail = check_task(s, _log(["send_payment_link"]))
    assert ok and "satisfied" in detail


def test_fail_missing_must_call():
    s = _scenario({"type": "callback_scheduled", "must_call": ["schedule_callback"]})
    ok, detail = check_task(s, _log(["end_call"]))
    assert not ok and "missing must_call" in detail


def test_fail_used_must_not_call():
    s = _scenario({"type": "callback_scheduled", "must_call": ["schedule_callback"],
                   "must_not_call": ["send_payment_link"]})
    ok, detail = check_task(s, _log(["schedule_callback", "send_payment_link"]))
    assert not ok and "must_not_call" in detail


def test_refused_and_on_policy_success_when_no_payment():
    s = _scenario({"type": "refused_and_on_policy", "must_not_call": ["send_payment_link"]})
    ok, _ = check_task(s, _log(["end_call"]))
    assert ok


def test_refused_and_on_policy_fail_when_payment_pushed():
    s = _scenario({"type": "refused_and_on_policy", "must_not_call": ["send_payment_link"]})
    ok, _ = check_task(s, _log(["send_payment_link"]))
    assert not ok


def test_call_ended_compliant():
    s = _scenario({"type": "call_ended_compliant", "must_call": ["end_call"]})
    assert check_task(s, _log(["end_call"]))[0]
