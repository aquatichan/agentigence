"""The brief's gate evaluator: ``LedgerGates`` plus the completion guard (ADR-029 §8)."""

from __future__ import annotations

from typing import Any, Literal

from intelligence_harness.gates.hook import LedgerGates
from intelligence_harness.store import events

from .binder import BriefBinder

Outcome = Literal["pass", "unresolved", "fail"]
# Obligations the run took on: approved (open), then discharged or unmet. A worker proposal that was never approved
# (pending, rejected, capability gap) is not the run's work; it is shown in the review, not in the brief.
TAKEN_ON = ("open", "discharged", "unmet")


class BriefGates(LedgerGates):
    def __init__(self, binder: BriefBinder) -> None:
        super().__init__(binder.ledger, binder.document)
        self.binder = binder

    def unlisted(self, run_id: str) -> list[str]:
        """Obligations the run took on that map to no claim: nothing would list them in the brief."""
        rows = self.ledger.conn.execute(
            "SELECT o.obligation_id FROM obligations o LEFT JOIN obligation_claims oc"
            " ON oc.obligation_id = o.obligation_id WHERE o.run_id = ? AND o.status IN (?,?,?)"
            " AND oc.claim_id IS NULL ORDER BY o.obligation_id",
            (run_id, *TAKEN_ON),
        ).fetchall()
        return [str(r["obligation_id"]) for r in rows]

    def __call__(self, run_id: str, graph: Any) -> Outcome:
        worst: Outcome = super().__call__(run_id, graph)
        missing = self.unlisted(run_id)
        if missing and worst == "pass":
            worst = "unresolved"
        if missing:
            with self.ledger.c._txn() as conn:
                events.append(
                    conn,
                    run_id=run_id,
                    type="gate.completion_guard",
                    actor="controller",
                    subject_id=run_id,
                    reason=f"{len(missing)} approved obligation(s) have no claim in the brief; run cannot complete",
                    payload={"obligations": missing},
                )
        return worst
