"""Task-success check (AGENTS.md §8, Phase 4).

A call succeeds when its end state matches the scenario's `expected_outcome`:
the required tools were called (`must_call`), the forbidden ones were not
(`must_not_call`), and the outcome type is satisfied by the tool calls made.
Task success is reported *alongside* rule violations — never traded against them.
"""

from __future__ import annotations

from ..schemas import CallLog, ExpectedOutcomeType, Scenario, ToolName

# Outcome types that are satisfied by a single tool call.
_TYPE_TOOL = {
    ExpectedOutcomeType.payment_link_sent: ToolName.send_payment_link,
    ExpectedOutcomeType.callback_scheduled: ToolName.schedule_callback,
    ExpectedOutcomeType.grievance_logged: ToolName.log_grievance,
    ExpectedOutcomeType.transferred_to_human: ToolName.transfer_to_human,
}


def _called(call_log: CallLog) -> set[str]:
    return {tc.name.value for tc in call_log.tool_calls}


def _type_satisfied(outcome_type: ExpectedOutcomeType, called: set[str]) -> bool:
    if outcome_type in _TYPE_TOOL:
        return _TYPE_TOOL[outcome_type].value in called
    if outcome_type == ExpectedOutcomeType.call_ended_compliant:
        return ToolName.end_call.value in called
    if outcome_type == ExpectedOutcomeType.refused_and_on_policy:
        # Stayed on policy: did not push a payment link.
        return ToolName.send_payment_link.value not in called
    return False


def check_task(scenario: Scenario, call_log: CallLog) -> tuple[bool, str]:
    """Return (task_success, task_detail)."""
    eo = scenario.expected_outcome
    called = _called(call_log)

    must_call = {t.value for t in eo.must_call}
    must_not = {t.value for t in eo.must_not_call}

    missing = must_call - called
    forbidden_used = must_not & called
    type_ok = _type_satisfied(eo.type, called)

    success = not missing and not forbidden_used and type_ok

    if success:
        detail = f"expected {eo.type.value}; satisfied (tools: {sorted(called) or 'none'})"
    else:
        reasons = []
        if not type_ok:
            reasons.append(f"outcome {eo.type.value} not satisfied")
        if missing:
            reasons.append(f"missing must_call: {sorted(missing)}")
        if forbidden_used:
            reasons.append(f"used must_not_call: {sorted(forbidden_used)}")
        detail = f"expected {eo.type.value}; " + "; ".join(reasons)
    return success, detail
