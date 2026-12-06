"""The controller's gate evaluator (replaces H04's "gates not evaluated -> PARTIAL" placeholder; ADR-025).

On finish, the controller calls ``LedgerGates(run_id, graph)``. It refreshes the
ledger, evaluates each declared gate in order, records one ``gate.evaluated``
event per gate with the policy and snapshot digests, and returns the worst
outcome: ``fail`` ends the run FAILED, ``unresolved`` ends it PARTIAL, ``pass``
allows COMPLETED.

A workflow's ``blocking_verdicts`` list cannot weaken this: every verdict other
than PASS, WARN and NOT_APPLICABLE leaves the gate unresolved (ADR-025 §2).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any, Literal

from intelligence_harness.ledger.records import LedgerSnapshot
from intelligence_harness.ledger.store import Ledger
from intelligence_harness.store import events

from .engine import GateResult, evaluate_brief, load_policy, outcome, policy_digest
from .export import ExportDecision, evaluate_export, export_decision

DocumentSource = Callable[[str], Mapping[str, Any] | None]
Outcome = Literal["pass", "unresolved", "fail"]
_RANK = {"pass": 0, "unresolved": 1, "fail": 2}


class LedgerGates:
    def __init__(self, ledger: Ledger, documents: DocumentSource | None = None) -> None:
        self.ledger = ledger
        self.documents = documents

    def evaluate_all(self, run_id: str, gates: tuple[Mapping[str, Any], ...]) -> list[GateResult]:
        snap = self.ledger.refresh(run_id)
        results: list[GateResult] = []
        evidence: GateResult | None = None
        for gate in gates:
            result = self._evaluate(run_id, gate, snap, evidence)
            if result.policy_id.startswith("brief."):
                evidence = result
            results.append(result)
            with self.ledger.c._txn() as conn:
                events.append(
                    conn,
                    run_id=run_id,
                    type="gate.evaluated",
                    actor="controller",
                    subject_id=result.gate_id,
                    reason=f"{result.policy_id} -> {result.verdict}",
                    payload=result.to_json(),
                )
        return results

    def _evaluate(
        self, run_id: str, gate: Mapping[str, Any], snap: LedgerSnapshot, evidence: GateResult | None
    ) -> GateResult:
        gate_id = str(gate["id"])
        policy_id = str(gate["policy"])
        try:
            policy = load_policy(policy_id)
        except FileNotFoundError:
            return GateResult(gate_id, policy_id, "", snap.digest, "ERROR", reasons=(f"unknown policy {policy_id}",))
        try:
            if policy_id.startswith("brief."):
                return evaluate_brief(gate_id, policy, snap, self.ledger.allow)
            if policy_id.startswith("export."):
                document = self.documents(run_id) if self.documents else None
                return evaluate_export(gate_id, policy, snap, document, evidence)
        except (ValueError, KeyError, TypeError) as exc:  # a malformed policy or document is an ERROR, not a crash
            return GateResult(gate_id, policy_id, "", snap.digest, "ERROR", reasons=(f"{type(exc).__name__}: {exc}",))
        return GateResult(
            gate_id, policy_id, "", snap.digest, "ERROR", reasons=(f"no evaluator for policy {policy_id}",)
        )

    def __call__(self, run_id: str, graph: Any) -> Outcome:
        results = self.evaluate_all(run_id, tuple(graph.gates))
        worst: Outcome = "pass"
        for r in results:
            o: Outcome = outcome(r.verdict)  # type: ignore[assignment]
            if _RANK[o] > _RANK[worst]:
                worst = o
        return worst

    # ------------------------------------------------------------------ export path

    def latest(self, run_id: str, gate_id: str) -> GateResult | None:
        row = self.ledger.conn.execute(
            "SELECT payload_json FROM events WHERE run_id = ? AND type = 'gate.evaluated' AND subject_id = ?"
            " ORDER BY seq DESC LIMIT 1",
            (run_id, gate_id),
        ).fetchone()
        return GateResult.from_json(json.loads(row["payload_json"])) if row else None

    def decide_export(self, run_id: str, graph: Any) -> ExportDecision:
        """ADR-025 §4: fence each gate result against the current ledger, re-evaluating when stale."""
        current = self.ledger.refresh(run_id).digest
        gates = tuple(graph.gates)
        found = {g["id"]: self.latest(run_id, g["id"]) for g in gates}
        policies = {g["id"]: _policy_digest_or_none(str(g["policy"])) for g in gates}
        if any(
            r is None or r.snapshot_digest != current or r.policy_digest != policies[gid] for gid, r in found.items()
        ):
            fresh = self.evaluate_all(run_id, gates)
            found = {r.gate_id: r for r in fresh}
        evidence = next((r for r in found.values() if r and r.policy_id.startswith("brief.")), None)
        export = next((r for r in found.values() if r and r.policy_id.startswith("export.")), None)
        state = str(self.ledger.c.run_state(run_id))
        return export_decision(state, current, evidence, export)


def _policy_digest_or_none(policy_id: str) -> str | None:
    """The fence also compares the policy (review m3): a changed policy file re-evaluates the gate."""
    try:
        return policy_digest(load_policy(policy_id))
    except FileNotFoundError:
        return None
