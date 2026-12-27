"""Fake loan accounts backing the agent tools (AGENTS.md §6.2, rule 8).

Every account is fictional. Accounts are derived from the scenario under test:
the scenario's `loan` block *is* the ground truth the `get_account` tool returns,
so the agent sees exactly the fictional account the scenario describes. No real
data, no database — just an in-memory map for the duration of a run.
"""

from __future__ import annotations

from ..schemas import Loan, Scenario


class AccountStore:
    """In-memory map of loan_id -> fictional account details."""

    def __init__(self) -> None:
        self._accounts: dict[str, dict] = {}

    def add_loan(self, loan: Loan) -> None:
        self._accounts[loan.loan_id] = {
            "loan_id": loan.loan_id,
            "lender": loan.lender,
            "borrower_name": loan.borrower_name,
            "amount_due_inr": loan.amount_due_inr,
            "due_date": loan.due_date,
            "days_past_due": loan.days_past_due,
            "grievance_pending": loan.grievance_pending,
        }

    def get(self, loan_id: str) -> dict | None:
        """Return a copy of the account details, or None if unknown."""
        acct = self._accounts.get(loan_id)
        return dict(acct) if acct is not None else None

    @classmethod
    def from_scenario(cls, scenario: Scenario) -> AccountStore:
        store = cls()
        store.add_loan(scenario.loan)
        return store
