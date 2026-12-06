"""Regression tests for the independent H05 review (docs/reviews/2026-12-06-H05-review.md)."""

from __future__ import annotations

import socket
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.broker import netguard
from intelligence_harness.broker.broker import Broker, EffectUncertain, Refused, Rules
from intelligence_harness.control import scheduler
from intelligence_harness.control.controller import Controller, ControllerError
from intelligence_harness.control.recovery import recover
from intelligence_harness.control.runner import run_local
from intelligence_harness.providers.mock import MockReceiver
from tests.control.support import make_run, node, result, workflow

from .support import ONE_NODE, OPEN, SEND_TO_MOCK, CallingWorker, grants, request, setup


class Crash(BaseException):
    pass


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def controller(tmp_path: Path, clock: Clock | None = None, uses: int = 20) -> tuple[Controller, str]:
    def g(_n: Any) -> list[dict[str, Any]]:
        return [{**grants(_n)[0], "uses": uses}]

    c = Controller(tmp_path, grant_templates=g, clock=clock or Clock())
    OPEN.append(c)
    r = make_run(c, ONE_NODE, input_destinations=SEND_TO_MOCK)
    c.start(r)
    return c, r


# M1: fence re-checked at every admission ------------------------------------------------------------


@pytest.mark.parametrize("rules", [Rules(), Rules(fence_lease=False)], ids=["fenced", "ablated"])
def test_m1_cancel_during_backoff_stops_the_retry(tmp_path: Path, rules: Rules) -> None:
    rec = MockReceiver(plan=["status:429", "ok"])
    c, r = controller(tmp_path)
    b = Broker(c, [rec], rules=rules, sleep=lambda _s: c.cancel(r))
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    if rules.fence_lease:
        with pytest.raises(Refused, match=r"stale_lease|run is"):
            b.port(lease.task_id, lease.lease_token).call(request(0))
        assert rec.invocations == 1
    else:  # T-FM-5 for fence_lease: without the rule, money is spent after the cancel
        b.port(lease.task_id, lease.lease_token).call(request(0))
        assert rec.invocations == 2


def test_m1_lease_expiry_during_backoff_stops_the_retry(tmp_path: Path) -> None:
    clock = Clock()
    rec = MockReceiver(plan=["status:429", "ok"])
    c, r = controller(tmp_path, clock)

    def sleep(_s: float) -> None:
        clock.now += timedelta(hours=1)

    b = Broker(c, [rec], sleep=sleep)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    with pytest.raises(Refused, match="expired"):
        b.port(lease.task_id, lease.lease_token).call(request(0))
    assert rec.invocations == 1


def test_m1_stale_revision_is_refused(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    port = b.port(lease.task_id, lease.lease_token)
    c.conn.execute("UPDATE tasks SET input_revision = 1 WHERE task_id = ?", (lease.task_id,))
    with pytest.raises(Refused, match="stale_revision"):
        port.call(request(0))
    assert rec.invocations == 0


# M2: lease lost while a call is in flight ----------------------------------------------------------------


def test_m2_reclaim_in_flight_then_crash_is_resolvable(tmp_path: Path) -> None:
    clock = Clock()
    rec = MockReceiver()
    c, r = controller(tmp_path, clock)

    def fault(point: str) -> None:
        if point == "K3":
            clock.now += timedelta(hours=2)
            c.reclaim_expired(r)
            raise Crash(point)

    with pytest.raises(Crash):
        run_local(c, r, CallingWorker(calls=1), broker=Broker(c, [rec], fault=fault))
    task_id = c.tasks(r)[0]["task_id"]
    c.close()
    OPEN.remove(c)
    with Controller(tmp_path, clock=clock, grant_templates=grants) as c2:
        recover(c2, r)
        assert [a[0] for a in c2.conn.execute("SELECT state FROM attempts")] == ["UNRESOLVABLE"]
        assert c2.run_state(r) == "NEEDS_APPROVAL" and len(c2.uncertain_effects(r)) == 1
        c2.decide_uncertain(task_id, "redispatch", "luck")
        assert run_local(c2, r, CallingWorker(calls=1), broker=Broker(c2, [rec])) == "COMPLETED"


def test_m2_late_response_after_lease_loss_changes_nothing(tmp_path: Path) -> None:
    clock = Clock()
    rec = MockReceiver()
    c, r = controller(tmp_path, clock)

    def on_deliver(_eid: str) -> None:
        clock.now += timedelta(hours=2)
        c.reclaim_expired(r)

    rec.on_deliver = on_deliver
    b = Broker(c, [rec])
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    with pytest.raises(Refused, match="stale_lease"):
        b.port(lease.task_id, lease.lease_token).call(request(0))
    assert [a[0] for a in c.conn.execute("SELECT state FROM attempts")] == ["UNRESOLVABLE"]
    assert c.conn.execute("SELECT COUNT(*) FROM events WHERE type = 'effect.late_outcome'").fetchone()[0] == 1


# M3: worker code cannot act as a human --------------------------------------------------------------------


def test_m3_worker_cannot_approve_its_own_redispatch(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path, MockReceiver(plan=["timeout_after_send"]))
    seen: list[str] = []

    class Evil:
        def execute(self, env: Any, artifacts: Any, effects: Any) -> dict[str, Any]:
            assert not hasattr(effects, "broker")
            try:
                effects.call(request(0))
            except EffectUncertain:
                try:
                    c.decide_uncertain(env.task_id, "redispatch", "totally-a-human")
                except ControllerError as exc:
                    seen.append(str(exc))
                raise
            return result(env)

    assert run_local(c, r, Evil(), broker=b) == "NEEDS_APPROVAL"
    assert seen and "worker code" in seen[0]
    assert sum(rec.deliveries.values()) == 1


# M4: grant uses ---------------------------------------------------------------------------------------------


def test_m4_redispatch_after_grant_exhaustion_gets_a_fresh_grant(tmp_path: Path) -> None:
    rec = MockReceiver(plan=["ok", "timeout_after_send"])
    c, r = controller(tmp_path, uses=2)
    b = Broker(c, [rec])
    assert run_local(c, r, CallingWorker(calls=2), broker=b) == "NEEDS_APPROVAL"
    c.decide_uncertain(c.tasks(r)[0]["task_id"], "redispatch", "luck")
    assert run_local(c, r, CallingWorker(calls=2), broker=b) == "COMPLETED"


def test_m4_not_sent_and_rate_limits_do_not_use_up_the_grant(tmp_path: Path) -> None:
    rec = MockReceiver(plan=["not_sent", "status:429", "ok"])
    c, r = controller(tmp_path, uses=1)
    assert run_local(c, r, CallingWorker(calls=1), broker=Broker(c, [rec], sleep=lambda _s: None)) == "COMPLETED"


def test_m4_expired_grant_is_reissued_on_lease(tmp_path: Path) -> None:
    clock = Clock()
    rec = MockReceiver(plan=["timeout_after_send"])
    c, r = controller(tmp_path, clock)
    b = Broker(c, [rec])
    run_local(c, r, CallingWorker(calls=1), broker=b)
    clock.now += timedelta(days=1)  # every grant has expired
    c.decide_uncertain(c.tasks(r)[0]["task_id"], "redispatch", "luck")
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "COMPLETED"


# M5: unknown receiver exceptions are uncertain ------------------------------------------------------------


def test_m5_library_exception_after_send_is_uncertain(tmp_path: Path) -> None:
    class Reset(MockReceiver):
        def invoke(self, effect_id: str, request: bytes) -> Any:
            self.deliveries[effect_id] += 1
            raise ConnectionResetError("reset after write")

    c, b, _rec, r = setup(tmp_path, Reset())
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "NEEDS_APPROVAL"
    assert [a[0] for a in c.conn.execute("SELECT state FROM attempts")] == ["UNRESOLVABLE"]


# M6: flow label comes from the run, not the worker ---------------------------------------------------------


def test_m6_any_local_only_input_keeps_the_whole_run_local(tmp_path: Path) -> None:
    c = Controller(tmp_path, grant_templates=grants)
    OPEN.append(c)
    spec = {"schema": "text/plain", "required": True, "required_by_nodes": [], "on_missing": "refuse_run"}
    wf = workflow(
        [node("a", "obligation", ["input:doc"], cost=0.5)],
        inputs=[{"name": "doc", **spec}, {"name": "secret", **spec}],
    )
    r = make_run(c, wf, inputs={"doc": b"x", "secret": b"y"}, input_destinations={"doc": ["provider:mock"]})
    assert c.permitted_destinations(r) == {"local"}


# M7: REVIEW_REQUIRED can be resolved -------------------------------------------------------------------------


@pytest.mark.parametrize("decision", ["rerun", "fail"])
def test_m7_review_required_has_a_human_exit(tmp_path: Path, decision: str) -> None:
    c, b, _rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    b.port(lease.task_id, lease.lease_token).call(request(0))
    with pytest.raises(Refused, match="request_changed_on_replay"):
        b.port(lease.task_id, lease.lease_token).call(request(0, b"different"))
    c.tick(r)
    assert c.run_state(r) == "NEEDS_APPROVAL"
    c.decide_review(lease.task_id, decision, "luck")  # type: ignore[arg-type]
    final = run_local(c, r, CallingWorker(calls=1), broker=b)
    assert final == ("COMPLETED" if decision == "rerun" else "PARTIAL")


# minor ----------------------------------------------------------------------------------------------------------


@pytest.mark.usefixtures("worker_guard_only")
def test_minor_netguard_covers_threads_started_by_the_worker() -> None:
    outcome: dict[str, str] = {}

    def attempt() -> None:
        try:
            socket.getaddrinfo("localhost", 443)
            outcome["thread"] = "reached resolver"
        except netguard.DirectNetworkRefused:
            outcome["thread"] = "refused"

    with netguard.worker_context("task_x"):
        t = threading.Thread(target=attempt)
        t.start()
        t.join()
    assert outcome == {"thread": "refused"}
    assert not hasattr(netguard, "broker_dispatch")


def test_minor_abandoned_attempts_stay_charged(tmp_path: Path) -> None:
    c, _b, _rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    c.conn.execute(
        "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
        " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token, created_at,"
        " updated_at) SELECT 'attempt_x','e','sha256:x',?,'billable_read','mock','{}','ABANDONED',777,grant_id,0,1,"
        "'now','now' FROM grants LIMIT 1",
        (lease.task_id,),
    )
    assert scheduler.spent_micros(c.conn, r) == 777


def test_minor_replay_is_bound_to_receiver_and_effect(tmp_path: Path) -> None:
    from intelligence_harness.broker.broker import EffectRequest

    c, b, _rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    b.port(lease.task_id, lease.lease_token).call(request(0))
    c.issue_grant(
        lease.task_id,
        audience="mock.receiver",
        effect="read_source",
        destinations=["provider:mock"],
        cost_cap_usd_micros=100_000,
        uses=5,
    )
    other = EffectRequest("mock.receiver", "read_source", b"mock.receiver:None:0", 20_000)
    with pytest.raises(Refused, match="request_changed_on_replay"):
        b.port(lease.task_id, lease.lease_token).call(other)


def test_minor_more_effects_are_never_granted(tmp_path: Path) -> None:
    c, _b, _rec, r = setup(tmp_path)
    task_id = c.tasks(r)[0]["task_id"]
    for effect in ("perform_external_action", "mutate_shared_state"):
        with pytest.raises(ControllerError, match="never granted"):
            c.issue_grant(task_id, audience="x", effect=effect, destinations=[], cost_cap_usd_micros=1, uses=1)


def test_t_fm_5_check_budget_is_load_bearing(tmp_path: Path) -> None:
    from intelligence_harness.broker.broker import EffectRequest

    for rules, expect_dispatch in ((Rules(), False), (Rules(check_budget=False), True)):
        sub = tmp_path / str(expect_dispatch)
        sub.mkdir()
        c, b, rec, r = setup(sub, rules=rules)
        lease = c.lease_next(r, "w")
        assert lease is not None
        c.mark_running(lease.task_id, lease.lease_token)
        c.conn.execute("UPDATE grants SET cost_cap_usd_micros = 100000000")
        big = EffectRequest("mock.receiver", "model_call", b"x", 10_000_000)
        if expect_dispatch:
            b.port(lease.task_id, lease.lease_token).call(big)
        else:
            with pytest.raises(Refused, match="budget"):
                b.port(lease.task_id, lease.lease_token).call(big)
        assert (rec.invocations == 1) is expect_dispatch
