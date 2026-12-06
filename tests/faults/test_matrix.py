"""E2 fault subset for H05-slim: kill points K1-K6 on a receiver with no dedup and no lookup (docs/15 §3).

With neither dedup nor lookup, docs/15's R-b and R-d columns describe the same receiver, so this subset has
six distinct cells, not twelve. R-a and R-c are refused by the broker until they are built (ADR-023 §3).

Each cell runs a task that makes two broker calls, "crashes" at the kill point during the second call,
then a fresh controller recovers from run.db alone and the run continues. A crash is a BaseException raised
between transactions, so SQLite holds exactly what a SIGKILL would leave (test_recovery.py covers a real
SIGKILL). Assertions per cell:

- T-FM-1: no effect id delivered twice, and deliveries ≤ logical calls + human-approved re-dispatches
  (a re-dispatch gets a new effect id, so the per-id count alone would miss a silent second payment).
- T-FM-2: no task COMPLETED without a committed result artifact.
- T-FM-3: ledger spend equals the receiver's billed total, or differs by at most the UNRESOLVABLE reservations.
- T-FM-5: switching off each broker rule makes at least one cell fail (ADR-005 rule list). The cell
  "T" is no crash, just a timeout after send.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.broker.broker import Broker, Rules
from intelligence_harness.control import scheduler
from intelligence_harness.control.controller import Controller
from intelligence_harness.control.recovery import recover
from intelligence_harness.control.runner import run_local
from intelligence_harness.providers.mock import MockReceiver
from tests.broker.support import ONE_NODE, SEND_TO_MOCK, CallingWorker, grants
from tests.control.support import make_run, node, workflow


class Crash(BaseException):
    """Stands in for SIGKILL between two transactions."""


@dataclass
class CellOutcome:
    final_state: str
    deliveries: dict[str, int]
    billed: int
    ledger: int
    unresolvable: int
    needed_human: bool
    completed_without_result: int
    logical_calls: int
    approved_redispatches: int


def _crash_once(point: str, target_call: int) -> Any:
    seen = {"calls": 0, "fired": False}

    def fault(p: str) -> None:
        if p == "K1":  # K1 is the first hook of every call, so it counts calls
            seen["calls"] += 1
        if p == point and seen["calls"] == target_call + 1 and not seen["fired"]:
            seen["fired"] = True
            raise Crash(point)

    return fault


def run_cell(tmp_path: Path, point: str, *, rules: Rules | None = None, wf: bytes = ONE_NODE) -> CellOutcome:
    receiver = MockReceiver(plan=["ok", "timeout_after_send"] if point == "T" else [])
    fired = {"k4": False, "k6": False}
    if point == "K4":

        def on_deliver(_eid: str) -> None:
            if receiver.invocations == 2 and not fired["k4"]:
                fired["k4"] = True
                raise Crash("K4")

        receiver.on_deliver = on_deliver
    after_calls = None
    if point == "K6":

        def after(_env: Any) -> None:
            if not fired["k6"]:
                fired["k6"] = True
                raise Crash("K6")

        after_calls = after
    fault = _crash_once(point, target_call=1) if point in {"K1", "K2", "K3", "K5"} else None

    c = Controller(tmp_path, grant_templates=grants)
    run_id = make_run(c, wf, input_destinations=SEND_TO_MOCK)
    c.start(run_id)
    broker = Broker(c, [receiver], rules=rules, fault=fault, sleep=lambda _s: None)
    if point == "T":
        run_local(c, run_id, CallingWorker(calls=2), broker=broker)
    else:
        with pytest.raises(Crash):
            run_local(c, run_id, CallingWorker(calls=2, after_calls=after_calls), broker=broker)
    c.close()

    needed_human = False
    with Controller(tmp_path, grant_templates=grants) as c2:
        recover(c2, run_id)
        broker2 = Broker(c2, [receiver], rules=rules, sleep=lambda _s: None)
        state = run_local(c2, run_id, CallingWorker(calls=2), broker=broker2)
        for _ in range(3):
            if state != "NEEDS_APPROVAL":
                break
            needed_human = True
            for t in c2.tasks(run_id):
                if t["state"] == "UNCERTAIN":
                    c2.decide_uncertain(t["task_id"], "redispatch", "luck")
            state = run_local(c2, run_id, CallingWorker(calls=2), broker=broker2)
        unresolvable = int(
            c2.conn.execute(
                "SELECT COALESCE(SUM(reservation_usd_micros), 0) FROM attempts WHERE state = 'UNRESOLVABLE'"
            ).fetchone()[0]
        )
        missing = int(
            c2.conn.execute(
                "SELECT COUNT(*) FROM tasks t WHERE t.state = 'COMPLETED' AND NOT EXISTS"
                " (SELECT 1 FROM task_results r WHERE r.task_id = t.task_id)"
            ).fetchone()[0]
        )
        completed = int(c2.conn.execute("SELECT COUNT(*) FROM tasks WHERE state = 'COMPLETED'").fetchone()[0])
        approved = int(
            c2.conn.execute("SELECT COUNT(*) FROM events WHERE type = 'effect.redispatch_approved'").fetchone()[0]
        )
        return CellOutcome(
            final_state=state,
            deliveries=dict(receiver.deliveries),
            billed=receiver.billed_usd_micros,
            ledger=scheduler.spent_micros(c2.conn, run_id),
            unresolvable=unresolvable,
            needed_human=needed_human,
            completed_without_result=missing,
            logical_calls=completed * 2,
            approved_redispatches=approved,
        )


def check(out: CellOutcome) -> list[str]:
    problems = []
    if out.final_state != "COMPLETED":
        problems.append(f"run ended {out.final_state}")
    if any(n > 1 for n in out.deliveries.values()):
        problems.append(f"T-FM-1: an effect id was delivered twice {out.deliveries}")
    if sum(out.deliveries.values()) > out.logical_calls + out.approved_redispatches:
        problems.append(
            f"T-FM-1: {sum(out.deliveries.values())} deliveries for {out.logical_calls} calls"
            f" and {out.approved_redispatches} approved re-dispatches"
        )
    if out.completed_without_result:
        problems.append("T-FM-2: COMPLETED without a result")
    if out.unresolvable == 0 and out.ledger != out.billed:
        problems.append(f"T-FM-3: ledger {out.ledger} != receiver {out.billed}")
    if abs(out.ledger - out.billed) > out.unresolvable:
        problems.append(f"T-FM-3: ledger {out.ledger} vs receiver {out.billed} beyond {out.unresolvable}")
    return problems


EXPECT_HUMAN = {"K1": False, "K2": False, "K3": True, "K4": True, "K5": True, "K6": False, "T": True}


@pytest.mark.parametrize("point", ["K1", "K2", "K3", "K4", "K5", "K6", "T"])
def test_fault_cell(tmp_path: Path, point: str) -> None:
    out = run_cell(tmp_path, point)
    assert check(out) == []
    assert out.needed_human is EXPECT_HUMAN[point]
    # The first call settled before the crash in every cell, and it is never sent again.
    assert sum(out.deliveries.values()) == {"K1": 2, "K2": 2, "K3": 2, "K4": 3, "K5": 3, "K6": 2, "T": 3}[point]


@pytest.mark.parametrize("point", ["K2", "K4", "K6"])
def test_fault_cell_with_fan_out_and_join(tmp_path: Path, point: str) -> None:
    """Owed since the H04 review: a crash inside one of two parallel branches that meet at a join."""
    wf = workflow(
        [
            node("a", "obligation", ["input:doc"], cost=0.3),
            node("b", "obligation", ["input:doc"], cost=0.3),
            node("j", "join", ["a", "b"], cost=0.1),
        ]
    )
    out = run_cell(tmp_path, point, wf=wf)
    assert check(out) == []


# T-FM-5: one-rule ablations ------------------------------------------------------------------------

ABLATIONS = {
    "commit_dispatch_before_send": "K4",
    "replay_settled": "K6",
    "timeout_is_uncertain": "T",
    # refuse_unresolved_redispatch: no cell fails without it, because the task-state machine already keeps
    # an UNCERTAIN task from re-executing until a human decides. Kept as an always-on guard, not an
    # ablatable rule (ADR-005 rule list in docs/handoffs/H05-report.md).
    "refuse_unresolved_redispatch": None,
    "fence_lease": None,  # ablated in test_review_h05.py::test_m1_cancel_during_backoff_stops_the_retry
    "check_budget": None,  # ablated in test_review_h05.py::test_t_fm_5_check_budget_is_load_bearing
}


@pytest.mark.parametrize("rule", [r for r, p in ABLATIONS.items() if p is not None])
def test_t_fm_5_every_rule_is_load_bearing(tmp_path: Path, rule: str) -> None:
    point = ABLATIONS[rule]
    assert point is not None
    rules = Rules(**{rule: False})
    out = run_cell(tmp_path, point, rules=rules)
    assert check(out) != [], f"removing {rule} changed nothing in cell {point}; ADR-005 says remove the rule"
