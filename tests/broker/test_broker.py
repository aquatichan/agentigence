"""Broker behaviour outside crashes: admission, outcomes, replay, fencing, budget, flow, network guard."""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.broker.broker import Broker, EffectRequest, Refused, effect_id
from intelligence_harness.broker.netguard import DirectNetworkRefused
from intelligence_harness.control import scheduler
from intelligence_harness.control.runner import run_local
from intelligence_harness.providers.base import ReceiverDedup
from intelligence_harness.providers.mock import MockReceiver
from tests.control.support import node, states_by_node, workflow

from .support import RESERVE, CallingWorker, request, setup


def attempts(c: Any) -> list[tuple[str, int | None]]:
    return [(r["state"], r["settled_usd_micros"]) for r in c.conn.execute("SELECT * FROM attempts ORDER BY rowid")]


def test_happy_path_settles_and_matches_receiver(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)
    assert run_local(c, r, CallingWorker(calls=2), broker=b) == "COMPLETED"
    assert attempts(c) == [("SETTLED", 10_000), ("SETTLED", 10_000)]
    assert scheduler.spent_micros(c.conn, r) == rec.billed_usd_micros == 20_000
    assert set(rec.deliveries.values()) == {1}


def test_effect_ids_are_distinct_per_call_and_stable_per_identity(tmp_path: Path) -> None:
    ids = {effect_id("run_1", "task_1", 0, seq, 0) for seq in range(3)}
    assert len(ids) == 3
    assert effect_id("run_1", "task_1", 0, 0, 0) == effect_id("run_1", "task_1", 0, 0, 0)
    assert effect_id("run_1", "task_1", 0, 0, 0) != effect_id("run_1", "task_2", 0, 0, 0)  # fan-out (ADR-015)
    assert effect_id("run_1", "task_1", 0, 0, 0) != effect_id("run_1", "task_1", 0, 0, 1)  # epoch (ADR-023)


def test_t_bud_1_reservation_over_budget_is_refused_before_dispatch(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    big = EffectRequest("mock.receiver", "model_call", b"x", max_cost_usd_micros=10_000_000)
    with pytest.raises(Refused, match="budget: task allowance"):
        b.port(lease.task_id, lease.lease_token).call(big)
    assert rec.invocations == 0
    assert attempts(c)[0][0] == "REFUSED"


def test_t_bud_2_work_cannot_spend_the_verification_reserve(tmp_path: Path) -> None:
    # Run budget $1.00, 30% reserved: work may hold at most $0.70. Two work tasks at $0.50 each.
    wf = workflow([node("a", "obligation", ["input:doc"], cost=0.5), node("b", "obligation", ["input:doc"], cost=0.5)])
    c, b, _rec, r = setup(tmp_path, wf=wf)
    leases = [c.lease_next(r, "w") for _ in range(2)]
    c.conn.execute("UPDATE grants SET cost_cap_usd_micros = 10000000")
    first = leases[0]
    assert first is not None
    c.mark_running(first.task_id, first.lease_token)
    port = b.port(first.task_id, first.lease_token)
    port.call(EffectRequest("mock.receiver", "model_call", b"1", 400_000))  # settles at 10_000
    c.conn.execute("UPDATE tasks SET max_cost_usd_micros = 100000000")  # isolate the run-level reserve rule
    room = scheduler.headroom(c.conn, r)
    left = room.work_cap - scheduler.spent_micros(c.conn, r)
    assert room.work_cap < room.budget
    with pytest.raises(Refused, match="run cap for work"):
        port.call(EffectRequest("mock.receiver", "model_call", b"2", left + 1))
    out = port.call(EffectRequest("mock.receiver", "model_call", b"3", left))
    assert out.status == 200


def test_t_bud_2_verification_task_may_use_the_reserve(tmp_path: Path) -> None:
    wf = workflow([node("v", "obligation", ["input:doc"], cost=0.9, budget_class="verification")])
    c, b, _rec, r = setup(tmp_path, wf=wf)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.conn.execute("UPDATE grants SET cost_cap_usd_micros = 10000000")
    c.mark_running(lease.task_id, lease.lease_token)
    out = b.port(lease.task_id, lease.lease_token).call(EffectRequest("mock.receiver", "model_call", b"1", 800_000))
    assert out.status == 200


def test_t_bud_3_timeout_after_send_is_unresolvable_charged_and_not_redispatched(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path, MockReceiver(plan=["timeout_after_send"]))
    state = run_local(c, r, CallingWorker(calls=1), broker=b)
    assert state == "NEEDS_APPROVAL"
    assert attempts(c) == [("UNRESOLVABLE", None)]
    assert scheduler.spent_micros(c.conn, r) == RESERVE
    assert sum(rec.deliveries.values()) == 1
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "NEEDS_APPROVAL"  # nothing is re-sent
    assert sum(rec.deliveries.values()) == 1
    assert c.uncertain_effects(r)[0]["state"] == "UNRESOLVABLE"


def test_human_redispatch_sends_once_more_under_a_new_effect_id(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path, MockReceiver(plan=["ok", "timeout_after_send"]))
    assert run_local(c, r, CallingWorker(calls=2), broker=b) == "NEEDS_APPROVAL"
    task_id = c.tasks(r)[0]["task_id"]
    c.decide_uncertain(task_id, "redispatch", "luck")
    assert run_local(c, r, CallingWorker(calls=2), broker=b) == "COMPLETED"
    assert max(rec.deliveries.values()) == 1  # every effect id delivered at most once
    assert sum(rec.deliveries.values()) == 3  # call 0 once (replayed later), call 1 twice under two ids
    states = [s for s, _ in attempts(c)]
    assert states == ["SETTLED", "UNRESOLVABLE", "SETTLED"]


def test_human_can_give_up_instead(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["timeout_after_send"]))
    run_local(c, r, CallingWorker(calls=1), broker=b)
    c.decide_uncertain(c.tasks(r)[0]["task_id"], "fail", "luck")
    assert c.run_state(r) == "PARTIAL"
    assert states_by_node(c, r)["a"] == ["FAILED"]


def test_not_sent_retries_once_with_a_fresh_reservation(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path, MockReceiver(plan=["not_sent"]))
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "COMPLETED"
    assert attempts(c) == [("NOT_SENT", 0), ("SETTLED", 10_000)]
    rows = list(c.conn.execute("SELECT effect_id FROM attempts"))
    assert rows[0][0] == rows[1][0]  # same effect id, new row (ADR-016 §2)
    assert scheduler.spent_micros(c.conn, r) == rec.billed_usd_micros


def test_not_sent_twice_is_refused(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["not_sent", "not_sent"]))
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "PARTIAL"
    assert [s for s, _ in attempts(c)] == ["NOT_SENT", "NOT_SENT"]


def test_rate_limit_settles_at_zero_and_advances_epoch(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["status:429", "ok"]))
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "COMPLETED"
    assert attempts(c) == [("SETTLED", 0), ("SETTLED", 10_000)]
    ids = [row[0] for row in c.conn.execute("SELECT effect_id FROM attempts ORDER BY rowid")]
    assert ids[0] != ids[1]


def test_rate_limit_exhaustion_is_refused(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["status:429"] * 3))
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "PARTIAL"
    assert len(attempts(c)) == 3


def test_4xx_settles_and_is_returned_to_the_worker(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["status:400"]))
    worker = CallingWorker(calls=1)
    run_local(c, r, worker, broker=b)
    assert worker.results[0].status == 400
    assert attempts(c) == [("SETTLED", 0)]


def test_5xx_is_uncertain(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["status:500"]))
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "NEEDS_APPROVAL"
    assert attempts(c) == [("UNRESOLVABLE", None)]


def test_retry_once_after_rate_limit_exhaustion_is_allowed(tmp_path: Path) -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], cost=0.5, on_failure="retry_once")])
    c, b, _rec, r = setup(tmp_path, MockReceiver(plan=["status:429"] * 3), wf=wf)
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "COMPLETED"


def test_replay_returns_recorded_response_without_dispatch(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    first = b.port(lease.task_id, lease.lease_token).call(request(0))
    again = b.port(lease.task_id, lease.lease_token).call(request(0))  # a fresh port restarts call_seq at 0
    assert again.replayed and again.body == first.body and rec.invocations == 1


def test_changed_request_on_replay_is_refused_and_needs_review(tmp_path: Path) -> None:
    c, b, _rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    b.port(lease.task_id, lease.lease_token).call(request(0))
    with pytest.raises(Refused, match="request_changed_on_replay"):
        b.port(lease.task_id, lease.lease_token).call(request(0, b"different"))
    assert c._task(lease.task_id)["state"] == "REVIEW_REQUIRED"
    c.tick(r)
    assert c.run_state(r) == "NEEDS_APPROVAL"


def test_stale_lease_cannot_spend(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    with pytest.raises(Refused, match="stale_lease"):
        b.port(lease.task_id, lease.lease_token + 1).call(request(0))
    c.cancel(r)
    with pytest.raises(Refused, match="stale_lease"):
        b.port(lease.task_id, lease.lease_token).call(request(0))
    assert rec.invocations == 0


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ("UPDATE grants SET principal = 'task_other'", "principal"),
        ("UPDATE grants SET uses_remaining = 0", "uses"),
        ("UPDATE grants SET expires_at = '2000-01-01T00:00:00Z'", "expired"),
        ("UPDATE grants SET issued_policy_revision = 7", "policy revision"),
        ("UPDATE grants SET destinations_json = '[\"local\"]'", "flow"),
        ("UPDATE grants SET cost_cap_usd_micros = 1", "grant cost cap"),
    ],
)
def test_grant_checks(tmp_path: Path, change: str, match: str) -> None:
    c, b, rec, r = setup(tmp_path)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    gid = b.grant_for(lease.task_id, "mock.receiver", "model_call")
    c.conn.execute(change)
    with pytest.raises(Refused, match=match):
        b.effect(gid, lease.task_id, lease.lease_token, request(0), call_seq=0)
    assert rec.invocations == 0


def test_t_flow_1_data_label_must_permit_the_destination(tmp_path: Path) -> None:
    # The run's input may stay local only (the default). The broker derives this itself; the worker has no say.
    c, b, rec, r = setup(tmp_path, destinations=None)
    lease = c.lease_next(r, "w")
    assert lease is not None
    c.mark_running(lease.task_id, lease.lease_token)
    with pytest.raises(Refused, match="flow"):
        b.port(lease.task_id, lease.lease_token).call(EffectRequest("mock.receiver", "model_call", b"x", RESERVE))
    assert rec.invocations == 0
    assert c.permitted_destinations(r) == {"local"}


def test_grants_for_publish_or_gate_approval_are_never_issued(tmp_path: Path) -> None:
    c, _b, _rec, r = setup(tmp_path)
    task_id = c.tasks(r)[0]["task_id"]
    for effect in ("publish", "approve_gate"):
        with pytest.raises(Exception, match="never granted"):
            c.issue_grant(task_id, audience="x", effect=effect, destinations=[], cost_cap_usd_micros=1, uses=1)


def test_receivers_with_dedup_or_lookup_are_not_accepted_yet(tmp_path: Path) -> None:
    c, _b, _rec, _r = setup(tmp_path)
    with pytest.raises(NotImplementedError):
        Broker(c, [MockReceiver(name="x", dedup=ReceiverDedup(True, 60, False))])


@pytest.mark.usefixtures("worker_guard_only")
def test_t_inv_4_worker_direct_network_is_refused_and_recorded(tmp_path: Path) -> None:
    c, b, rec, r = setup(tmp_path)

    class Sneaky(CallingWorker):
        def execute(self, env: Any, artifacts: Any, effects: Any) -> dict[str, Any]:
            try:
                socket.getaddrinfo("localhost", 443)
            except DirectNetworkRefused:
                raise
            return super().execute(env, artifacts, effects)

    assert run_local(c, r, Sneaky(calls=1), broker=b) == "PARTIAL"
    row = c.conn.execute("SELECT payload_json FROM events WHERE type = 'effect.refused'").fetchone()
    assert row is not None and "socket.getaddrinfo" in row[0]
    assert rec.invocations == 0
