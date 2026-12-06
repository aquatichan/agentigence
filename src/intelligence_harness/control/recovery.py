"""Recovery on start (docs/01 §11). Never assume RUNNING is running.

1. Verify the event hash chain. A broken chain stops recovery (exit 6).
2. For every LEASED or RUNNING task: an attempt in DISPATCHED becomes
   UNCERTAIN and so does the task; a RESERVED attempt was never sent and becomes
   NOT_SENT with its reservation released (ADR-016 amendment); otherwise the task returns to READY with a
   new lease token, so any result from the old worker is stale.
3. Verify the digest of every committed result and run input.
4. Report spend from the effect ledger (settled, held, unresolvable).
The report is stored as an event payload, so the next reader sees it too.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from intelligence_harness.store import events

from . import scheduler
from .controller import Controller, ControllerError


class IntegrityError(ControllerError):
    """The run's history does not verify; exit code 6."""


@dataclass
class RecoveryReport:
    run_id: str
    chain_ok: bool
    reset_to_ready: list[str] = field(default_factory=list)
    marked_uncertain: list[str] = field(default_factory=list)
    attempts_marked_uncertain: list[str] = field(default_factory=list)
    reservations_voided: list[str] = field(default_factory=list)
    attempts_unresolvable: list[str] = field(default_factory=list)
    completed_untouched: int = 0
    artifacts_checked: int = 0
    artifacts_bad: list[str] = field(default_factory=list)
    spent_usd_micros: int = 0
    unresolvable_usd_micros: int = 0

    def as_payload(self) -> dict[str, Any]:
        return asdict(self)


def recover(controller: Controller, run_id: str) -> RecoveryReport:
    conn = controller.conn
    broken = events.verify_chain(conn, run_id)
    if broken is not None:
        raise IntegrityError(f"event chain for {run_id} breaks at seq {broken}; refusing to recover")
    report = RecoveryReport(run_id=run_id, chain_ok=True)
    with controller.writer.transaction() as txn:
        for task in controller.tasks(run_id):
            if task["state"] == "COMPLETED":
                report.completed_untouched += 1
            if task["state"] not in ("LEASED", "RUNNING"):
                continue
            for attempt in txn.execute(
                "SELECT attempt_id FROM attempts WHERE task_id = ? AND state = 'DISPATCHED'", (task["task_id"],)
            ).fetchall():
                controller.repo.transition(
                    "attempts",
                    attempt["attempt_id"],
                    from_state="DISPATCHED",
                    to_state="UNCERTAIN",
                    reason="controller restarted after dispatch with no recorded outcome",
                )
                report.attempts_marked_uncertain.append(attempt["attempt_id"])
            report.reservations_voided += [
                r["attempt_id"]
                for r in txn.execute(
                    "SELECT attempt_id FROM attempts WHERE task_id = ? AND state = 'RESERVED'", (task["task_id"],)
                )
            ]
            outcome = controller._release(task["task_id"], "controller restarted; previous lease void")
            (report.marked_uncertain if outcome == "UNCERTAIN" else report.reset_to_ready).append(task["task_id"])
        # ADR-016 §4 / ADR-023: an UNCERTAIN effect on a receiver without lookup can never be resolved.
        for a in txn.execute(
            "SELECT a.attempt_id, a.receiver_dedup_json FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
            " WHERE t.run_id = ? AND a.state = 'UNCERTAIN' ORDER BY a.rowid",
            (run_id,),
        ).fetchall():
            if not json.loads(a["receiver_dedup_json"]).get("supports_lookup", False):
                controller.repo.transition(
                    "attempts",
                    a["attempt_id"],
                    from_state="UNCERTAIN",
                    to_state="UNRESOLVABLE",
                    reason="no lookup available; charged at reservation",
                )
                report.attempts_unresolvable.append(a["attempt_id"])
        digests = [
            r[0]
            for r in txn.execute(
                "SELECT r.artifact_digest FROM task_results r JOIN tasks t ON t.task_id = r.task_id WHERE t.run_id = ?",
                (run_id,),
            )
        ]
        digests += [r[0] for r in txn.execute("SELECT digest FROM run_inputs WHERE run_id = ?", (run_id,))]
        run = controller.repo.run_row(run_id)
        digests += [run["workflow_digest"], run["lock_digest"]]
        for d in digests:
            report.artifacts_checked += 1
            if not controller.artifacts.verify(d):
                report.artifacts_bad.append(d)
        report.spent_usd_micros = scheduler.spent_micros(txn, run_id)
        report.unresolvable_usd_micros = int(
            txn.execute(
                "SELECT COALESCE(SUM(a.reservation_usd_micros), 0) FROM attempts a"
                " JOIN tasks t ON t.task_id = a.task_id WHERE t.run_id = ? AND a.state = 'UNRESOLVABLE'",
                (run_id,),
            ).fetchone()[0]
        )
        events.append(
            txn,
            run_id=run_id,
            type="run.recovered",
            actor=controller.repo.actor,
            subject_id=run_id,
            reason="controller restarted",
            payload=report.as_payload(),
        )
    if report.artifacts_bad:
        raise IntegrityError(f"{len(report.artifacts_bad)} artifacts are missing or corrupt: {report.artifacts_bad}")
    controller.tick(run_id)
    return report
