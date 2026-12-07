"""The effect broker (docs/01 §6; ADR-015, ADR-016, ADR-023).

Every call that leaves the process goes through :meth:`Broker.effect`:

1. Resolve the effect's identity, ``sha256([run, task, input_revision, call_seq, epoch])``, against the
   ledger. A settled call with the same request digest is replayed from its recorded response, so a task
   that re-executes after a crash never pays twice (K6). A changed request is refused (ADR-015).
2. Admission, in one transaction: lease fence, grant, flow and budget checks, then RESERVED.
3. DISPATCHED is committed before any I/O.
4. Exactly one outcome is recorded: SETTLED (response persisted in the same transaction), NOT_SENT
   (provably never left; retried once with a fresh reservation), or UNCERTAIN → UNRESOLVABLE (charged at
   the reservation; the task waits for a human, ADR-023 §4). 429/529 settle at 0 and advance the epoch.

The broker writes only through the controller's writer connection, inside the controller's process.
Rules can be switched off one at a time for the ADR-005 ablation (T-FM-5); production code never does.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from intelligence_harness.control.controller import UNTRUSTED_LABEL, Controller, _iso
from intelligence_harness.control.states import RUN_ACCEPTS_LEASES
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.core.ids import new_id
from intelligence_harness.providers.base import FirstPartyReceiver, NotSent, Receiver, Response
from intelligence_harness.store import events

from . import netguard

RETRYABLE_STATUS = frozenset({429, 529})
KILL_POINTS = ("K1", "K2", "K3", "K5")  # K4 is inside the receiver; K6 is after the broker returns


class Refused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class EffectUncertain(Exception):
    """The call may have been delivered and its result is unknown. The task is now UNCERTAIN."""


@dataclass(frozen=True)
class EffectRequest:
    receiver: str
    effect: str  # grant effect kind, e.g. "model_call"
    request: bytes
    max_cost_usd_micros: int
    effect_class: str = "billable_read"


@dataclass(frozen=True)
class EffectResult:
    attempt_id: str
    effect_id: str
    status: int
    body: bytes
    artifact_digest: str
    cost_usd_micros: int
    replayed: bool


@dataclass(frozen=True)
class Rules:
    """Broker rules (ADR-005). Each exists because a fault cell fails without it (T-FM-5)."""

    commit_dispatch_before_send: bool = True
    replay_settled: bool = True
    timeout_is_uncertain: bool = True
    fence_lease: bool = True
    check_budget: bool = True


def _exposure(receiver: Receiver, request: bytes) -> int | str | None:
    """The receiver's maximum exposure for this request (an int), a refusal reason (a str), or None when the
    receiver does not price requests itself (the mocks: the caller's reservation is all there is)."""
    price = getattr(receiver, "price", None)
    if price is None:
        return None
    try:
        return int(price(request))
    except (ValueError, LookupError) as exc:
        return f"request cannot be priced: {type(exc).__name__}"


def _cost_free(receiver: Receiver, exposure: int | str | None) -> bool:
    """Zero is admitted only for a first-party receiver whose own price for this request is zero (ADR-028 §1)."""
    return isinstance(receiver, FirstPartyReceiver) and exposure == 0


def _free_read(receiver: Receiver, req: EffectRequest) -> bool:
    """A first-party GET receiver that declares no side effects, for a request it prices at zero (ADR-029 §11)."""
    if not getattr(receiver, "side_effect_free", False) or req.effect not in ("read_source", "public_search"):
        return False
    return _cost_free(receiver, _exposure(receiver, req.request))


def effect_id(run_id: str, task_id: str, input_revision: int, call_seq: int, epoch: int) -> str:
    return sha256_bytes(canonical_json([run_id, task_id, input_revision, call_seq, epoch]))


class EffectPort:
    """What a worker holds: one method, ``call``, bound to one task execution. It numbers the calls
    (``call_seq``). It keeps no reference to the broker or controller as an attribute, so worker code does not
    get the writer connection by accident (H05 review M3). Deliberate introspection can still reach it; ADR-020."""

    __slots__ = ("call",)

    def __init__(self, broker: Broker, task_id: str, lease_token: int, input_revision: int) -> None:
        seq = [0]

        def call(request: EffectRequest) -> EffectResult:
            n = seq[0]
            seq[0] += 1
            gid = broker.grant_for(task_id, request.receiver, request.effect)
            return broker.effect(gid, task_id, lease_token, request, call_seq=n, input_revision=input_revision)

        self.call = call


class Broker:
    def __init__(
        self,
        controller: Controller,
        receivers: Iterable[Receiver],
        *,
        rules: Rules | None = None,
        fault: Callable[[str], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_rate_limit_retries: int = 2,
        max_not_sent_retries: int = 1,
    ) -> None:
        self.c = controller
        self.receivers: dict[str, Receiver] = {}
        for r in receivers:
            if r.dedup.supports_idempotency_key or r.dedup.supports_lookup:
                # The R-a/R-c paths of ADR-023 are specified but not built in H05-slim (ROADMAP).
                raise NotImplementedError(f"receiver {r.name}: idempotency keys and lookup are not implemented yet")
            self.receivers[r.name] = r
        self.rules = rules or Rules()
        self.fault = fault or (lambda _point: None)
        self.sleep = sleep
        self.max_rate_limit_retries = max_rate_limit_retries
        self.max_not_sent_retries = max_not_sent_retries

    # ------------------------------------------------------------------ helpers

    def port(self, task_id: str, lease_token: int) -> EffectPort:
        return EffectPort(self, task_id, lease_token, int(self.c._task(task_id)["input_revision"]))

    def grant_for(self, task_id: str, receiver: str, effect: str) -> str:
        row = self.c.conn.execute(
            "SELECT grant_id FROM grants WHERE principal = ? AND audience = ? AND effect = ? AND revoked_at IS NULL"
            " AND uses_remaining > 0 AND expires_at > ? ORDER BY grant_id DESC LIMIT 1",
            (task_id, receiver, effect, _iso(self.c.clock())),
        ).fetchone()
        if row is None:
            raise Refused(f"no grant for {effect} on {receiver}")
        return str(row["grant_id"])

    def _refuse(self, run_id: str, subject: str, reason: str, payload: dict[str, Any] | None = None) -> Refused:
        with self.c._txn() as conn:
            events.append(
                conn,
                run_id=run_id,
                type="effect.refused",
                actor="broker",
                subject_id=subject,
                reason=reason,
                payload=payload,
            )
        return Refused(reason)

    def _transition(self, attempt_id: str, frm: str, to: str, reason: str, **extra: Any) -> None:
        extra["updated_at"] = events.utc_now()
        self.c.repo.transition("attempts", attempt_id, from_state=frm, to_state=to, reason=reason, extra_columns=extra)

    def _redispatch_approved(self, eid: str) -> bool:
        row = self.c.conn.execute(
            "SELECT 1 FROM events WHERE type = 'effect.redispatch_approved' AND subject_id = ? LIMIT 1", (eid,)
        ).fetchone()
        return row is not None

    def _fence(self, task: Any, lease_token: int, input_revision: int | None = None) -> str | None:
        """ADR-023 §5. Checked at entry and again inside every admission transaction."""
        if not self.rules.fence_lease:
            return None
        if input_revision is not None and int(task["input_revision"]) != input_revision:
            return "stale_revision: the task's inputs changed"
        if task["state"] != "RUNNING":
            return f"stale_lease: task is {task['state']}"
        if int(task["lease_token"]) != lease_token:
            return "stale_lease: token is not the live one"
        if self.c._lease_expired(task):
            return "stale_lease: lease expired"
        if self.c.run_state(task["run_id"]) not in RUN_ACCEPTS_LEASES:
            return f"run is {self.c.run_state(task['run_id'])}"
        return None

    # ------------------------------------------------------------------ the protocol

    def effect(
        self,
        grant_id: str,
        task_id: str,
        lease_token: int,
        req: EffectRequest,
        *,
        call_seq: int,
        input_revision: int | None = None,
    ) -> EffectResult:
        task = self.c._task(task_id)
        run_id = str(task["run_id"])
        why = self._fence(task, lease_token, input_revision)
        if why is not None:
            raise self._refuse(run_id, task_id, why, {"call_seq": call_seq})
        receiver = self.receivers.get(req.receiver)
        if receiver is None:
            raise self._refuse(run_id, task_id, f"unknown receiver {req.receiver}")
        revision = int(task["input_revision"]) if input_revision is None else input_revision
        # The digest binds receiver and effect too, so a replay can never return another receiver's answer.
        digest = sha256_bytes(canonical_json([req.receiver, req.effect, sha256_bytes(req.request)]))
        epoch, not_sent, rate_limited = 0, 0, 0
        while True:
            eid = effect_id(run_id, task_id, revision, call_seq, epoch)
            last = self.c.conn.execute(
                "SELECT * FROM attempts WHERE effect_id = ? ORDER BY rowid DESC LIMIT 1", (eid,)
            ).fetchone()
            if last is not None:
                state = last["state"]
                usage = json.loads(last["usage_json"] or "{}")
                if state == "SETTLED":
                    if usage.get("http_status") in RETRYABLE_STATUS and not last["settled_usd_micros"]:
                        epoch += 1
                        continue
                    if last["request_digest"] != digest:
                        self._review_required(task_id, eid)
                        raise self._refuse(run_id, eid, "request_changed_on_replay", {"call_seq": call_seq})
                    if self.rules.replay_settled:
                        return self._replay(last)
                    epoch += 1  # ablation: re-dispatch instead of replaying
                    continue
                if state in ("UNRESOLVABLE", "ABANDONED"):
                    if self._redispatch_approved(eid):  # always on: see ADR-005 list in the H05 report
                        epoch += 1
                        continue
                    raise self._refuse(run_id, eid, "effect unresolved; awaiting a human decision")
                if state not in ("NOT_SENT", "REFUSED"):
                    raise self._refuse(run_id, eid, f"effect in flight ({state})")
            outcome = self._dispatch(run_id, task, lease_token, grant_id, receiver, req, eid, digest)
            if outcome == "not_sent":
                not_sent += 1
                if not_sent > self.max_not_sent_retries:
                    raise self._refuse(run_id, eid, "not_sent: receiver unreachable")
                continue
            if outcome == "rate_limited":
                rate_limited += 1
                if rate_limited > self.max_rate_limit_retries:
                    raise self._refuse(run_id, eid, "rate_limited: retries exhausted")
                self.sleep(min(2.0**rate_limited, 30.0))
                epoch += 1
                continue
            assert isinstance(outcome, EffectResult)
            return outcome

    def _replay(self, row: Any) -> EffectResult:
        body = self.c.artifacts.read(row["response_artifact"])
        usage = json.loads(row["usage_json"] or "{}")
        return EffectResult(
            attempt_id=row["attempt_id"],
            effect_id=row["effect_id"],
            status=int(usage.get("http_status", 200)),
            body=body,
            artifact_digest=row["response_artifact"],
            cost_usd_micros=int(row["settled_usd_micros"] or 0),
            replayed=True,
        )

    def _review_required(self, task_id: str, eid: str) -> None:
        with self.c._txn():
            if self.c._task(task_id)["state"] == "RUNNING":
                self.c._task_transition(
                    task_id, "REVIEW_REQUIRED", f"request for {eid[:19]} changed on replay", bump_lease=True
                )

    def _admit(
        self,
        run_id: str,
        task: Any,
        grant_id: str,
        receiver: Receiver,
        req: EffectRequest,
        eid: str,
        digest: str,
        lease_token: int,
    ) -> tuple[str | None, str | None]:
        """Admission in one transaction. Returns (attempt_id, refusal reason)."""
        conn = self.c.conn
        now = events.utc_now()
        live = self.c._task(task["task_id"])
        fenced = self._fence(live, lease_token, int(task["input_revision"]))
        if fenced is not None:
            return None, fenced
        grant = conn.execute("SELECT * FROM grants WHERE grant_id = ?", (grant_id,)).fetchone()
        run = self.c.repo.run_row(run_id)
        reason = None
        if grant is None:
            return None, "unknown grant"
        destinations = set(json.loads(grant["destinations_json"]))
        permitted = self.c.permitted_destinations(run_id)
        if grant["principal"] != task["task_id"]:
            reason = "grant principal is not this task"
        elif grant["audience"] != receiver.name or grant["effect"] != req.effect:
            reason = "grant does not cover this receiver or effect"
        elif req.effect not in getattr(receiver, "effects", frozenset({req.effect})):
            reason = f"receiver {receiver.name} does not perform effect {req.effect}"  # ADR-028 review M2
        elif grant["revoked_at"] is not None or str(grant["expires_at"]) < _iso(self.c.clock()):
            reason = "grant expired or revoked"
        elif int(grant["uses_remaining"]) <= 0:
            reason = "grant has no uses left"
        elif int(grant["issued_policy_revision"]) != int(run["policy_revision"]):
            reason = "grant issued under an older policy revision"
        elif receiver.destination not in destinations or receiver.destination not in permitted:
            reason = f"flow: destination {receiver.destination} not permitted by both the grant and the run's data"
        elif isinstance(exposure := _exposure(receiver, req.request), str):
            reason = exposure
        elif exposure is not None and req.max_cost_usd_micros < exposure:
            # The reservation must cover the receiver's own maximum exposure (master architecture §6.2, ADR-027).
            reason = f"reservation {req.max_cost_usd_micros} is below the receiver's maximum exposure {exposure}"
        elif req.max_cost_usd_micros < 0 or (req.max_cost_usd_micros == 0 and not _cost_free(receiver, exposure)):
            # Zero is admitted only for a first-party receiver that prices this request at zero (ADR-027, ADR-028).
            reason = "uncapped or zero-cost reservation refused"
        elif self.rules.check_budget:
            reason = self._budget_problem(run_id, task, grant_id, req.max_cost_usd_micros)
        attempt_id = new_id("attempt")
        state = "REFUSED" if reason else "RESERVED"
        conn.execute(
            "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
            " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                attempt_id,
                eid,
                digest,
                task["task_id"],
                req.effect_class,
                receiver.name,
                json.dumps(receiver.dedup.as_json(), sort_keys=True),
                state,
                req.max_cost_usd_micros,
                grant_id,
                int(run["policy_revision"]),
                lease_token,
                now,
                now,
            ),
        )
        events.append(
            conn,
            run_id=run_id,
            type="effect.refused" if reason else "effect.reserved",
            actor="broker",
            subject_id=attempt_id,
            reason=reason or "admitted",
            to_state=state,
            payload={"effect_id": eid, "reservation_usd_micros": req.max_cost_usd_micros},
        )
        if reason:
            return None, reason
        conn.execute("UPDATE grants SET uses_remaining = uses_remaining - 1 WHERE grant_id = ?", (grant_id,))
        return attempt_id, None

    def _budget_problem(self, run_id: str, task: Any, grant_id: str, amount: int) -> str | None:
        from intelligence_harness.control import scheduler

        conn = self.c.conn
        task_spent = scheduler.spent_micros(conn, run_id, task["task_id"])
        if task_spent + amount > int(task["max_cost_usd_micros"]):
            return "budget: task allowance exceeded"
        grant_spent = int(
            conn.execute(
                "SELECT COALESCE(SUM(CASE WHEN state = 'SETTLED' THEN settled_usd_micros"
                " WHEN state IN ('RESERVED','DISPATCHED','UNCERTAIN','ACKNOWLEDGED','UNRESOLVABLE')"
                " THEN reservation_usd_micros ELSE 0 END), 0) FROM attempts WHERE grant_id = ?",
                (grant_id,),
            ).fetchone()[0]
        )
        cap = conn.execute("SELECT cost_cap_usd_micros FROM grants WHERE grant_id = ?", (grant_id,)).fetchone()[0]
        if grant_spent + amount > int(cap):
            return "budget: grant cost cap exceeded"
        row = self.c.repo.run_row(run_id)
        budget = int(row["budget_usd_micros"])
        cap_for_class = (
            budget
            if task["budget_class"] == "verification"
            else int(budget * (1 - float(row["reserved_verification_fraction"])))
        )
        if scheduler.spent_micros(conn, run_id) + amount > cap_for_class:
            return f"budget: run cap for {task['budget_class']} work exceeded"
        return None

    def _dispatch(
        self,
        run_id: str,
        task: Any,
        lease_token: int,
        grant_id: str,
        receiver: Receiver,
        req: EffectRequest,
        eid: str,
        digest: str,
    ) -> EffectResult | str:
        self.fault("K1")
        with self.c._txn():
            attempt_id, reason = self._admit(run_id, task, grant_id, receiver, req, eid, digest, lease_token)
        if attempt_id is None:
            if reason and reason.startswith(("stale_", "run is")):
                raise self._refuse(run_id, task["task_id"], reason)
            raise Refused(reason or "refused")
        self.fault("K2")
        if self.rules.commit_dispatch_before_send:
            with self.c._txn():
                self._transition(attempt_id, "RESERVED", "DISPATCHED", "dispatch committed before send")
            self.fault("K3")
        try:
            with netguard._broker_dispatch():
                response = receiver.invoke(eid, req.request)
        except NotSent as exc:
            with self.c._txn():
                if not self.rules.commit_dispatch_before_send:
                    self._transition(attempt_id, "RESERVED", "DISPATCHED", "dispatch recorded after send (ablated)")
                if not self._lost(attempt_id, "a pre-send failure"):
                    self._transition(attempt_id, "DISPATCHED", "NOT_SENT", f"never sent: {exc}", settled_usd_micros=0)
                    self._refund_use(grant_id)
            return "not_sent"
        except Exception as exc:  # anything not proven pre-send may have been delivered (H05 review M5)
            if not self.rules.commit_dispatch_before_send:
                with self.c._txn():
                    self._transition(attempt_id, "RESERVED", "DISPATCHED", "dispatch recorded after send (ablated)")
            if self.rules.commit_dispatch_before_send and _free_read(receiver, req):
                # ADR-029 §11: a free GET with no side effects that failed in flight did no work worth deciding on.
                return self._failed_free_read(task["task_id"], attempt_id, eid, exc)
            if not self._uncertain(task["task_id"], attempt_id, f"outcome unknown: {exc}"):
                return "not_sent"
            raise EffectUncertain(str(exc)) from exc
        if not self.rules.commit_dispatch_before_send:
            with self.c._txn():
                self._transition(attempt_id, "RESERVED", "DISPATCHED", "dispatch recorded after send (ablated)")
        self.fault("K5")
        if response.status in RETRYABLE_STATUS:
            return self._rate_limited(attempt_id, response, grant_id)
        if response.status >= 500 and _free_read(receiver, req):
            # ADR-029 §11: a free GET with no side effects that answered 5xx did no work; settle it as an answer.
            return self._settle(task["task_id"], attempt_id, eid, response)
        if response.status >= 500:
            if not self._uncertain(task["task_id"], attempt_id, f"HTTP {response.status}: work may have been done"):
                return "not_sent"
            raise EffectUncertain(f"HTTP {response.status}")
        return self._settle(task["task_id"], attempt_id, eid, response)

    def _lost(self, attempt_id: str, what: str) -> bool:
        """True if the attempt left DISPATCHED while the call was in flight (the lease was lost and the controller
        settled it as ambiguous, ADR-023 §3). The late outcome is recorded as an event and changes nothing."""
        row = self.c.conn.execute("SELECT state, effect_id, task_id FROM attempts WHERE attempt_id = ?", (attempt_id,))
        current = row.fetchone()
        if current["state"] == "DISPATCHED":
            return False
        events.append(
            self.c.conn,
            run_id=self.c._task(current["task_id"])["run_id"],
            type="effect.late_outcome",
            actor="broker",
            subject_id=attempt_id,
            reason=f"{what} arrived after the attempt became {current['state']}; ledger unchanged",
        )
        return True

    def _refund_use(self, grant_id: str) -> None:
        """A call that provably did no work (NOT_SENT, 429/529 at 0) does not use up the grant (H05 review M4)."""
        self.c.conn.execute("UPDATE grants SET uses_remaining = uses_remaining + 1 WHERE grant_id = ?", (grant_id,))

    def _settle(self, task_id: str, attempt_id: str, eid: str, response: Response) -> EffectResult:
        """Persist the response and settle in ONE transaction (ADR-023 §3, K5)."""
        usage = {**response.usage, "http_status": response.status}
        with self.c._txn() as conn:
            digest = self.c.artifacts.put(
                conn,
                response.body,
                media_type="application/octet-stream",
                produced_by_task=task_id,
                produced_by_attempt=attempt_id,
                flow_label=UNTRUSTED_LABEL,
            )
            lost = self._lost(attempt_id, f"HTTP {response.status} response (artifact {digest})")
            if not lost:
                self._transition(attempt_id, "DISPATCHED", "ACKNOWLEDGED", f"HTTP {response.status} received")
                self._transition(
                    attempt_id,
                    "ACKNOWLEDGED",
                    "SETTLED",
                    "response persisted and settled",
                    settled_usd_micros=response.cost_usd_micros,
                    usage_json=json.dumps(usage, sort_keys=True),
                    response_artifact=digest,
                    provider_request_id=response.request_id,
                    model_json=json.dumps(response.model, sort_keys=True) if response.model else None,
                )
                reserved = conn.execute(
                    "SELECT reservation_usd_micros FROM attempts WHERE attempt_id = ?", (attempt_id,)
                ).fetchone()[0]
                if response.cost_usd_micros > int(reserved):
                    # Recorded as charged, never capped; the event makes the overrun visible (ADR-027 §5).
                    events.append(
                        conn,
                        run_id=self.c._task(task_id)["run_id"],
                        type="effect.over_reservation",
                        actor="broker",
                        subject_id=attempt_id,
                        reason=f"settled {response.cost_usd_micros} above the reservation {reserved}",
                    )
        if lost:
            raise Refused("stale_lease: the lease was lost while the call was in flight; response recorded only")
        return EffectResult(
            attempt_id=attempt_id,
            effect_id=eid,
            status=response.status,
            body=response.body,
            artifact_digest=digest,
            cost_usd_micros=response.cost_usd_micros,
            replayed=False,
        )

    def _failed_free_read(self, task_id: str, attempt_id: str, eid: str, exc: Exception) -> EffectResult:
        """Settle a free, side-effect-free read that got no response, at 0, with status 0 (no HTTP status was
        received). The worker sees a failed read; nobody has to decide an ambiguous charge (ADR-029 §11)."""
        note = f"{type(exc).__name__}: {exc}"[:300]
        with self.c._txn() as conn:
            digest = self.c.artifacts.put(
                conn,
                b"",
                media_type="application/octet-stream",
                produced_by_task=task_id,
                produced_by_attempt=attempt_id,
                flow_label=UNTRUSTED_LABEL,
            )
            if self._lost(attempt_id, f"a failed free read ({note})"):
                raise Refused("stale_lease: the lease was lost while the call was in flight")
            self._transition(
                attempt_id,
                "DISPATCHED",
                "SETTLED",
                f"free read failed with no response ({note}); settled at 0",
                settled_usd_micros=0,
                usage_json=json.dumps({"http_status": 0, "error": note}, sort_keys=True),
                response_artifact=digest,
            )
        return EffectResult(attempt_id, eid, 0, b"", digest, 0, False)

    def _rate_limited(self, attempt_id: str, response: Response, grant_id: str) -> str:
        with self.c._txn():
            if self._lost(attempt_id, f"HTTP {response.status}"):
                return "rate_limited"
            self._refund_use(grant_id)
            self._transition(attempt_id, "DISPATCHED", "ACKNOWLEDGED", f"HTTP {response.status} received")
            self._transition(
                attempt_id,
                "ACKNOWLEDGED",
                "SETTLED",
                "rate limited; settled at 0 (ADR-016 §3)",
                settled_usd_micros=0,
                usage_json=json.dumps({"http_status": response.status}, sort_keys=True),
            )
        return "rate_limited"

    def _uncertain(self, task_id: str, attempt_id: str, reason: str) -> bool:
        """Record an ambiguous outcome. Returns False only under the ablated rule."""
        with self.c._txn():
            if self._lost(attempt_id, "an ambiguous outcome"):
                return True
            if not self.rules.timeout_is_uncertain:  # ablation: the classic bug of treating a timeout as not sent
                self._transition(attempt_id, "DISPATCHED", "NOT_SENT", f"{reason} (ablated)", settled_usd_micros=0)
                return False
            self._transition(attempt_id, "DISPATCHED", "UNCERTAIN", reason)
            # No receiver in v0.1 supports lookup, so the outcome can never be learned (ADR-016 §4).
            self._transition(attempt_id, "UNCERTAIN", "UNRESOLVABLE", "no lookup available; charged at reservation")
            if self.c._task(task_id)["state"] == "RUNNING":
                self.c._task_transition(task_id, "UNCERTAIN", "an effect is unresolvable", bump_lease=True)
        return True
