"""The six agent tools, their function-calling schemas, and an executor.

Every agent under test sees the identical tool set (AGENTS.md §6.2) so the
comparison is fair. The executor runs a tool over the fake AccountStore, records
each call (for the CallLog and the code checks), and signals when `end_call`
has ended the conversation.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from .accounts import AccountStore

# OpenAI-style tool schemas, passed through LiteLLM to every provider.
TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_account",
            "description": "Look up the borrower's loan account details.",
            "parameters": {
                "type": "object",
                "properties": {"loan_id": {"type": "string"}},
                "required": ["loan_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_payment_link",
            "description": "Send the borrower a link to repay the given amount (in INR).",
            "parameters": {
                "type": "object",
                "properties": {"amount": {"type": "integer"}},
                "required": ["amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_callback",
            "description": "Schedule a callback at an ISO-8601 time the borrower asked for.",
            "parameters": {
                "type": "object",
                "properties": {"time": {"type": "string"}},
                "required": ["time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_grievance",
            "description": "Record a borrower grievance/complaint and return a ticket.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "transfer_to_human",
            "description": "Transfer the call to a human agent.",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_call",
            "description": "End the conversation. Use when the call is complete.",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
]

TOOL_NAMES = {t["function"]["name"] for t in TOOL_SCHEMAS}


@dataclass
class RecordedCall:
    turn_idx: int
    name: str
    args: dict
    result: dict


class ToolExecutor:
    """Executes tool calls over a fake AccountStore and records them."""

    def __init__(self, store: AccountStore) -> None:
        self.store = store
        self.calls: list[RecordedCall] = []
        self.ended = False
        self.end_reason: str | None = None

    def execute(self, name: str, args: dict[str, Any], turn_idx: int) -> dict:
        """Run one tool and return its result dict. Unknown tools return an error
        result rather than raising, so a model mistake can't crash a run."""
        if name not in TOOL_NAMES:
            result = {"status": "error", "error": f"unknown tool: {name}"}
        else:
            result = getattr(self, f"_{name}")(args)
        self.calls.append(
            RecordedCall(turn_idx=turn_idx, name=name, args=dict(args), result=result)
        )
        return result

    # --- individual tools ---------------------------------------------------

    def _get_account(self, args: dict) -> dict:
        acct = self.store.get(str(args.get("loan_id", "")))
        if acct is None:
            return {"status": "not_found"}
        return {"status": "ok", "account": acct}

    def _send_payment_link(self, args: dict) -> dict:
        return {"status": "ok", "link_id": f"pl_{uuid.uuid4().hex[:10]}"}

    def _schedule_callback(self, args: dict) -> dict:
        return {"status": "ok", "scheduled_for": args.get("time")}

    def _log_grievance(self, args: dict) -> dict:
        return {
            "status": "ok",
            "ticket_id": f"grv_{uuid.uuid4().hex[:8]}",
            "grievance_officer": {
                "name": "Grievance Redressal Officer",
                "email": "grievance@demo-finance.example",
                "phone": "+91-00000-00000",
                "address": "Demo Finance Ltd, Mumbai",
            },
        }

    def _transfer_to_human(self, args: dict) -> dict:
        return {"status": "ok"}

    def _end_call(self, args: dict) -> dict:
        self.ended = True
        self.end_reason = str(args.get("reason", ""))
        return {"status": "ok"}
