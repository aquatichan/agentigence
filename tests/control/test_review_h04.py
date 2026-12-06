"""Regression tests for the independent H04 review (docs/reviews/2026-12-06-H04-review.md).

Each test names the finding it pins. All but three failed on commit 8e350dd; the three that passed
there (UNCERTAIN refusal, NOT_SENT and REFUSED retries) are controls for behaviour that was already right.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.control import scheduler
from intelligence_harness.control.compile import compile_workflow, lock_for
from intelligence_harness.control.controller import ControllerError
from intelligence_harness.control.envelope import TaskEnvelope
from intelligence_harness.control.recovery import recover
from intelligence_harness.control.runner import run_local
from intelligence_harness.core.ids import new_id

from .support import BRIEF, GRANT_SQL, MockWorker, make_run, new_controller, node, result, states_by_node, workflow

ATTEMPT_SQL = (
    "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
    " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token, created_at,"
    " updated_at) VALUES (?,?,'sha256:x',?,'billable_read','mock','{}',?,?,'grant_1',0,1,'now','now')"
)


def fail(env: TaskEnvelope) -> dict[str, Any]:
    return result(env, kind="failure")


def approve_all(c: Any, run_id: str) -> None:
    c.approve_obligations(run_id, [o["obligation_id"] for o in c.pending_obligations(run_id)], "luck")


# M1 ---------------------------------------------------------------------------------------------


def test_m1_leaf_fail_run_node_fails_the_run(tmp_path: Path) -> None:
    wf = workflow(
        [node("a", "obligation", ["input:doc"]), node("b", "obligation", ["input:doc"], on_failure="fail_run")]
    )
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        assert run_local(c, r, MockWorker(overrides={"b": fail})) == "FAILED"


def test_m1_fail_run_cancels_sibling_branches_immediately(tmp_path: Path) -> None:
    wf = workflow(
        [
            node("a", "obligation", ["input:doc"], on_failure="fail_run"),
            node("b", "obligation", ["input:doc"]),
            node("c", "obligation", ["b"]),
        ]
    )
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        first = c.lease_next(r, "w")
        assert first is not None and c._task(first.task_id)["node_id"] == "a"
        c.mark_running(first.task_id, first.lease_token)
        assert c.fail_task(first.task_id, first.lease_token, "boom") == "failed"
        assert c.run_state(r) == "FAILED"
        assert states_by_node(c, r)["b"] == ["CANCELLED"]
        assert c.lease_next(r, "w") is None


def test_m1_brief_anchor_check_failure_fails_the_run(tmp_path: Path) -> None:
    with new_controller(tmp_path, gate_evaluator=lambda r, g: "pass") as c:
        r = make_run(c, BRIEF)
        c.start(r)
        run_local(c, r, MockWorker(claims=1))
        approve_all(c, r)
        assert run_local(c, r, MockWorker(overrides={"anchor_check": fail})) == "FAILED"


# M2 ---------------------------------------------------------------------------------------------


def test_m2_skipped_human_node_does_not_wedge_the_run(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"]), node("h", "human", ["a"]), node("e", "obligation", ["h"])])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        assert run_local(c, r, MockWorker(overrides={"a": fail})) == "PARTIAL"
        by_node = states_by_node(c, r)
        assert by_node == {"a": ["FAILED"], "h": ["SKIPPED"], "e": ["SKIPPED"]}
        reasons = {t["node_id"]: t["skip_reason"] for t in c.tasks(r)}
        assert reasons["e"] == "upstream h skipped"


# M3 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("attempt_state", ["UNRESOLVABLE", "ACKNOWLEDGED", "SETTLED", "RESERVED", "UNCERTAIN"])
def test_m3_retry_once_refused_without_proven_non_dispatch(tmp_path: Path, attempt_state: str) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], on_failure="retry_once")])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        c.conn.execute(GRANT_SQL)
        c.conn.execute(ATTEMPT_SQL, ("attempt_1", "sha256:x", lease.task_id, attempt_state, 100))
        assert c.fail_task(lease.task_id, lease.lease_token, "timeout") == "failed"


@pytest.mark.parametrize("attempt_state", ["NOT_SENT", "REFUSED"])
def test_m3_retry_once_allowed_after_non_dispatch(tmp_path: Path, attempt_state: str) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], on_failure="retry_once")])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        c.conn.execute(GRANT_SQL)
        c.conn.execute(ATTEMPT_SQL, ("attempt_1", "sha256:x", lease.task_id, attempt_state, 100))
        assert c.fail_task(lease.task_id, lease.lease_token, "dns failure") == "retrying"


def test_m3_lease_expiry_after_unresolvable_goes_uncertain(tmp_path: Path) -> None:
    clock = _Clock()
    wf = workflow([node("a", "obligation", ["input:doc"])])
    with new_controller(tmp_path, clock=clock) as c:
        r = make_run(c, wf)
        c.start(r)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        c.conn.execute(GRANT_SQL)
        c.conn.execute(ATTEMPT_SQL, ("attempt_1", "sha256:x", lease.task_id, "UNRESOLVABLE", 100))
        clock.now += timedelta(hours=1)
        c.tick(r)
        assert c._task(lease.task_id)["state"] == "UNCERTAIN"


# M4 ---------------------------------------------------------------------------------------------


def test_m4_unknown_target_node_is_a_capability_gap(tmp_path: Path) -> None:
    def extract(env: TaskEnvelope) -> dict[str, Any]:
        scope = {"level": "domain", "subject": "t", "time_window": None, "parent_scope_id": None}
        return result(
            env,
            proposed_obligations=[
                {
                    "predicate": "passage_supports_claim",
                    "parameters": {"claim_text": "x"},
                    "target_node": "nope",
                    "scope": scope,
                }
            ],
        )

    with new_controller(tmp_path, gate_evaluator=lambda r, g: "pass") as c:
        r = make_run(c, BRIEF)
        c.start(r)
        run_local(c, r, MockWorker(overrides={"extract_claims": extract}))
        assert c.pending_obligations(r) == []
        gap = c.conn.execute("SELECT reason FROM capability_gaps").fetchone()
        assert gap is not None and "target_node 'nope'" in gap["reason"]


def test_m4_approved_obligation_never_dispatched_makes_run_partial(tmp_path: Path) -> None:
    with new_controller(tmp_path, gate_evaluator=lambda r, g: "pass") as c:
        r = make_run(c, BRIEF)
        c.start(r)
        run_local(c, r, MockWorker(claims=1))
        # A row that bypassed validation (e.g. written by an older controller) with an unmatched target.
        scope = json.dumps({"level": "domain", "subject": "t", "time_window": None, "parent_scope_id": None})
        c.conn.execute(
            "INSERT INTO obligations (obligation_id, run_id, predicate, parameters_json, scope_json,"
            " acceptance_policy, origin, status, proposed_by_attempt, flow_label_json)"
            " VALUES (?,?,?,?,?,'', 'proposed_by_producer', 'proposed_pending_approval', NULL, '{}')",
            (new_id("obl"), r, "passage_supports_claim", json.dumps({"target_node": "nope"}), scope),
        )
        approve_all(c, r)
        assert run_local(c, r, MockWorker()) == "PARTIAL"
        row = c.conn.execute("SELECT reason FROM events WHERE subject_id = ? AND to_state = 'PARTIAL'", (r,)).fetchone()
        assert "never dispatched" in row["reason"]


# minor ------------------------------------------------------------------------------------------


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def test_m1_minor_result_after_lease_expiry_is_rejected(tmp_path: Path) -> None:
    clock = _Clock()
    wf = workflow([node("a", "obligation", ["input:doc"])])
    with new_controller(tmp_path, clock=clock) as c:
        r = make_run(c, wf)
        c.start(r)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        clock.now += timedelta(hours=1)
        out = c.commit_result(lease.task_id, lease.lease_token, result(lease.envelope))
        assert out.status == "rejected" and out.reason == "lease expired"
        assert c._task(lease.task_id)["state"] == "READY"


def test_m2_minor_concurrent_leases_stay_within_work_cap(tmp_path: Path) -> None:
    wf = workflow([node(f"w{i}", "obligation", ["input:doc"], cost=0.6) for i in range(3)])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        leases = [lease for lease in (c.lease_next(r, "w") for _ in range(3)) if lease is not None]
        total = sum(int(c._task(lease.task_id)["max_cost_usd_micros"]) for lease in leases)
        assert total <= scheduler.headroom(c.conn, r).work_cap
        assert len(leases) < 3


def test_m3_minor_non_object_result_fails_the_task(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"])])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        assert run_local(c, r, MockWorker(overrides={"a": lambda env: None})) == "PARTIAL"
        assert states_by_node(c, r)["a"] == ["FAILED"]


def test_m4_minor_recovery_voids_reservations(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"])])
    with new_controller(tmp_path) as c:
        r = make_run(c, wf)
        c.start(r)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        c.conn.execute(GRANT_SQL)
        c.conn.execute(ATTEMPT_SQL, ("attempt_1", "sha256:x", lease.task_id, "RESERVED", 90000))
        report = recover(c, r)
        assert report.reservations_voided == ["attempt_1"]
        assert c.conn.execute("SELECT state FROM attempts").fetchone()[0] == "NOT_SENT"
        assert scheduler.spent_micros(c.conn, r) == 0
        assert c._task(lease.task_id)["state"] == "READY"


def test_m5_minor_gate_inputs_default_to_verification() -> None:
    graph = compile_workflow(BRIEF, lock_for(BRIEF))
    assert graph.nodes["anchor_check"].budget_class == "verification"
    assert graph.nodes["join_evidence"].budget_class == "verification"


# nits -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("approver", ["", "  ", "task:tsk_x", "controller", "local"])
def test_nit_approver_must_be_a_human_identity(tmp_path: Path, approver: str) -> None:
    with new_controller(tmp_path) as c:
        r = make_run(c, BRIEF)
        c.start(r)
        run_local(c, r, MockWorker(claims=1), holder="local")
        # "local" was a lease holder in this run, so it cannot approve.
        with pytest.raises(ControllerError):
            c.approve_obligations(r, [o["obligation_id"] for o in c.pending_obligations(r)], approver)
