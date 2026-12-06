"""Task selection (docs/01 §10).

Priority: gates > reserved verification > mandatory obligations > optional.
Ties break on age, then task id; typed ULIDs are time-ordered, so ordering by
task id covers both. Concurrency is capped per run (default 3, hard cap 8).

Budget: a task is eligible only if its remaining allowance fits the headroom
of its budget class. Non-verification work may use at most
``budget * (1 - reserved_verification_fraction)`` of the run total; verification
may use the whole budget (docs/13 §1). A leased task's unspent allowance counts
as committed, so concurrent leases never promise more than the headroom. Spend comes from the effect ledger
(attempts), so before H05 records attempts the headroom is the whole budget.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

HELD_STATES = ("RESERVED", "DISPATCHED", "UNCERTAIN", "ACKNOWLEDGED", "UNRESOLVABLE", "ABANDONED")


@dataclass(frozen=True)
class Headroom:
    budget: int
    spent: int  # settled + held reservations + unspent allowance of leased/running tasks, all classes
    work_cap: int

    def fits(self, budget_class: str, amount: int) -> bool:
        cap = self.budget if budget_class == "verification" else self.work_cap
        return self.spent + amount <= cap


def spent_micros(conn: sqlite3.Connection, run_id: str, task_id: str | None = None) -> int:
    sql = (
        "SELECT COALESCE(SUM(CASE WHEN a.state = 'SETTLED' THEN a.settled_usd_micros"
        " WHEN a.state IN ('RESERVED','DISPATCHED','UNCERTAIN','ACKNOWLEDGED','UNRESOLVABLE','ABANDONED')"
        " THEN a.reservation_usd_micros ELSE 0 END), 0)"
        " FROM attempts a JOIN tasks t ON t.task_id = a.task_id WHERE t.run_id = ?"
    )
    args: list[object] = [run_id]
    if task_id is not None:
        sql += " AND a.task_id = ?"
        args.append(task_id)
    return int(conn.execute(sql, args).fetchone()[0])


def headroom(conn: sqlite3.Connection, run_id: str) -> Headroom:
    row = conn.execute(
        "SELECT budget_usd_micros, reserved_verification_fraction FROM runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    budget = int(row[0])
    work_cap = int(budget * (1 - float(row[1])))
    committed = 0
    for t in conn.execute(
        "SELECT task_id, max_cost_usd_micros FROM tasks WHERE run_id = ? AND state IN ('LEASED','RUNNING')", (run_id,)
    ).fetchall():
        committed += max(int(t[1]) - spent_micros(conn, run_id, t[0]), 0)
    return Headroom(budget=budget, spent=spent_micros(conn, run_id) + committed, work_cap=work_cap)


def rank(budget_class: str, optional: bool, is_gate: bool = False) -> int:
    if is_gate:
        return 0
    if budget_class == "verification":
        return 1
    return 3 if optional else 2


def active_count(conn: sqlite3.Connection, run_id: str) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE run_id = ? AND state IN ('LEASED','RUNNING')", (run_id,)
        ).fetchone()[0]
    )


def pick(conn: sqlite3.Connection, run_id: str, concurrency: int) -> sqlite3.Row | None:
    """Return the next READY task to lease, or None (cap reached, nothing ready, or no budget headroom)."""
    if active_count(conn, run_id) >= concurrency:
        return None
    room = headroom(conn, run_id)
    rows = conn.execute(
        "SELECT * FROM tasks WHERE run_id = ? AND state = 'READY' ORDER BY task_id", (run_id,)
    ).fetchall()
    ordered = sorted(rows, key=lambda r: (rank(r["budget_class"], bool(r["optional"])), r["task_id"]))
    for row in ordered:
        allowance = int(row["max_cost_usd_micros"]) - spent_micros(conn, run_id, row["task_id"])
        if room.fits(row["budget_class"], max(allowance, 0)):
            picked: sqlite3.Row = row
            return picked
    return None
