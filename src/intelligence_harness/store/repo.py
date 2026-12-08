"""Repository layer over run.db. Only the controller calls this (single writer).

Every state change goes through :meth:`Repository.transition`, which updates the
row only if it is still in the expected state and appends exactly one event in
the same transaction (T-RUN-2). The legality of a transition is decided by the
controller's state machines (H04), not here.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Literal

from intelligence_harness.core.ids import new_id

from . import events
from .db import StoreError, Writer

RunMode = Literal["simulation", "replay", "fresh_live"]

# table -> (primary key column, event type prefix)
_STATEFUL: dict[str, tuple[str, str]] = {
    "runs": ("run_id", "run"),
    "tasks": ("task_id", "task"),
    "attempts": ("attempt_id", "attempt"),
}


# Columns a transition may set besides `state`. Identity, ownership and lease
# tokens are excluded on purpose; leases get their own operation in H04.
_EXTRA_ALLOWED: dict[str, frozenset[str]] = {
    "runs": frozenset({"policy_revision"}),
    "tasks": frozenset({"input_revision", "skip_reason", "lease_holder", "lease_expires_at"}),
    "attempts": frozenset(
        {"settled_usd_micros", "provider_request_id", "model_json", "usage_json", "response_artifact", "updated_at"}
    ),
}

# table -> SQL returning the owning run_id of one row
_OWNER_SQL: dict[str, str] = {
    "runs": "SELECT run_id FROM runs WHERE run_id = ?",
    "tasks": "SELECT run_id FROM tasks WHERE task_id = ?",
    "attempts": "SELECT t.run_id FROM attempts a JOIN tasks t ON t.task_id = a.task_id WHERE a.attempt_id = ?",
}


class StaleStateError(StoreError):
    """The row was not in the expected state (lost update or illegal caller assumption)."""


@dataclass(frozen=True)
class NewTask:
    node_id: str
    package_id: str
    package_digest: str
    context_policy: str
    max_cost_usd_micros: int
    max_wall_seconds: int
    max_attempts: int
    obligation_id: str | None = None
    state: str = "BLOCKED"
    budget_class: Literal["work", "verification"] = "work"
    optional: bool = False


class Repository:
    def __init__(self, writer: Writer, actor: str = "controller") -> None:
        self._w = writer
        self.actor = actor

    @property
    def conn(self) -> sqlite3.Connection:
        return self._w.conn

    def create_run(
        self,
        *,
        workflow_id: str,
        workflow_digest: str,
        lock_digest: str,
        mode: RunMode,
        budget_usd_micros: int,
        reserved_verification_fraction: float = 0.3,
    ) -> str:
        if budget_usd_micros <= 0:
            raise ValueError("budget must be positive")
        if not 0 <= reserved_verification_fraction < 1:
            raise ValueError("reserved_verification_fraction must be in [0, 1)")
        run_id = new_id("run")
        with self._w.transaction() as conn:
            created_at = events.utc_now()
            conn.execute(
                "INSERT INTO runs (run_id, workflow_id, workflow_digest, lock_digest, mode, state, budget_usd_micros,"
                " reserved_verification_fraction, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    run_id,
                    workflow_id,
                    workflow_digest,
                    lock_digest,
                    mode,
                    "CREATED",
                    budget_usd_micros,
                    reserved_verification_fraction,
                    created_at,
                ),
            )
            events.append(
                conn,
                run_id=run_id,
                type="run.created",
                actor=self.actor,
                subject_id=run_id,
                reason="run created",
                to_state="CREATED",
                payload={
                    "workflow_id": workflow_id,
                    "workflow_digest": workflow_digest,
                    "lock_digest": lock_digest,
                    "mode": mode,
                },
                at=created_at,
            )
        return run_id

    def add_task(self, run_id: str, task: NewTask, reason: str = "compiled from workflow") -> str:
        task_id = new_id("task")
        with self._w.transaction() as conn:
            conn.execute(
                "INSERT INTO tasks (task_id, run_id, node_id, obligation_id, state, package_id, package_digest,"
                " context_policy, max_cost_usd_micros, max_wall_seconds, max_attempts, budget_class, optional)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    task_id,
                    run_id,
                    task.node_id,
                    task.obligation_id,
                    task.state,
                    task.package_id,
                    task.package_digest,
                    task.context_policy,
                    task.max_cost_usd_micros,
                    task.max_wall_seconds,
                    task.max_attempts,
                    task.budget_class,
                    int(task.optional),
                ),
            )
            events.append(
                conn,
                run_id=run_id,
                type="task.created",
                actor=self.actor,
                subject_id=task_id,
                reason=reason,
                to_state=task.state,
                payload={"node_id": task.node_id, "obligation_id": task.obligation_id},
            )
        return task_id

    def transition(
        self,
        table: Literal["runs", "tasks", "attempts"],
        row_id: str,
        *,
        from_state: str,
        to_state: str,
        reason: str,
        payload: dict[str, Any] | None = None,
        extra_columns: dict[str, Any] | None = None,
        bump_lease: bool = False,
        expect_lease_token: int | None = None,
    ) -> events.EventRecord:
        """Atomically move one row from ``from_state`` to ``to_state`` and record one event.

        The event goes into the chain of the run that owns the row (looked up, never
        caller-supplied). ``extra_columns`` may only name columns in the table's
        allowlist, so a caller cannot change state, identity or ownership through it.
        """
        pk, prefix = _STATEFUL[table]
        extra = extra_columns or {}
        illegal = set(extra) - _EXTRA_ALLOWED[table]
        if illegal:
            raise ValueError(f"columns not settable through transition on {table}: {sorted(illegal)}")
        if (bump_lease or expect_lease_token is not None) and table != "tasks":
            raise ValueError("lease tokens exist only on tasks")
        sets = {"state": to_state, **extra}
        assignments = ", ".join(f"{col} = ?" for col in sets)
        if bump_lease:
            assignments += ", lease_token = lease_token + 1"
        where_token = "" if expect_lease_token is None else " AND lease_token = ?"
        token_args: tuple[Any, ...] = () if expect_lease_token is None else (expect_lease_token,)
        with self._w.transaction() as conn:
            owner = conn.execute(_OWNER_SQL[table], (row_id,)).fetchone()
            if owner is None:
                raise StaleStateError(f"{table}.{row_id}: expected state {from_state}, found <missing>")
            run_id = owner[0]
            cur = conn.execute(
                f"UPDATE {table} SET {assignments} WHERE {pk} = ? AND state = ?{where_token}",  # noqa: S608 - allowlisted
                (*sets.values(), row_id, from_state, *token_args),
            )
            if cur.rowcount != 1:
                actual = conn.execute(f"SELECT state FROM {table} WHERE {pk} = ?", (row_id,)).fetchone()[0]  # noqa: S608
                detail = f"expected state {from_state}, found {actual}"
                if expect_lease_token is not None and actual == from_state:
                    detail = f"lease token {expect_lease_token} is not current"
                raise StaleStateError(f"{table}.{row_id}: {detail}")
            return events.append(
                conn,
                run_id=run_id,
                type=f"{prefix}.transition",
                actor=self.actor,
                subject_id=row_id,
                reason=reason,
                from_state=from_state,
                to_state=to_state,
                payload=payload,
            )

    def run_row(self, run_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return dict(row)


def snapshot(conn: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    """A deterministic dump of one run's rows, for comparing state across processes (T-RUN-1)."""
    out: dict[str, Any] = {}
    out["run"] = dict(conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone() or {})
    out["tasks"] = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE run_id = ? ORDER BY task_id", (run_id,))]
    out["events"] = [e.to_json() for e in events.list_events(conn, run_id)]
    normalized: dict[str, Any] = json.loads(json.dumps(out, sort_keys=True))
    return normalized
