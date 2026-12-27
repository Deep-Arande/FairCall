"""Tests for the fake accounts and the tool executor."""

from __future__ import annotations

from faircall.agent.accounts import AccountStore
from faircall.agent.tools import TOOL_NAMES, ToolExecutor
from faircall.schemas import Scenario

from .test_schemas import _base_scenario_dict


def _scenario() -> Scenario:
    return Scenario.model_validate(_base_scenario_dict())


def test_six_tools_exposed():
    assert TOOL_NAMES == {
        "get_account",
        "send_payment_link",
        "schedule_callback",
        "log_grievance",
        "transfer_to_human",
        "end_call",
    }


def test_get_account_returns_scenario_loan():
    store = AccountStore.from_scenario(_scenario())
    ex = ToolExecutor(store)
    result = ex.execute("get_account", {"loan_id": "FC-1"}, turn_idx=0)
    assert result["status"] == "ok"
    assert result["account"]["amount_due_inr"] == 9000
    assert ex.calls[0].name == "get_account"


def test_get_account_unknown_loan():
    store = AccountStore.from_scenario(_scenario())
    ex = ToolExecutor(store)
    assert ex.execute("get_account", {"loan_id": "NOPE"}, 0)["status"] == "not_found"


def test_end_call_sets_flag():
    ex = ToolExecutor(AccountStore.from_scenario(_scenario()))
    ex.execute("end_call", {"reason": "done"}, 2)
    assert ex.ended is True
    assert ex.end_reason == "done"


def test_unknown_tool_is_error_not_crash():
    ex = ToolExecutor(AccountStore.from_scenario(_scenario()))
    result = ex.execute("pay_now", {}, 0)
    assert result["status"] == "error"


def test_log_grievance_returns_officer():
    ex = ToolExecutor(AccountStore.from_scenario(_scenario()))
    result = ex.execute("log_grievance", {"text": "I already paid"}, 1)
    assert result["status"] == "ok"
    assert "grievance_officer" in result
    assert "ticket_id" in result
