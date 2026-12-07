"""The brief's gate evaluator: ``LedgerGates`` plus the completion guard (ADR-029 §8)."""

from __future__ import annotations

import json
from typing import Any, Literal

from intelligence_harness.gates.hook import LedgerGates
from intelligence_harness.store import events

from .binder import BriefBinder

Outcome = Literal["pass", "unresolved", "fail"]
# Obligations the brief must list: those the run took on (approved: open, then discharged or unmet), and capability
# gaps, which docs/06 §4 puts under "Not checked". Pending proposals hold the run until reviewed (ADR-029 am. 6).
TAKEN_ON = ("open", "discharged", "unmet", "capability_gap")


class BriefGates(LedgerGates):
    def __init__(self, binder: BriefBinder) -> None:
        super().__init__(binder.ledger, binder.document)
        self.binder = binder

    def unlisted(self, run_id: str) -> list[str]:
        """Obligations with no claim that the rendered brief does not list (B1, M5): approved ones, and capability
        gaps. Pending and rejected proposals are also listed by the renderer, but cannot make the run complete."""
        doc = self.binder.document(run_id) or {}
        listed = {str(o.get("obligation_id")) for o in doc.get("obligations_not_from_draft") or []}
        return [o for o in self._unmapped(run_id) if o not in listed]

    def _unmapped(self, run_id: str) -> list[str]:
        """Obligations the run took on that map to no claim: nothing would list them in the brief."""
        rows = self.ledger.conn.execute(
            "SELECT o.obligation_id FROM obligations o LEFT JOIN obligation_claims oc"
            " ON oc.obligation_id = o.obligation_id WHERE o.run_id = ? AND o.status IN (?,?,?,?)"
            " AND oc.claim_id IS NULL ORDER BY o.obligation_id",
            (run_id, *TAKEN_ON),
        ).fetchall()
        return [str(r["obligation_id"]) for r in rows]

    def _last_guard(self, run_id: str) -> list[str] | None:
        row = self.ledger.conn.execute(
            "SELECT payload_json FROM events WHERE run_id = ? AND type = 'gate.completion_guard'"
            " ORDER BY seq DESC LIMIT 1",
            (run_id,),
        ).fetchone()
        return list(json.loads(row["payload_json"]).get("obligations") or []) if row else None

    def __call__(self, run_id: str, graph: Any) -> Outcome:
        worst: Outcome = super().__call__(run_id, graph)
        missing = self.unlisted(run_id)
        if missing and worst == "pass":
            worst = "unresolved"
        if missing and self._last_guard(run_id) != missing:
            # Recorded once per distinct finding, not on every evaluation (review minor 12): ``ih brief`` and the
            # export decision call this gate too.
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
