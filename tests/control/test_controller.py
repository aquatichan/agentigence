"""Controller behaviour and H04 acceptance tests: T-INV-1, T-INV-2, T-LEASE-1, T-CAN-1 (H04 part)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.control.compile import CompileError, lock_for
from intelligence_harness.control.controller import Controller, ControllerError, RunStateError
from intelligence_harness.control.envelope import TaskEnvelope
from intelligence_harness.control.runner import run_local
from intelligence_harness.store import events
from tests.control.support import (
    BRIEF,
    GRANT_SQL,
    LINEAR,
    MockWorker,
    make_run,
    new_controller,
    node,
    result,
    states_by_node,
    workflow,
)


def _events(ctrl: Controller, run_id: str, type_: str) -> list[events.EventRecord]:
    return [e for e in events.list_events(ctrl.conn, run_id) if e.type == type_]


def test_linear_run_completes_and_every_completed_task_has_a_result(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        worker = MockWorker()
        assert run_local(ctrl, run, worker) == "COMPLETED"
        assert worker.calls == ["prepare", "analyse", "review", "render"]
        for t in ctrl.tasks(run):
            assert t["state"] == "COMPLETED"
            assert ctrl.conn.execute("SELECT 1 FROM task_results WHERE task_id=?", (t["task_id"],)).fetchone()
        assert events.verify_chain(ctrl.conn, run) is None


def test_create_run_refuses_missing_and_unknown_inputs(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        with pytest.raises(CompileError, match=r"missing \['doc'\]"):
            ctrl.create_run(LINEAR, lock_for(LINEAR), {})
        with pytest.raises(CompileError, match=r"unknown \['extra'\]"):
            ctrl.create_run(LINEAR, lock_for(LINEAR), {"doc": b"x", "extra": b"y"})
        assert ctrl.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0  # atomic: nothing half-created


def test_brief_fans_out_over_approved_claims_and_needs_gates(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, BRIEF)
        ctrl.start(run)
        assert run_local(ctrl, run, MockWorker(claims=3)) == "AWAITING_OBLIGATION_APPROVAL"
        pending = ctrl.pending_obligations(run)
        assert len(pending) == 3
        assert "locate_passages" not in states_by_node(ctrl, run)  # nothing dispatched before approval
        ids = [p["obligation_id"] for p in pending]
        ctrl.approve_obligations(run, ids[:2], "luck", reject=ids[2:])
        assert run_local(ctrl, run, MockWorker()) == "PARTIAL"  # no gate engine yet (H06): never COMPLETED
        by_node = states_by_node(ctrl, run)
        for keyed in ("locate_passages", "deterministic_checks", "semantic_support", "counterexamples"):
            assert by_node[keyed] == ["COMPLETED", "COMPLETED"], keyed
        for single in ("join_evidence", "propose_resolutions", "render_brief", "anchor_check"):
            assert by_node[single] == ["COMPLETED"], single
        final = _events(ctrl, run, "run.transition")[-1]
        assert final.to_state == "PARTIAL" and "gates not evaluated" in final.reason


def test_brief_completes_when_gates_pass(tmp_path: Path) -> None:
    with new_controller(tmp_path, gate_evaluator=lambda run, g: "pass") as ctrl:
        run = make_run(ctrl, BRIEF)
        ctrl.start(run)
        run_local(ctrl, run, MockWorker(claims=1))
        ctrl.approve_obligations(run, [p["obligation_id"] for p in ctrl.pending_obligations(run)], "luck")
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"


def test_zero_approved_claims_skips_the_fan_out(tmp_path: Path) -> None:
    with new_controller(tmp_path, gate_evaluator=lambda run, g: "pass") as ctrl:
        run = make_run(ctrl, BRIEF)
        ctrl.start(run)
        run_local(ctrl, run, MockWorker(claims=2))
        ctrl.approve_obligations(run, [], "luck", reject=[p["obligation_id"] for p in ctrl.pending_obligations(run)])
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"
        assert states_by_node(ctrl, run)["locate_passages"] == ["SKIPPED"]


def test_approval_validation(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, BRIEF)
        with pytest.raises(RunStateError):
            ctrl.approve_obligations(run, [], "luck")
        ctrl.start(run)
        run_local(ctrl, run, MockWorker(claims=1))
        oid = ctrl.pending_obligations(run)[0]["obligation_id"]
        with pytest.raises(ControllerError, match="not pending"):
            ctrl.approve_obligations(run, ["obl_01JF0000000000000000000000"], "luck")
        with pytest.raises(ControllerError, match="both approved and rejected"):
            ctrl.approve_obligations(run, [oid], "luck", reject=[oid])


# ---------------------------------------------------------------- T-INV-1 / T-INV-2


@pytest.mark.parametrize("extra", [{"next_tasks": [{"node_id": "x"}]}, {"edges": [["a", "b"]]}])
def test_t_inv_1_worker_cannot_add_tasks_or_edges(tmp_path: Path, extra: dict[str, Any]) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        worker = MockWorker(overrides={"analyse": lambda env: {**result(env), **extra}})
        state = run_local(ctrl, run, worker)
        tasks_after = {t["node_id"] for t in ctrl.tasks(run)}
        assert tasks_after == {"prepare", "analyse", "review", "render"}  # graph unchanged
        rejected = _events(ctrl, run, "task.result_rejected")
        assert len(rejected) == 1 and any(next(iter(extra)) in p for p in rejected[0].payload["problems"])
        assert states_by_node(ctrl, run)["analyse"] == ["FAILED"]  # nothing from the envelope was applied
        assert state == "PARTIAL"


def test_t_inv_1_proposed_obligations_are_queued_not_dispatched(tmp_path: Path) -> None:
    proposals = [
        {
            "predicate": "passage_supports_claim",
            "parameters": {"claim_text": "late"},
            "scope": {"level": "domain", "subject": "s", "time_window": None, "parent_scope_id": None},
        },
        {
            "predicate": "publish_to_twitter",
            "parameters": {},
            "scope": {"level": "global", "subject": "s", "time_window": None, "parent_scope_id": None},
        },
    ]
    with new_controller(tmp_path, gate_evaluator=lambda run, g: "pass") as ctrl:
        run = make_run(ctrl, BRIEF)
        ctrl.start(run)
        run_local(ctrl, run, MockWorker(claims=1))
        ctrl.approve_obligations(run, [p["obligation_id"] for p in ctrl.pending_obligations(run)], "luck")
        worker = MockWorker(overrides={"counterexamples": lambda env: result(env, proposed_obligations=proposals)})
        run_local(ctrl, run, worker)
        rows = {r["predicate"]: r for r in ctrl.conn.execute("SELECT * FROM obligations WHERE run_id=?", (run,))}
        assert rows["publish_to_twitter"]["status"] == "capability_gap"
        assert ctrl.conn.execute("SELECT COUNT(*) FROM capability_gaps").fetchone()[0] == 1
        late = [
            r
            for r in ctrl.conn.execute(
                "SELECT * FROM obligations WHERE run_id=? AND origin='proposed_by_producer' AND status=?",
                (run, "proposed_pending_approval"),
            )
        ]
        assert len(late) == 1 and '"tainted_by_untrusted": true' in late[0]["flow_label_json"]
        assert len(states_by_node(ctrl, run)["locate_passages"]) == 1  # the late proposal never became a task


def test_t_inv_2_worker_cannot_self_accept(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        worker = MockWorker(overrides={"analyse": lambda env: {**result(env), "accepted": True}})
        run_local(ctrl, run, worker)
        rejected = _events(ctrl, run, "task.result_rejected")
        assert rejected and any("accepted" in p for p in rejected[0].payload["problems"])
        assert states_by_node(ctrl, run)["analyse"] == ["FAILED"]


def test_envelope_naming_another_task_is_rejected(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        ctrl.mark_running(lease.task_id, lease.lease_token)
        forged = {**result(lease.envelope), "task_id": "task_01JF0000000000000000000000"}
        outcome = ctrl.commit_result(lease.task_id, lease.lease_token, forged)
        assert outcome.status == "rejected"
        assert ctrl._task(lease.task_id)["state"] == "RUNNING"


# ---------------------------------------------------------------- leases


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def test_t_lease_1_late_result_with_stale_token_is_recorded_not_committed(tmp_path: Path) -> None:
    clock = Clock()
    with new_controller(tmp_path, clock=clock) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        first = ctrl.lease_next(run, "slow-worker")
        assert first is not None
        ctrl.mark_running(first.task_id, first.lease_token)
        clock.now += timedelta(seconds=60 + 31)  # max_wall_seconds + grace
        ctrl.tick(run)
        assert ctrl._task(first.task_id)["state"] == "READY"
        second = ctrl.lease_next(run, "fresh-worker")
        assert second is not None and second.task_id == first.task_id
        assert second.lease_token == first.lease_token + 2  # bumped on reclaim and on the new lease
        ctrl.mark_running(second.task_id, second.lease_token)
        late = ctrl.commit_result(first.task_id, first.lease_token, result(first.envelope))
        assert late.status == "rejected" and late.reason == "stale lease token"
        assert late.artifact_digest is not None  # recorded
        assert (
            ctrl.conn.execute("SELECT COUNT(*) FROM task_results WHERE task_id=?", (first.task_id,)).fetchone()[0] == 0
        )
        ok = ctrl.commit_result(second.task_id, second.lease_token, result(second.envelope))
        assert ok.status == "committed"


def test_mark_running_requires_current_token(tmp_path: Path) -> None:
    from intelligence_harness.store.repo import StaleStateError

    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        with pytest.raises(StaleStateError, match="not current"):
            ctrl.mark_running(lease.task_id, lease.lease_token - 1)


def test_t_can_1_cancel_fences_new_leases_and_late_results(tmp_path: Path) -> None:
    """H04 part of T-CAN-1. 'Charge kept' needs the effect ledger and is tested in H05."""
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        ctrl.mark_running(lease.task_id, lease.lease_token)
        ctrl.cancel(run)
        assert ctrl.run_state(run) == "CANCELLED"
        assert ctrl.lease_next(run, "w") is None
        late = ctrl.commit_result(lease.task_id, lease.lease_token, result(lease.envelope))
        assert late.status == "rejected"
        assert all(t["state"] in {"CANCELLED", "COMPLETED"} for t in ctrl.tasks(run))
        assert (
            ctrl.conn.execute("SELECT COUNT(*) FROM task_results WHERE task_id=?", (lease.task_id,)).fetchone()[0] == 0
        )


def test_pause_blocks_leases_and_resume_restores(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        ctrl.pause(run)
        assert ctrl.lease_next(run, "w") is None
        ctrl.resume(run)
        assert ctrl.run_state(run) == "RUNNING"
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"


# ---------------------------------------------------------------- scheduler


def _wide(n: int, verification: int = 0) -> bytes:
    nodes = [node("root", "deterministic", ["input:doc"], cost=0, on_failure="fail_run")]
    nodes += [node(f"w{i}", "obligation", ["root"], cost=0.1) for i in range(n)]
    nodes += [
        node(f"v{i}", "obligation", ["root"], cost=0.1, context_policy="zero_context") for i in range(verification)
    ]
    nodes.append(node("join", "join", [x["id"] for x in nodes[1:]], cost=0))
    return workflow(nodes)


def test_concurrency_cap_and_verification_first(tmp_path: Path) -> None:
    wf = _wide(4, verification=2)
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, wf)
        ctrl.start(run)
        root = ctrl.lease_next(run, "w")
        assert root is not None
        ctrl.mark_running(root.task_id, root.lease_token)
        ctrl.commit_result(root.task_id, root.lease_token, result(root.envelope))
        leased = [ctrl.lease_next(run, "w") for _ in range(4)]
        names = [lease.envelope.node_id for lease in leased if lease is not None]
        assert names == ["v0", "v1", "w0"]  # verification first; cap 3 stops the 4th
        assert leased[3] is None


def test_concurrency_limits_validated(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Controller(tmp_path, concurrency=9)


def test_budget_headroom_reserves_verification(tmp_path: Path) -> None:
    wf = _wide(1, verification=1)
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, wf)  # budget $2.00, work cap $1.40
        ctrl.start(run)
        root = ctrl.lease_next(run, "w")
        assert root is not None
        ctrl.mark_running(root.task_id, root.lease_token)
        ctrl.commit_result(root.task_id, root.lease_token, result(root.envelope))
        # simulate $1.35 already settled by an earlier task (the broker writes these from H05)
        ctrl.conn.execute(GRANT_SQL)
        ctrl.conn.execute(
            "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
            " receiver_dedup_json, state, reservation_usd_micros, settled_usd_micros, grant_id, policy_revision,"
            " lease_token, created_at, updated_at) VALUES ('attempt_1','sha256:x','sha256:x',?,'billable_read','mock',"
            " '{}','SETTLED',1350000,1350000,'grant_1',0,1,'now','now')",
            (root.task_id,),
        )
        lease = ctrl.lease_next(run, "w")
        assert lease is not None and lease.envelope.node_id == "v0"
        assert ctrl.lease_next(run, "w") is None  # w0 would push work past $1.40


# ---------------------------------------------------------------- failure policies


def _failing(nodes_failing: set[str]) -> MockWorker:
    return MockWorker(overrides={n: (lambda env: result(env, kind="failure")) for n in nodes_failing})


def test_fail_run_node_fails_the_run_and_cancels_the_rest(tmp_path: Path) -> None:
    wf = workflow(
        [
            node("a", "obligation", ["input:doc"], on_failure="fail_run"),
            node("b", "obligation", ["a"]),
        ]
    )
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, wf)
        ctrl.start(run)
        assert run_local(ctrl, run, _failing({"a"})) == "FAILED"
        assert states_by_node(ctrl, run) == {"a": ["FAILED"], "b": ["CANCELLED"]}


def test_mark_partial_skips_dependents_and_ends_partial(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        assert run_local(ctrl, run, _failing({"analyse"})) == "PARTIAL"
        by = states_by_node(ctrl, run)
        assert by["analyse"] == ["FAILED"] and by["review"] == ["SKIPPED"] and by["render"] == ["SKIPPED"]


def test_retry_once_retries_a_proven_non_dispatch_once(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], on_failure="retry_once")])
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, wf)
        ctrl.start(run)
        worker = _failing({"a"})
        assert run_local(ctrl, run, worker) == "PARTIAL"
        assert worker.calls == ["a", "a"]  # one retry, then FAILED


def test_retry_once_never_retries_after_an_ambiguous_dispatch(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], on_failure="retry_once")])
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl, wf)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        ctrl.mark_running(lease.task_id, lease.lease_token)
        ctrl.conn.execute(GRANT_SQL)
        ctrl.conn.execute(
            "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
            " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token, created_at,"
            " updated_at) VALUES ('attempt_1','sha256:x','sha256:x',?,'billable_read','mock','{}','UNCERTAIN',1,"
            " 'grant_1',0,1,'now','now')",
            (lease.task_id,),
        )
        assert ctrl.fail_task(lease.task_id, lease.lease_token, "timeout") == "failed"


def test_worker_exception_is_a_task_failure(tmp_path: Path) -> None:
    def boom(env: TaskEnvelope) -> dict[str, Any]:
        raise RuntimeError("model went away")

    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        assert run_local(ctrl, run, MockWorker(overrides={"analyse": boom})) == "PARTIAL"
        assert ctrl.fail_task(ctrl.tasks(run)[1]["task_id"], 99, "late") == "rejected"


def test_controller_reopens_and_recompiles_from_stored_artifacts(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
    with new_controller(tmp_path) as ctrl:
        assert ctrl.graph(run).workflow_id == "test/linear"
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"


def test_sealed_lane_variant_runs_both_lanes_per_claim(tmp_path: Path) -> None:
    from tests.control.support import ROOT

    wf = (ROOT / "spec" / "workflows" / "sealed-lane-variant.workflow.json").read_bytes()
    with new_controller(tmp_path, gate_evaluator=lambda run, g: "pass") as ctrl:
        run = ctrl.create_run(wf, lock_for(wf), {"draft": b"d", "sources": b"[]"})
        ctrl.start(run)
        run_local(ctrl, run, MockWorker(claims=2))
        ctrl.approve_obligations(run, [p["obligation_id"] for p in ctrl.pending_obligations(run)], "luck")
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"
        by = states_by_node(ctrl, run)
        assert len(by["locate_passages"]) == 2 and len(by["locate_passages_blind"]) == 2
        assert len(by["deterministic_checks"]) == 2


def test_recover_twice_is_idempotent(tmp_path: Path) -> None:
    from intelligence_harness.control.recovery import recover

    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        first = recover(ctrl, run)
        second = recover(ctrl, run)
        assert first.reset_to_ready == [lease.task_id] and second.reset_to_ready == []
        assert run_local(ctrl, run, MockWorker()) == "COMPLETED"
