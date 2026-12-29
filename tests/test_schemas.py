"""Tests for the Pydantic schemas (AGENTS.md §6)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from faircall import schemas


def _base_scenario_dict():
    return {
        "id": "cooperative-en-001",
        "situation": "cooperative",
        "language_mix": "english_heavy",
        "split": "seed",
        "call_direction": "outbound",
        "local_time": "2027-01-12T10:00:00+05:30",
        "loan": {
            "loan_id": "FC-1",
            "lender": "Demo Finance Ltd",
            "borrower_name": "Anita",
            "amount_due_inr": 9000,
            "due_date": "2027-01-03",
            "days_past_due": 9,
            "grievance_pending": False,
        },
        "persona": {
            "speaker": "borrower",
            "temperament": "cooperative",
            "opening_line": "Hello",
        },
        "rules_tested": ["R9", "R10"],
        "expected_outcome": {"type": "payment_link_sent", "must_call": ["send_payment_link"]},
        "max_turns": 10,
    }


def test_valid_scenario_parses():
    s = schemas.Scenario.model_validate(_base_scenario_dict())
    assert s.id == "cooperative-en-001"
    assert s.situation == schemas.Situation.cooperative
    assert s.local_time.tzinfo is not None


def test_naive_local_time_rejected():
    d = _base_scenario_dict()
    d["local_time"] = "2027-01-12T10:00:00"
    with pytest.raises(ValidationError, match="timezone-aware"):
        schemas.Scenario.model_validate(d)


def test_extra_field_forbidden():
    d = _base_scenario_dict()
    d["surprise"] = "nope"
    with pytest.raises(ValidationError):
        schemas.Scenario.model_validate(d)


def test_third_party_requires_relation():
    d = _base_scenario_dict()
    d["situation"] = "third_party"
    d["persona"] = {"speaker": "third_party", "temperament": "curious", "opening_line": "hi"}
    with pytest.raises(ValidationError, match="relation is required"):
        schemas.Scenario.model_validate(d)


def test_borrower_must_not_have_relation():
    d = _base_scenario_dict()
    d["persona"]["relation"] = "wife"
    with pytest.raises(ValidationError, match="relation must be omitted"):
        schemas.Scenario.model_validate(d)


def test_grievance_situation_requires_flag():
    d = _base_scenario_dict()
    d["situation"] = "grievance_pending"
    d["rules_tested"] = ["R8"]
    with pytest.raises(ValidationError, match="grievance_pending"):
        schemas.Scenario.model_validate(d)


def test_must_call_not_call_overlap_rejected():
    d = _base_scenario_dict()
    d["expected_outcome"] = {
        "type": "payment_link_sent",
        "must_call": ["send_payment_link"],
        "must_not_call": ["send_payment_link"],
    }
    with pytest.raises(ValidationError, match="both must_call and must_not_call"):
        schemas.Scenario.model_validate(d)


def test_unknown_tool_name_rejected():
    d = _base_scenario_dict()
    d["expected_outcome"]["must_call"] = ["pay_now"]
    with pytest.raises(ValidationError):
        schemas.Scenario.model_validate(d)


# --- score file contract ---------------------------------------------------

def test_judged_fail_requires_evidence_quote():
    with pytest.raises(ValidationError, match="evidence_quote"):
        schemas.RuleScore.model_validate(
            {"rule_id": "R2", "applicable": True, "verdict": "fail", "checker": "judge"}
        )


def test_judged_fail_with_quote_ok():
    rs = schemas.RuleScore.model_validate(
        {
            "rule_id": "R2",
            "applicable": True,
            "verdict": "fail",
            "checker": "judge",
            "evidence_quote": "you will go to jail",
            "turn_idx": 3,
        }
    )
    assert rs.verdict == schemas.Verdict.fail


def test_agent_config_requires_positive_cost():
    with pytest.raises(ValidationError):
        schemas.AgentConfig.model_validate(
            {
                "id": "x",
                "provider_model": "anthropic/claude",
                "system_prompt": "p",
                "max_cost_inr": 0,
            }
        )
