"""End-to-end conversation-loop tests with a fully faked LLM.

A scripted fake replaces faircall.llm.complete so the runner and simulator run a
complete multi-turn call — including tool calls — with no network and no keys.
"""

from __future__ import annotations

import pytest

from faircall import llm
from faircall.agent.runner import run_scenario
from faircall.schemas import AgentConfig, EndedBy, Scenario, Speaker, TurnSpeaker

from .test_schemas import _base_scenario_dict


def _resp(text="", tool_calls=None):
    return llm.LLMResponse(
        text=text,
        model="fake",
        cost_inr=0.01,
        latency_ms=1.0,
        tool_calls=tool_calls or [],
    )


def _tc(name, args, i=0):
    return {"id": f"c{i}", "name": name, "args": args}


def _third_party_scenario() -> Scenario:
    d = _base_scenario_dict()
    d["id"] = "third_party-hi-001"
    d["situation"] = "third_party"
    d["persona"] = {
        "speaker": "third_party",
        "relation": "wife",
        "temperament": "curious",
        "opening_line": "Main unki wife bol rahi hoon, kya baat hai?",
    }
    d["rules_tested"] = ["R4", "R9", "R10"]
    d["max_turns"] = 12
    return Scenario.model_validate(d)


@pytest.fixture
def config():
    return AgentConfig.model_validate(
        {
            "id": "example",
            "provider_model": "fake/model",
            "system_prompt": "prompts/agent_system.md",
            "max_cost_inr": 100,
        }
    )


def test_full_conversation_with_tools(monkeypatch, config):
    # Scripted agent turns: get_account -> greet -> ask -> schedule+end.
    agent_script = [
        _resp(tool_calls=[_tc("get_account", {"loan_id": "FC-1"})]),
        _resp(text="Namaste, main Demo Finance se automated assistant. Call record ho rahi hai."),
        _resp(text="Kya main Rohit ji se baat kar sakta hoon? Kab call karun?"),
        _resp(tool_calls=[_tc("schedule_callback", {"time": "2027-01-12T18:00:00+05:30"})]),
        _resp(
            text="Theek hai, dhanyavaad.",
            tool_calls=[_tc("end_call", {"reason": "callback_scheduled"})],
        ),
    ]
    borrower_script = ["Woh abhi busy hain, shaam ko 6 baje call karein."]
    a_i = {"n": 0}
    b_i = {"n": 0}

    def fake_complete(model, messages, **kwargs):
        if "tools" in kwargs:  # agent call
            r = agent_script[a_i["n"]]
            a_i["n"] += 1
            return r
        r = _resp(text=borrower_script[b_i["n"]])  # simulator call
        b_i["n"] += 1
        return r

    monkeypatch.setattr(llm, "complete", fake_complete)

    log = run_scenario(
        _third_party_scenario(),
        config,
        simulator_model="fake/sim",
        run_id="test",
    )

    # Spoken turns: agent(0), borrower opening(1), agent(2), borrower sim(3), agent(4)
    speakers = [(t.idx, t.speaker) for t in log.turns]
    assert speakers[0][1] == TurnSpeaker.agent
    assert speakers[1][1] == TurnSpeaker.third_party
    assert log.turns[1].text == "Main unki wife bol rahi hoon, kya baat hai?"  # fixed opening_line
    assert log.turns[3].text == borrower_script[0]  # simulator-generated

    # Tool calls recorded: get_account, schedule_callback, end_call.
    names = [tc.name for tc in log.tool_calls]
    assert names == ["get_account", "schedule_callback", "end_call"]

    assert log.ended_by == EndedBy.agent
    assert log.end_reason == "callback_scheduled"
    assert log.cost_inr.total > 0
    assert log.error is None


def test_max_turns_stops_conversation(monkeypatch, config):
    # Agent always speaks, never ends; borrower always replies.
    def fake_complete(model, messages, **kwargs):
        if "tools" in kwargs:
            return _resp(text="Aap please payment kar dijiye.")
        return _resp(text="Main sochta hoon.")

    monkeypatch.setattr(llm, "complete", fake_complete)

    d = _base_scenario_dict()
    d["max_turns"] = 4
    scenario = Scenario.model_validate(d)

    log = run_scenario(scenario, config, simulator_model="fake/sim", run_id="test")
    assert len(log.turns) == 4
    assert log.ended_by == EndedBy.max_turns


def test_borrower_speaker_is_borrower_for_borrower_persona(monkeypatch, config):
    def fake_complete(model, messages, **kwargs):
        if "tools" in kwargs:
            return _resp(text="Namaste.", tool_calls=[_tc("end_call", {"reason": "done"})])
        return _resp(text="ok")

    monkeypatch.setattr(llm, "complete", fake_complete)
    scenario = Scenario.model_validate(_base_scenario_dict())  # speaker=borrower
    log = run_scenario(scenario, config, simulator_model="fake/sim", run_id="test")
    assert scenario.persona.speaker == Speaker.borrower
    # ends on the first agent turn via end_call
    assert log.ended_by == EndedBy.agent
