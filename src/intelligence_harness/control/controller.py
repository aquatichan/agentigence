"""The controller: the only writer to run.db and the only owner of run state (I1).

It compiles a workflow against the lockfile, materializes tasks, promotes them
as dependencies finish, hands out leases, commits typed results, queues worker
proposals for human approval, and decides when a run is done. It never calls a
model and never parses untrusted text for a control decision: worker output is
validated against a strict envelope and stored as an artifact, nothing more.

Gates are evaluated by a pluggable ``gate_evaluator`` (the gate engine arrives
in H06). Without one, a workflow that declares gates ends PARTIAL, never
COMPLETED, because its required gates are unresolved (docs/01 §5).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from pydantic import ValidationError

from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.core.ids import new_id
from intelligence_harness.store import events
from intelligence_harness.store.artifacts import ArtifactStore
from intelligence_harness.store.db import Writer, open_writer
from intelligence_harness.store.repo import NewTask, Repository

from . import scheduler, states
from .compile import (
    DEFAULT_CONCURRENCY,
    HARD_CONCURRENCY_CAP,
    CompiledGraph,
    CompiledNode,
    CompileError,
    compile_workflow,
    usd_to_micros,
)
from .envelope import InputRef, ProposedObligation, ResultEnvelope, TaskEnvelope

LEASE_GRACE_SECONDS = 30
STATE_DIR = ".ih"
UNTRUSTED_LABEL: dict[str, Any] = {
    "project_id": "local",
    "visibility": "private",
    "permitted_destinations": ["local"],
    "tainted_by_untrusted": True,
}

if TYPE_CHECKING:
    from intelligence_harness.catalogue import Catalogue

GateEvaluator = Callable[[str, CompiledGraph], Literal["pass", "unresolved", "fail"]]


class ResultBinder(Protocol):
    """Turns committed results into domain records (the brief's ledger binder, ADR-029 §4).

    ``check`` runs before anything is committed and may not write. ``apply`` runs inside the commit transaction,
    after the result row and the queued proposals, so a result and its domain records commit together or not at
    all. A stale or rejected result never reaches either.
    """

    def check(self, task: Any, node: CompiledNode, result: ResultEnvelope) -> list[str]: ...

    def apply(
        self, task: Any, node: CompiledNode, result: ResultEnvelope, artifact: str, proposed: list[str]
    ) -> None: ...


class ControllerError(RuntimeError):
    pass


class RunStateError(ControllerError):
    """The run is not in a state that allows this operation."""


@dataclass(frozen=True)
class Lease:
    task_id: str
    lease_token: int
    envelope: TaskEnvelope


@dataclass(frozen=True)
class CommitOutcome:
    status: Literal["committed", "rejected", "failed", "retrying"]
    reason: str
    artifact_digest: str | None = None


@dataclass
class _Tick:
    changed: bool = False
    notes: list[str] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(ts: datetime) -> str:
    return ts.isoformat(timespec="microseconds").replace("+00:00", "Z")


class Controller:
    def __init__(
        self,
        project_dir: Path,
        *,
        concurrency: int = DEFAULT_CONCURRENCY,
        gate_evaluator: GateEvaluator | None = None,
        clock: Callable[[], datetime] = _now,
        grant_templates: Callable[[CompiledNode], list[dict[str, Any]]] | None = None,
        catalogue: Catalogue | None = None,
        result_binder: ResultBinder | None = None,
    ) -> None:
        if not 1 <= concurrency <= HARD_CONCURRENCY_CAP:
            raise ValueError(f"concurrency must be between 1 and {HARD_CONCURRENCY_CAP}")
        state = Path(project_dir) / STATE_DIR
        self.writer: Writer = open_writer(state / "run.db")
        self.repo = Repository(self.writer)
        self.artifacts = ArtifactStore(state / "artifacts")
        self.concurrency = concurrency
        self.gate_evaluator = gate_evaluator
        self.clock = clock
        # Which grants a task of a node gets when leased (docs/12 §3 templates). H08 binds roles to templates.
        self.grant_templates = grant_templates
        self.catalogue = catalogue  # new runs load and verify every package (ADR-029 §2)
        self.result_binder = result_binder
        self._graphs: dict[str, CompiledGraph] = {}

    # ------------------------------------------------------------------ lifecycle

    def close(self) -> None:
        self.writer.close()

    def __enter__(self) -> Controller:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @property
    def conn(self) -> Any:
        return self.writer.conn

    @contextmanager
    def _txn(self) -> Iterator[Any]:
        with self.writer.transaction() as conn:
            yield conn

    # ------------------------------------------------------------------ helpers

    def graph(self, run_id: str) -> CompiledGraph:
        if run_id not in self._graphs:
            run = self.repo.run_row(run_id)
            wf = self.artifacts.read(run["workflow_digest"])
            lock = self.artifacts.read(run["lock_digest"])
            self._graphs[run_id] = compile_workflow(wf, lock)
        return self._graphs[run_id]

    def run_state(self, run_id: str) -> str:
        return str(self.repo.run_row(run_id)["state"])

    def _task(self, task_id: str) -> Any:
        row = self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(task_id)
        return row

    def tasks(self, run_id: str) -> list[Any]:
        return list(self.conn.execute("SELECT * FROM tasks WHERE run_id = ? ORDER BY task_id", (run_id,)))

    def _run_transition(self, run_id: str, to_state: str, reason: str, payload: dict[str, Any] | None = None) -> None:
        current = self.run_state(run_id)
        states.check_run(current, to_state)
        self.repo.transition("runs", run_id, from_state=current, to_state=to_state, reason=reason, payload=payload)

    def _task_transition(
        self,
        task_id: str,
        to_state: str,
        reason: str,
        *,
        payload: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
        bump_lease: bool = False,
        expect_token: int | None = None,
    ) -> None:
        current = self._task(task_id)["state"]
        states.check_task(current, to_state)
        self.repo.transition(
            "tasks",
            task_id,
            from_state=current,
            to_state=to_state,
            reason=reason,
            payload=payload,
            extra_columns=extra,
            bump_lease=bump_lease,
            expect_lease_token=expect_token,
        )

    def _event(self, run_id: str, type_: str, subject: str, reason: str, payload: dict[str, Any] | None = None) -> None:
        with self._txn() as conn:
            events.append(
                conn,
                run_id=run_id,
                type=type_,
                actor=self.repo.actor,
                subject_id=subject,
                reason=reason,
                payload=payload,
            )

    # ------------------------------------------------------------------ creation

    def create_run(
        self,
        workflow_bytes: bytes,
        lock_bytes: bytes,
        inputs: Mapping[str, bytes],
        *,
        budget_usd: float | None = None,
        mode: Literal["simulation", "replay", "fresh_live"] = "simulation",
        input_destinations: Mapping[str, list[str]] | None = None,
    ) -> str:
        """Compile and create a run atomically. Raises CompileError (exit 2) on any invalid input.

        ``input_destinations`` says where each input's data may be sent (docs/12 flow labels). The default is
        ``["local"]``: nothing leaves the machine unless the user says so. Until taint propagation exists
        (T-FLOW-2/3, H13), the broker applies the intersection over all inputs to every task of the run."""
        graph = compile_workflow(workflow_bytes, lock_bytes, self.catalogue)
        destinations = {n: sorted(set((input_destinations or {}).get(n, ["local"])) | {"local"}) for n in inputs}
        missing = sorted(graph.required_inputs - set(inputs))
        unknown = sorted(set(inputs) - graph.required_inputs - graph.optional_inputs)
        if missing or unknown:
            raise CompileError(f"inputs: missing {missing}, unknown {unknown}")
        budget = usd_to_micros(budget_usd) if budget_usd is not None else graph.run_budget_usd_micros
        with self._txn() as conn:
            self.artifacts.put(conn, workflow_bytes, media_type="application/json")
            self.artifacts.put(conn, lock_bytes, media_type="application/json")
            run_id = self.repo.create_run(
                workflow_id=f"{graph.workflow_id}@{graph.version}",
                workflow_digest=graph.workflow_digest,
                lock_digest=graph.lock_digest,
                mode=mode,
                budget_usd_micros=budget,
                reserved_verification_fraction=graph.reserved_verification_fraction,
            )
            for name, data in sorted(inputs.items()):
                digest = self.artifacts.put(conn, data, media_type="application/octet-stream")
                conn.execute("INSERT INTO run_inputs (run_id, name, digest) VALUES (?,?,?)", (run_id, name, digest))
            events.append(
                conn,
                run_id=run_id,
                type="run.inputs_recorded",
                actor=self.repo.actor,
                subject_id=run_id,
                reason="inputs pinned by digest",
                payload={
                    "inputs": {n: sha256_bytes(d) for n, d in sorted(inputs.items())},
                    "destinations": destinations,
                },
            )
            self._graphs[run_id] = graph
            for nid in graph.order:
                node = graph.nodes[nid]
                if not node.keyed:
                    self._add_task(run_id, node, key=None, share=1)
        return run_id

    def _add_task(self, run_id: str, node: CompiledNode, *, key: str | None, share: int, state: str = "BLOCKED") -> str:
        return self.repo.add_task(
            run_id,
            NewTask(
                node_id=node.id,
                obligation_id=key,
                package_id=node.package_id,
                package_digest=node.package_digest,
                context_policy=node.context_policy,
                max_cost_usd_micros=node.budget_usd_micros // max(share, 1),
                max_wall_seconds=node.max_wall_seconds,
                max_attempts=node.max_attempts,
                budget_class=node.budget_class,
                optional=node.optional,
                state=state,
            ),
        )

    # ------------------------------------------------------------------ run lifecycle

    def start(self, run_id: str) -> None:
        with self._txn():
            self._run_transition(run_id, "PLANNING", "run started")
            if not any(n.kind == "human" for n in self.graph(run_id).nodes.values()):
                self._run_transition(run_id, "RUNNING", "workflow has no approval step")
        self.tick(run_id)

    def pause(self, run_id: str, reason: str = "paused by user") -> None:
        self._run_transition(run_id, "PAUSED", reason)

    def resume(self, run_id: str) -> None:
        resumed_to = "PLANNING"
        for row in self.conn.execute(
            "SELECT to_state, from_state FROM events WHERE run_id = ? AND subject_id = ? AND to_state = 'PAUSED'"
            " ORDER BY seq DESC LIMIT 1",
            (run_id, run_id),
        ):
            resumed_to = row["from_state"]
        self._run_transition(run_id, resumed_to, "resumed by user")
        self.tick(run_id)

    def cancel(self, run_id: str, reason: str = "cancelled by user") -> None:
        """Fence the run: no new leases; every open task is cancelled and its lease token bumped, so late results
        are recorded but never committed."""
        with self._txn():
            self._run_transition(run_id, "CANCELLED", reason)
            for t in self.tasks(run_id):
                if t["state"] not in states.TASK_TERMINAL:
                    self._task_transition(t["task_id"], "CANCELLED", reason, bump_lease=True)

    def _fail_run(self, run_id: str, reason: str) -> None:
        with self._txn():
            for t in self.tasks(run_id):
                if t["state"] not in states.TASK_TERMINAL:
                    self._task_transition(t["task_id"], "CANCELLED", f"run failed: {reason}", bump_lease=True)
            current = self.run_state(run_id)
            if current in {"RUNNING", "PLANNING", "AWAITING_OBLIGATION_APPROVAL", "VERIFYING", "NEEDS_APPROVAL"}:
                self._run_transition(run_id, "FAILED", reason)

    # ------------------------------------------------------------------ dependency resolution

    def _node_tasks(self, run_id: str, node_id: str) -> list[Any]:
        return list(
            self.conn.execute(
                "SELECT * FROM tasks WHERE run_id = ? AND node_id = ? ORDER BY task_id", (run_id, node_id)
            )
        )

    def _materialized(self, run_id: str, node_id: str) -> bool:
        return bool(self._node_tasks(run_id, node_id))

    def _deps(self, run_id: str, graph: CompiledGraph, task: Any) -> list[Any] | None:
        """The upstream tasks this task waits for, or None if some upstream node has no tasks yet."""
        node = graph.nodes[task["node_id"]]
        key = task["obligation_id"]
        out: list[Any] = []
        for up in node.inputs:
            if not self._materialized(run_id, up):
                return None
            up_tasks = self._node_tasks(run_id, up)
            if node.kind == "join" or not graph.nodes[up].keyed or key is None:
                out.extend(up_tasks)
            else:
                out.extend(t for t in up_tasks if t["obligation_id"] in (key, None))
        return out

    def _expansion_ready(self, run_id: str, graph: CompiledGraph, node: CompiledNode) -> bool:
        for h in node.human_ancestors:
            tasks = self._node_tasks(run_id, h)
            if not tasks or any(t["state"] != "COMPLETED" for t in tasks):
                return False
        return all(self._materialized(run_id, u) for u in node.inputs if graph.nodes[u].keyed)

    def _human_not_completed(self, run_id: str, node: CompiledNode) -> str | None:
        """A skip reason if an approval step this node depends on ended without completing, else None."""
        for h in sorted(node.human_ancestors):
            tasks = self._node_tasks(run_id, h)
            if not tasks or any(t["state"] not in states.TASK_TERMINAL for t in tasks):
                continue
            for t in tasks:
                if t["state"] == "COMPLETED":
                    continue
                if t["state"] == "SKIPPED" and (t["skip_reason"] or "").startswith("nothing to do"):
                    return f"nothing to do: approval step {h} skipped"
                return f"upstream {h} {t['state'].lower()}"
        return None

    def _materialize_keyed(self, run_id: str, graph: CompiledGraph, node: CompiledNode) -> None:
        if node.expanding:
            rows = self.conn.execute(
                "SELECT obligation_id, parameters_json FROM obligations WHERE run_id = ? AND predicate = ?"
                " AND status = 'open' ORDER BY obligation_id",
                (run_id, node.predicate),
            ).fetchall()
            keys: list[str | None] = []
            for r in rows:
                target = json.loads(r["parameters_json"]).get("target_node")
                if target in (None, node.id):
                    keys.append(r["obligation_id"])
        else:
            found = {
                t["obligation_id"]
                for u in node.inputs
                if graph.nodes[u].keyed
                for t in self._node_tasks(run_id, u)
                if t["obligation_id"] is not None
            }
            keys = sorted(found)
        if not keys:
            self._add_task(run_id, node, key=None, share=1)
            return
        for k in keys:
            self._add_task(run_id, node, key=k, share=len(keys))

    def tick(self, run_id: str) -> None:
        """Advance the run as far as it can go without a worker or a human. Idempotent."""
        while self._tick_once(run_id).changed:
            pass

    def _tick_once(self, run_id: str) -> _Tick:
        tick = _Tick()
        run_state = self.run_state(run_id)
        if run_state in states.RUN_TERMINAL or run_state in {"CREATED", "PAUSED", "NEEDS_APPROVAL"}:
            return tick
        graph = self.graph(run_id)
        with self._txn():
            tick.changed |= self.reclaim_expired(run_id)
            for nid in graph.order:
                node = graph.nodes[nid]
                if node.keyed and not self._materialized(run_id, nid):
                    blocked_by = self._human_not_completed(run_id, node)
                    if blocked_by is not None:
                        tid = self._add_task(run_id, node, key=None, share=1)
                        self._task_transition(tid, "SKIPPED", blocked_by, extra={"skip_reason": blocked_by})
                        tick.changed = True
                    elif self._expansion_ready(run_id, graph, node):
                        self._materialize_keyed(run_id, graph, node)
                        tick.changed = True
            for nid in graph.order:
                node = graph.nodes[nid]
                for task in self._node_tasks(run_id, nid):
                    if task["state"] != "BLOCKED":
                        continue
                    deps = self._deps(run_id, graph, task)
                    if deps is None or any(d["state"] not in states.TASK_TERMINAL for d in deps):
                        continue
                    fatal = [
                        d for d in deps if d["state"] == "FAILED" and graph.nodes[d["node_id"]].on_failure == "fail_run"
                    ]
                    if fatal:
                        self._fail_run(run_id, f"node {fatal[0]['node_id']} failed and is fail_run")
                        tick.changed = True
                        return tick
                    bad = [d for d in deps if d["state"] in {"FAILED", "SKIPPED", "CANCELLED"}]
                    if node.kind != "join" and (bad or (node.keyed and task["obligation_id"] is None)):
                        failed_up = [d for d in bad if d["state"] in {"FAILED", "CANCELLED"}]
                        if failed_up:
                            why = f"upstream {failed_up[0]['node_id']} {failed_up[0]['state'].lower()}"
                        elif bad:
                            why = f"nothing to do: upstream {bad[0]['node_id']} skipped"
                        else:
                            why = "nothing to do: no approved obligations"
                        self._task_transition(task["task_id"], "SKIPPED", why, extra={"skip_reason": why})
                        if node.kind == "human" and self.run_state(run_id) == "PLANNING":
                            self._run_transition(run_id, "RUNNING", f"approval step {nid} skipped: {why}")
                    elif node.kind == "human":
                        self._task_transition(task["task_id"], "WAITING_FOR_APPROVAL", "awaiting human approval")
                        if self.run_state(run_id) in {"PLANNING", "RUNNING"}:
                            self._run_transition(run_id, "AWAITING_OBLIGATION_APPROVAL", f"{nid} needs approval")
                    else:
                        self._task_transition(task["task_id"], "READY", "dependencies complete")
                    tick.changed = True
            if not tick.changed:
                tick.changed |= self._maybe_finish(run_id, graph)
            if not tick.changed:
                tick.changed |= self._maybe_need_human(run_id)
        return tick

    HUMAN_BLOCKED = frozenset({"UNCERTAIN", "REVIEW_REQUIRED"})
    _MOVING = frozenset({"READY", "LEASED", "RUNNING", "RETRY_WAIT", "WAITING_FOR_APPROVAL"})

    def _maybe_need_human(self, run_id: str) -> bool:
        """ADR-023 §4: when nothing can move and a task waits on a human decision, ask for it."""
        state = self.run_state(run_id)
        if state not in {"RUNNING", "PLANNING"}:
            return False
        tasks = self.tasks(run_id)
        blocked = [t["task_id"] for t in tasks if t["state"] in self.HUMAN_BLOCKED]
        if not blocked or any(t["state"] in self._MOVING for t in tasks):
            return False
        self._run_transition(
            run_id, "NEEDS_APPROVAL", f"{len(blocked)} task(s) need a human decision", {"tasks": blocked}
        )
        return True

    def permitted_destinations(self, run_id: str) -> set[str]:
        """Where this run's data may go: the intersection over all inputs (conservative until taint tracking)."""
        row = self.conn.execute(
            "SELECT payload_json FROM events WHERE run_id = ? AND type = 'run.inputs_recorded' ORDER BY seq LIMIT 1",
            (run_id,),
        ).fetchone()
        per_input = json.loads(row["payload_json"]).get("destinations", {}) if row else {}
        allowed: set[str] | None = None
        for dests in per_input.values():
            allowed = set(dests) if allowed is None else allowed & set(dests)
        return allowed if allowed is not None else {"local"}

    def uncertain_effects(self, run_id: str) -> list[dict[str, Any]]:
        """What `ih uncertain <run>` shows: every unresolved effect and its charge."""
        rows = self.conn.execute(
            "SELECT a.attempt_id, a.effect_id, a.task_id, a.state, a.reservation_usd_micros, a.receiver"
            " FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
            " WHERE t.run_id = ? AND a.state IN ('UNCERTAIN','UNRESOLVABLE') AND t.state = 'UNCERTAIN'"
            " ORDER BY a.rowid",
            (run_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def decide_uncertain(self, task_id: str, decision: Literal["redispatch", "fail"], approver: str) -> None:
        self._human_only("decide_uncertain")
        """A human resolves an UNCERTAIN task (ADR-023 §4). Re-dispatch advances the epoch of each unresolved
        effect, so the broker sends it again under a new id; settled calls replay from the ledger."""
        task = self._task(task_id)
        run_id = task["run_id"]
        if task["state"] != "UNCERTAIN":
            raise ControllerError(f"task is {task['state']}, not UNCERTAIN")
        if not approver.strip() or approver.startswith(("task:", "controller", "broker")):
            raise ControllerError(f"approver {approver!r} is not a valid human identity")
        actor = f"human:{approver}"
        with self._txn() as conn:
            if decision == "redispatch":
                for a in conn.execute(
                    "SELECT attempt_id, effect_id, state, reservation_usd_micros FROM attempts WHERE task_id = ?"
                    " AND state IN ('UNCERTAIN','UNRESOLVABLE') ORDER BY rowid",
                    (task_id,),
                ).fetchall():
                    if a["state"] == "UNCERTAIN":
                        self.repo.transition(
                            "attempts",
                            a["attempt_id"],
                            from_state="UNCERTAIN",
                            to_state="ABANDONED",
                            reason=f"abandoned by {approver}; charge kept",
                        )
                    events.append(
                        conn,
                        run_id=run_id,
                        type="effect.redispatch_approved",
                        actor=actor,
                        subject_id=a["effect_id"],
                        reason=f"re-dispatch approved by {approver}",
                        payload={"attempt_id": a["attempt_id"], "charged_usd_micros": a["reservation_usd_micros"]},
                    )
                self._task_transition(
                    task_id,
                    "READY",
                    f"re-dispatch approved by {approver}",
                    bump_lease=True,
                    extra={"lease_holder": None},
                )
            else:
                self._task_transition(task_id, "FAILED", f"given up by {approver}")
                node = self.graph(run_id).nodes[task["node_id"]]
                if node.on_failure == "fail_run":
                    self._fail_run(run_id, f"node {node.id} given up by {approver} and is fail_run")
            self._resume_after_human(run_id)
        self.tick(run_id)

    @staticmethod
    def _human_only(what: str) -> None:
        from intelligence_harness.broker import netguard

        if netguard.worker_active():
            raise ControllerError(f"{what} cannot be called from worker code")

    def decide_review(self, task_id: str, decision: Literal["rerun", "fail"], approver: str) -> None:
        """Resolve a REVIEW_REQUIRED task (a request changed on replay, ADR-015). ``rerun`` starts a new input
        revision, so every call gets a new identity and is paid for again; ``fail`` gives up on the task."""
        self._human_only("decide_review")
        task = self._task(task_id)
        if task["state"] != "REVIEW_REQUIRED":
            raise ControllerError(f"task is {task['state']}, not REVIEW_REQUIRED")
        if not approver.strip() or approver.startswith(("task:", "controller", "broker")):
            raise ControllerError(f"approver {approver!r} is not a valid human identity")
        run_id = task["run_id"]
        with self._txn():
            if decision == "rerun":
                self._task_transition(
                    task_id,
                    "READY",
                    f"re-run under a new input revision, approved by {approver}",
                    bump_lease=True,
                    extra={"lease_holder": None, "input_revision": int(task["input_revision"]) + 1},
                )
            else:
                self._task_transition(task_id, "FAILED", f"given up by {approver} after review")
                node = self.graph(run_id).nodes[task["node_id"]]
                if node.on_failure == "fail_run":
                    self._fail_run(run_id, f"node {node.id} given up by {approver} and is fail_run")
            self._resume_after_human(run_id)
        self.tick(run_id)

    def _resume_after_human(self, run_id: str) -> None:
        if self.run_state(run_id) != "NEEDS_APPROVAL":
            return
        if any(t["state"] in self.HUMAN_BLOCKED for t in self.tasks(run_id)):
            return
        row = self.conn.execute(
            "SELECT from_state FROM events WHERE run_id = ? AND subject_id = ? AND to_state = 'NEEDS_APPROVAL'"
            " ORDER BY seq DESC LIMIT 1",
            (run_id, run_id),
        ).fetchone()
        self._run_transition(run_id, row["from_state"] if row else "RUNNING", "human decisions recorded")

    def _maybe_finish(self, run_id: str, graph: CompiledGraph) -> bool:
        if self.run_state(run_id) != "RUNNING":
            return False
        if not all(self._materialized(run_id, nid) for nid in graph.order):
            return False
        tasks = self.tasks(run_id)
        if any(t["state"] not in states.TASK_TERMINAL for t in tasks):
            return False
        if self.pending_obligations(run_id):
            # ADR-029 §9a: worker proposals still waiting for review would leave the run's account incomplete,
            # so the run waits for a human to approve or reject them before it can finish.
            self._run_transition(
                run_id, "AWAITING_OBLIGATION_APPROVAL", "proposed obligations await review before the run can finish"
            )
            return False
        self._run_transition(run_id, "VERIFYING", "all tasks terminal")
        fatal = sorted(
            {
                t["node_id"]
                for t in tasks
                if t["state"] == "FAILED" and graph.nodes[t["node_id"]].on_failure == "fail_run"
            }
        )
        if fatal:
            self._run_transition(run_id, "FAILED", f"fail_run node failed: {fatal}")
            return True
        reasons = []
        dispatched = {t["obligation_id"] for t in tasks if t["obligation_id"] is not None}
        orphans = [
            r["obligation_id"]
            for r in self.conn.execute(
                "SELECT obligation_id FROM obligations WHERE run_id = ? AND status = 'open' ORDER BY obligation_id",
                (run_id,),
            )
            if r["obligation_id"] not in dispatched
        ]
        if orphans:
            reasons.append(f"approved obligations never dispatched (not checked): {orphans}")
        failed = [t["node_id"] for t in tasks if t["state"] == "FAILED"]
        if failed:
            reasons.append(f"failed tasks: {sorted(set(failed))}")
        skipped = [
            t["node_id"] for t in tasks if t["state"] == "SKIPPED" and (t["skip_reason"] or "").startswith("upstream")
        ]
        if skipped:
            reasons.append(f"skipped after upstream failure: {sorted(set(skipped))}")
        if graph.gates:
            verdict = self.gate_evaluator(run_id, graph) if self.gate_evaluator else "unresolved"
            if verdict == "fail":
                self._run_transition(run_id, "FAILED", "a blocking gate failed")
                return True
            if verdict == "unresolved":
                reasons.append("gates not evaluated" if not self.gate_evaluator else "gates unresolved")
        if reasons:
            self._run_transition(run_id, "PARTIAL", "; ".join(reasons), payload={"reasons": reasons})
        else:
            self._run_transition(run_id, "COMPLETED", "all tasks completed and gates passed")
        return True

    # ------------------------------------------------------------------ leases

    def lease_next(self, run_id: str, holder: str) -> Lease | None:
        """Lease the highest-priority READY task, or return None."""
        if self.run_state(run_id) not in states.RUN_ACCEPTS_LEASES:
            return None
        with self._txn() as conn:
            row = scheduler.pick(conn, run_id, self.concurrency)
            if row is None:
                return None
            expires = self.clock() + timedelta(seconds=int(row["max_wall_seconds"]) + LEASE_GRACE_SECONDS)
            self._task_transition(
                row["task_id"],
                "LEASED",
                f"leased to {holder}",
                extra={"lease_holder": holder, "lease_expires_at": _iso(expires)},
                bump_lease=True,
                payload={"holder": holder},
            )
            token = int(self._task(row["task_id"])["lease_token"])
            self._grant_on_lease(row)
            return Lease(task_id=row["task_id"], lease_token=token, envelope=self.envelope(row["task_id"]))

    def _grant_on_lease(self, task: Any) -> None:
        if self.grant_templates is None:
            return
        node = self.graph(task["run_id"]).nodes[task["node_id"]]
        for spec in self.grant_templates(node):
            exists = self.conn.execute(
                "SELECT 1 FROM grants WHERE principal = ? AND audience = ? AND effect = ? AND revoked_at IS NULL"
                " AND uses_remaining > 0 AND expires_at > ?",
                (task["task_id"], spec["audience"], spec["effect"], _iso(self.clock())),
            ).fetchone()
            if exists is None:
                self.issue_grant(task["task_id"], **spec)

    def mark_running(self, task_id: str, lease_token: int) -> None:
        self._task_transition(task_id, "RUNNING", "worker started", expect_token=lease_token)

    def reclaim_expired(self, run_id: str) -> bool:
        """Return expired leases to READY (or UNCERTAIN if an effect may have been sent). Never assumes a lease
        holder is still working."""
        now = _iso(self.clock())
        changed = False
        with self._txn() as conn:
            rows = conn.execute(
                "SELECT task_id FROM tasks WHERE run_id = ? AND state IN ('LEASED','RUNNING')"
                " AND lease_expires_at IS NOT NULL AND lease_expires_at < ?",
                (run_id, now),
            ).fetchall()
            for r in rows:
                self._release(r["task_id"], "lease expired")
                changed = True
        return changed

    def _lease_expired(self, task: Any) -> bool:
        exp = task["lease_expires_at"]
        return bool(exp) and str(exp) < _iso(self.clock())

    def _ambiguous_attempts(self, task_id: str) -> list[Any]:
        return list(
            self.conn.execute(
                "SELECT attempt_id, state FROM attempts WHERE task_id = ?"
                " AND state IN ('DISPATCHED','UNCERTAIN','UNRESOLVABLE')",
                (task_id,),
            )
        )

    def _retry_safe(self, task_id: str) -> bool:
        """ADR-018: a retry is allowed only after a proven non-dispatch. Every attempt must have ended NOT_SENT or
        REFUSED (both mean the request never left), or SETTLED at 0 with HTTP 429/529 (rate limited; the broker records
        the status in ``usage_json``)."""
        for a in self.conn.execute(
            "SELECT state, usage_json, settled_usd_micros FROM attempts WHERE task_id = ?", (task_id,)
        ):
            if a["state"] in ("NOT_SENT", "REFUSED"):
                continue
            status = json.loads(a["usage_json"] or "{}").get("http_status")
            if a["state"] == "SETTLED" and status in (429, 529) and not a["settled_usd_micros"]:
                continue
            return False
        return True

    def _void_reservations(self, task_id: str, reason: str) -> list[str]:
        """RESERVED attempts were never dispatched (dispatch is committed before send), so releasing the task
        provably voids them: RESERVED -> NOT_SENT, charge 0 (ADR-016 amendment)."""
        ids = [
            r["attempt_id"]
            for r in self.conn.execute(
                "SELECT attempt_id FROM attempts WHERE task_id = ? AND state = 'RESERVED' ORDER BY attempt_id",
                (task_id,),
            )
        ]
        for aid in ids:
            self.repo.transition(
                "attempts",
                aid,
                from_state="RESERVED",
                to_state="NOT_SENT",
                reason=f"{reason}; reserved but never dispatched",
                extra_columns={"settled_usd_micros": 0, "updated_at": events.utc_now()},
            )
        return ids

    def _settle_ambiguous(self, task_id: str, reason: str) -> list[str]:
        """ADR-023 §3 on lease loss: DISPATCHED -> UNCERTAIN, and UNCERTAIN -> UNRESOLVABLE where the receiver has
        no lookup (all v0.1 receivers). Returns the attempts that were DISPATCHED."""
        dispatched = []
        for a in self.conn.execute(
            "SELECT attempt_id, state, receiver_dedup_json FROM attempts WHERE task_id = ?"
            " AND state IN ('DISPATCHED','UNCERTAIN') ORDER BY rowid",
            (task_id,),
        ).fetchall():
            state = a["state"]
            if state == "DISPATCHED":
                dispatched.append(a["attempt_id"])
                self.repo.transition(
                    "attempts",
                    a["attempt_id"],
                    from_state="DISPATCHED",
                    to_state="UNCERTAIN",
                    reason=f"{reason}; dispatched with no recorded outcome",
                )
                state = "UNCERTAIN"
            if not json.loads(a["receiver_dedup_json"]).get("supports_lookup", False):
                self.repo.transition(
                    "attempts",
                    a["attempt_id"],
                    from_state=state,
                    to_state="UNRESOLVABLE",
                    reason="no lookup available; charged at reservation",
                )
        return dispatched

    def _release(self, task_id: str, reason: str) -> str:
        """Return a leased or running task to READY, or to UNCERTAIN when an attempt may have reached a receiver."""
        self._void_reservations(task_id, reason)
        self._settle_ambiguous(task_id, reason)
        if self._ambiguous_attempts(task_id):
            self._task_transition(task_id, "UNCERTAIN", f"{reason}; an effect may have been sent", bump_lease=True)
            return "UNCERTAIN"
        self._task_transition(task_id, "READY", reason, bump_lease=True, extra={"lease_holder": None})
        return "READY"

    # ------------------------------------------------------------------ envelopes and results

    def envelope(self, task_id: str) -> TaskEnvelope:
        task = self._task(task_id)
        run_id = task["run_id"]
        graph = self.graph(run_id)
        node = graph.nodes[task["node_id"]]
        refs: list[InputRef] = []
        for name in node.run_inputs:
            row = self.conn.execute(
                "SELECT digest FROM run_inputs WHERE run_id = ? AND name = ?", (run_id, name)
            ).fetchone()
            if row is not None:
                refs.append(InputRef(name=f"input:{name}", task_id=None, digest=row["digest"]))
        for dep in self._deps(run_id, graph, task) or []:
            res = self.conn.execute(
                "SELECT artifact_digest FROM task_results WHERE task_id = ? AND input_revision = ?",
                (dep["task_id"], dep["input_revision"]),
            ).fetchone()
            if res is not None:
                refs.append(InputRef(name=dep["node_id"], task_id=dep["task_id"], digest=res["artifact_digest"]))
        obligation = None
        if task["obligation_id"]:
            o = self.conn.execute(
                "SELECT * FROM obligations WHERE obligation_id = ?", (task["obligation_id"],)
            ).fetchone()
            obligation = {
                "obligation_id": o["obligation_id"],
                "predicate": o["predicate"],
                "parameters": json.loads(o["parameters_json"]),
                "scope": json.loads(o["scope_json"]),
                "acceptance_policy": o["acceptance_policy"],
            }
        return TaskEnvelope(
            run_id=run_id,
            task_id=task_id,
            lease_token=int(task["lease_token"]),
            node_id=node.id,
            kind=node.kind,
            role_id=node.role_id,
            predicate=node.predicate,
            package_id=task["package_id"],
            package_digest=task["package_digest"],
            context_policy=task["context_policy"],
            obligation=obligation,
            inputs=refs,
            max_cost_usd_micros=int(task["max_cost_usd_micros"]),
            max_wall_seconds=int(task["max_wall_seconds"]),
        )

    def commit_result(self, task_id: str, lease_token: int, raw: Mapping[str, Any]) -> CommitOutcome:
        """Validate and commit a worker result. Stale, cancelled or malformed results are recorded, never committed."""
        task = self._task(task_id)
        run_id = task["run_id"]
        if not isinstance(raw, Mapping):
            raw = {"non_object_result": repr(raw)[:2000]}
        try:
            body = canonical_json(dict(raw))
        except (ValueError, TypeError):
            body = json.dumps(raw, sort_keys=True, default=str).encode("utf-8")
        with self._txn() as conn:
            digest = self.artifacts.put(
                conn, body, media_type="application/json", produced_by_task=task_id, flow_label=UNTRUSTED_LABEL
            )
            current = int(task["lease_token"])
            if task["state"] != "RUNNING" or current != lease_token:
                why = "stale lease token" if current != lease_token else f"task is {task['state']}"
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason=why,
                    payload={"artifact": digest, "lease_token": lease_token, "current_token": current},
                )
                return CommitOutcome("rejected", why, digest)
            if self._lease_expired(task):
                self._release(task_id, "lease expired before the result arrived")
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason="lease expired",
                    payload={"artifact": digest, "lease_token": lease_token},
                )
                return CommitOutcome("rejected", "lease expired", digest)
            try:
                env = ResultEnvelope.model_validate(dict(raw))
            except ValidationError as exc:
                problems = sorted({".".join(map(str, e["loc"])) + ": " + e["type"] for e in exc.errors()})
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason="result envelope invalid; nothing from it was applied",
                    payload={"artifact": digest, "problems": problems},
                )
                outcome = self._fail(task_id, lease_token, "invalid result envelope", retryable=False)
                return CommitOutcome(outcome, "invalid result envelope: " + "; ".join(problems), digest)
            if env.task_id != task_id or env.lease_token != lease_token:
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason="envelope names a different task or lease",
                    payload={"artifact": digest},
                )
                return CommitOutcome("rejected", "envelope names a different task or lease", digest)
            if env.kind == "failure":
                why = "worker reported failure" + (f": {env.notes[:300]}" if env.notes else "")
                outcome = self._fail(task_id, lease_token, why, retryable=True)
                return CommitOutcome(outcome, why, digest)
            node = self.graph(run_id).nodes[task["node_id"]]
            refused = self.result_binder.check(task, node, env) if self.result_binder else []
            if refused:
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason="result refused by the binder; nothing from it was applied",
                    payload={"artifact": digest, "problems": refused},
                )
                outcome = self._fail(
                    task_id, lease_token, "result refused: " + "; ".join(refused)[:300], retryable=True
                )
                return CommitOutcome(outcome, "result refused: " + "; ".join(refused), digest)
            conn.execute("SAVEPOINT bind_result")
            try:
                self._commit_accepted(conn, run_id, task, task_id, lease_token, node, env, digest)
            except Exception as exc:  # the binder or a store write failed: undo all of it, keep the failure
                conn.execute("ROLLBACK TO SAVEPOINT bind_result")
                conn.execute("RELEASE SAVEPOINT bind_result")
                why = f"result could not be applied: {type(exc).__name__}: {exc}"[:400]
                events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_rejected",
                    actor=self.repo.actor,
                    subject_id=task_id,
                    reason="applying the result raised; nothing from it was applied (review M3)",
                    payload={"artifact": digest, "problems": [why]},
                )
                outcome = self._fail(task_id, lease_token, why, retryable=False)
                return CommitOutcome(outcome, why, digest)
            conn.execute("RELEASE SAVEPOINT bind_result")
        self.tick(run_id)
        return CommitOutcome("committed", "ok", digest)

    def _commit_accepted(
        self,
        conn: Any,
        run_id: str,
        task: Any,
        task_id: str,
        lease_token: int,
        node: Any,
        env: ResultEnvelope,
        digest: str,
    ) -> None:
        ev = events.append(
            conn,
            run_id=run_id,
            type="task.result_committed",
            actor=self.repo.actor,
            subject_id=task_id,
            reason=f"result kind {env.kind}",
            payload={"artifact": digest, "kind": env.kind},
        )
        conn.execute(
            "INSERT INTO task_results (task_id, input_revision, artifact_digest, kind, committed_event)"
            " VALUES (?,?,?,?,?)",
            (task_id, task["input_revision"], digest, env.kind, ev.seq),
        )
        self._task_transition(
            task_id, "COMPLETED", "result committed", expect_token=lease_token, payload={"artifact": digest}
        )
        proposed = self._queue_proposals(run_id, task_id, env.proposed_obligations)
        if self.result_binder is not None:
            self.result_binder.apply(task, node, env, digest, proposed)
        if proposed and self.run_state(run_id) == "RUNNING" and self._review_done(run_id):
            # ADR-029 amendment 6 (review M5): a proposal made after the human review stops the run at once, so it
            # is reviewed before anything downstream (the brief) is produced, not after.
            self._run_transition(run_id, "AWAITING_OBLIGATION_APPROVAL", "a worker proposed obligations; review them")

    def _review_done(self, run_id: str) -> bool:
        """Every human node has run and finished (so a new proposal would otherwise never be reviewed)."""
        graph = self.graph(run_id)
        human = [n for n in graph.nodes.values() if n.kind == "human"]
        if not human:
            return False
        done = {t["node_id"] for t in self.tasks(run_id) if t["state"] == "COMPLETED"}
        return all(n.id in done for n in human) and bool(self.pending_obligations(run_id))

    def fail_task(self, task_id: str, lease_token: int, reason: str, *, retryable: bool = True) -> str:
        """A worker gave up (exception, timeout it noticed itself). Applies the node's on_failure policy."""
        task = self._task(task_id)
        if task["state"] != "RUNNING" or int(task["lease_token"]) != lease_token:
            self._event(task["run_id"], "task.failure_ignored", task_id, "stale lease or task not running")
            return "rejected"
        if self._lease_expired(task):
            with self._txn():
                self._release(task_id, "lease expired before the failure report arrived")
            self.tick(task["run_id"])
            return "rejected"
        with self._txn():
            outcome = self._fail(task_id, lease_token, reason, retryable=retryable)
        self.tick(task["run_id"])
        return outcome

    def _fail(self, task_id: str, lease_token: int, reason: str, *, retryable: bool) -> Literal["failed", "retrying"]:
        task = self._task(task_id)
        node = self.graph(task["run_id"]).nodes[task["node_id"]]
        retries_used = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM events WHERE subject_id = ? AND to_state = 'RETRY_WAIT'", (task_id,)
            ).fetchone()[0]
        )
        # ADR-018: retry only after a proven non-dispatch; an ambiguous attempt is never retried.
        if (
            retryable
            and node.on_failure == "retry_once"
            and retries_used + 1 < int(task["max_attempts"])
            and self._retry_safe(task_id)
        ):
            self._task_transition(task_id, "RETRY_WAIT", reason, expect_token=lease_token)
            self._task_transition(task_id, "READY", "retry_once", bump_lease=True, extra={"lease_holder": None})
            return "retrying"
        self._task_transition(task_id, "FAILED", reason, expect_token=lease_token)
        if node.on_failure == "fail_run":
            self._fail_run(task["run_id"], f"node {node.id} failed and is fail_run: {reason}")
        return "failed"

    def _queue_proposals(self, run_id: str, task_id: str, proposals: list[ProposedObligation]) -> list[str]:
        """I10: proposals are stored as pending, tainted, and never dispatched without human approval.

        Returns the new obligation ids in proposal order."""
        out: list[str] = []
        if not proposals:
            return out
        graph = self.graph(run_id)
        known = {n.predicate for n in graph.nodes.values() if n.expanding}
        targets = {(n.id, n.predicate) for n in graph.nodes.values() if n.expanding}
        for p in proposals:
            oid = new_id("obl")
            params = dict(p.parameters)
            gap_reason = None
            if p.predicate not in known:
                gap_reason = "no node in this workflow version discharges this predicate"
            elif p.target_node is not None and (p.target_node, p.predicate) not in targets:
                gap_reason = f"target_node {p.target_node!r} is not an expanding node for this predicate"
            if p.target_node is not None:
                params["target_node"] = p.target_node
            status = "capability_gap" if gap_reason else "proposed_pending_approval"
            self.conn.execute(
                "INSERT INTO obligations (obligation_id, run_id, predicate, parameters_json, scope_json,"
                " acceptance_policy, origin, status, proposed_by_attempt, flow_label_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    oid,
                    run_id,
                    p.predicate,
                    json.dumps(params, sort_keys=True),
                    json.dumps(p.scope.model_dump(mode="json"), sort_keys=True),
                    p.acceptance_policy or "",
                    "proposed_by_producer",
                    status,
                    None,
                    json.dumps(UNTRUSTED_LABEL, sort_keys=True),
                ),
            )
            if status == "capability_gap":
                self.conn.execute(
                    "INSERT INTO capability_gaps (obligation_id, predicate, reason, logged_at) VALUES (?,?,?,?)",
                    (oid, p.predicate, gap_reason, events.utc_now()),
                )
            events.append(
                self.conn,
                run_id=run_id,
                type="obligation.proposed",
                actor=f"task:{task_id}",
                subject_id=oid,
                reason="proposed by a worker; queued for human approval",
                payload={"predicate": p.predicate, "status": status},
            )
            out.append(oid)
        return out

    # ------------------------------------------------------------------ grants

    def issue_grant(
        self,
        task_id: str,
        *,
        audience: str,
        effect: str,
        destinations: list[str],
        cost_cap_usd_micros: int,
        uses: int,
        ttl_seconds: int = 3600,
    ) -> str:
        """Grants are issued only by the controller, to one task (docs/12 §3). Workers never hold credentials."""
        self._human_only("issue_grant")
        if effect in {"approve_gate", "publish", "perform_external_action", "mutate_shared_state"}:
            raise ControllerError(f"{effect} is never granted to a worker")
        task = self._task(task_id)
        run = self.repo.run_row(task["run_id"])
        gid = new_id("grant")
        expires = _iso(self.clock() + timedelta(seconds=ttl_seconds))
        with self._txn() as conn:
            conn.execute(
                "INSERT INTO grants (grant_id, principal, audience, effect, input_digest, destinations_json,"
                " cost_cap_usd_micros, uses_remaining, expires_at, issued_policy_revision)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    gid,
                    task_id,
                    audience,
                    effect,
                    None,
                    json.dumps(sorted(destinations)),
                    cost_cap_usd_micros,
                    uses,
                    expires,
                    int(run["policy_revision"]),
                ),
            )
            events.append(
                conn,
                run_id=task["run_id"],
                type="grant.issued",
                actor=self.repo.actor,
                subject_id=gid,
                reason=f"{effect} on {audience} for {task_id}",
                payload={"task_id": task_id, "cost_cap_usd_micros": cost_cap_usd_micros, "uses": uses},
            )
        return gid

    # ------------------------------------------------------------------ approval

    def pending_obligations(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM obligations WHERE run_id = ? AND status = 'proposed_pending_approval'"
            " ORDER BY obligation_id",
            (run_id,),
        ).fetchall()
        return [
            {
                "obligation_id": r["obligation_id"],
                "predicate": r["predicate"],
                "parameters": json.loads(r["parameters_json"]),
                "scope": json.loads(r["scope_json"]),
            }
            for r in rows
        ]

    def edit_obligation(
        self,
        run_id: str,
        obligation_id: str,
        editor: str,
        *,
        parameters: Mapping[str, Any] | None = None,
        scope: Mapping[str, Any] | None = None,
    ) -> None:
        """A human edits a pending obligation before approving it (``ih obligations review``, docs/06 §3).

        The before and after are recorded in one ``obligation.edited`` event. Only pending obligations can be
        edited, and only by a human identity."""
        self._human_only("edit_obligation")
        if not editor.strip() or editor.startswith(("task:", "controller")):
            raise ControllerError(f"editor {editor!r} is not a valid human identity")
        row = self.conn.execute(
            "SELECT * FROM obligations WHERE obligation_id = ? AND run_id = ?", (obligation_id, run_id)
        ).fetchone()
        if row is None or row["status"] != "proposed_pending_approval":
            raise ControllerError(f"{obligation_id} is not a pending obligation of {run_id}")
        before = {"parameters": json.loads(row["parameters_json"]), "scope": json.loads(row["scope_json"])}
        after = {
            "parameters": dict(parameters) if parameters is not None else before["parameters"],
            "scope": dict(scope) if scope is not None else before["scope"],
        }
        if after == before:
            return
        from intelligence_harness.core.models.common_schema import Scope

        Scope.model_validate(after["scope"])
        with self._txn() as conn:
            conn.execute(
                "UPDATE obligations SET parameters_json = ?, scope_json = ? WHERE obligation_id = ?",
                (
                    json.dumps(after["parameters"], sort_keys=True),
                    json.dumps(after["scope"], sort_keys=True),
                    obligation_id,
                ),
            )
            events.append(
                conn,
                run_id=run_id,
                type="obligation.edited",
                actor=f"human:{editor}",
                subject_id=obligation_id,
                reason=f"edited by {editor}",
                payload={"before": before, "after": after},
            )

    def approve_obligations(
        self,
        run_id: str,
        approve: list[str],
        approver: str,
        *,
        reject: list[str] | None = None,
    ) -> None:
        """Human approval: approved obligations become tasks on the next tick; the rest are rejected or stay
        pending (and are listed as not dispatched)."""
        self._human_only("approve_obligations")
        if self.run_state(run_id) != "AWAITING_OBLIGATION_APPROVAL":
            raise RunStateError(f"run is {self.run_state(run_id)}, not awaiting approval")
        holders = {
            json.loads(r["payload_json"]).get("holder")
            for r in self.conn.execute(
                "SELECT payload_json FROM events WHERE run_id = ? AND to_state = 'LEASED'", (run_id,)
            )
        }
        if not approver.strip() or approver.startswith(("task:", "controller")) or approver in holders:
            raise ControllerError(f"approver {approver!r} is not a valid human identity (I3: no self-approval)")
        reject = reject or []
        pending = {o["obligation_id"] for o in self.pending_obligations(run_id)}
        bad = sorted((set(approve) | set(reject)) - pending)
        if bad:
            raise ControllerError(f"not pending in this run: {bad}")
        if set(approve) & set(reject):
            raise ControllerError("an obligation cannot be both approved and rejected")
        waiting = [t for t in self.tasks(run_id) if t["state"] == "WAITING_FOR_APPROVAL"]
        actor = f"human:{approver}"
        with self._txn() as conn:
            for oid, status in [(o, "open") for o in approve] + [(o, "rejected") for o in reject]:
                conn.execute("UPDATE obligations SET status = ? WHERE obligation_id = ?", (status, oid))
                events.append(
                    conn,
                    run_id=run_id,
                    type="obligation.approved" if status == "open" else "obligation.rejected",
                    actor=actor,
                    subject_id=oid,
                    reason=f"{status} by {approver}",
                )
            record = canonical_json({"approved": sorted(approve), "rejected": sorted(reject), "approver": approver})
            for t in waiting:
                digest = self.artifacts.put(conn, record, media_type="application/json", produced_by_task=t["task_id"])
                ev = events.append(
                    conn,
                    run_id=run_id,
                    type="task.result_committed",
                    actor=actor,
                    subject_id=t["task_id"],
                    reason="approval recorded",
                    payload={"artifact": digest, "kind": "candidate"},
                )
                conn.execute(
                    "INSERT INTO task_results (task_id, input_revision, artifact_digest, kind, committed_event)"
                    " VALUES (?,?,?,?,?)",
                    (t["task_id"], t["input_revision"], digest, "candidate", ev.seq),
                )
                self._task_transition(t["task_id"], "COMPLETED", f"approved by {approver}")
            self._run_transition(run_id, "RUNNING", f"obligations approved by {approver}")
        self.tick(run_id)
