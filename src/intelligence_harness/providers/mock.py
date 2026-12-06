"""Mock receivers for the fault matrix (docs/15 §3).

A mock keeps its own counters, outside run.db, so a test can compare what the
receiver saw with what the ledger says after a crash:

- ``deliveries[effect_id]``: how many times a request with that id arrived,
- ``billed_usd_micros``: what the receiver would bill.

Only R-b (no dedup) and R-d (no lookup) are implemented in v0.1, matching the
H05-slim fault subset (ROADMAP). A scripted ``plan`` decides what happens per
delivery: ``ok``, ``not_sent``, ``timeout_after_send``, ``status:<code>``.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from .base import NO_DEDUP, NotSent, ReceiverDedup, Response, Uncertain


@dataclass
class MockReceiver:
    name: str = "mock.receiver"
    destination: str = "provider:mock"
    cost_usd_micros: int = 10_000
    dedup: ReceiverDedup = NO_DEDUP
    plan: list[str] = field(default_factory=list)  # consumed one step per invoke; empty -> "ok"
    on_deliver: Callable[[str], None] | None = None  # fault hook: called after delivery, before the response
    deliveries: Counter[str] = field(default_factory=Counter)
    billed_usd_micros: int = 0
    invocations: int = 0

    def invoke(self, effect_id: str, request: bytes) -> Response:
        self.invocations += 1
        step = self.plan.pop(0) if self.plan else "ok"
        if step == "not_sent":
            raise NotSent("mock: connection refused before write")
        self.deliveries[effect_id] += 1
        if step.startswith("status:"):
            status = int(step.split(":", 1)[1])
            cost = 0 if status in (429, 529) or 400 <= status < 500 else self.cost_usd_micros
            self.billed_usd_micros += cost
            return Response(status=status, body=b"{}", cost_usd_micros=cost, usage={"http_status": status})
        self.billed_usd_micros += self.cost_usd_micros
        if self.on_deliver is not None:
            self.on_deliver(effect_id)
        if step == "timeout_after_send":
            raise Uncertain("mock: read timeout after the request was written")
        body = json.dumps({"echo_digest_len": len(request), "effect": effect_id[:16]}, sort_keys=True).encode()
        return Response(
            status=200,
            body=body,
            cost_usd_micros=self.cost_usd_micros,
            request_id=f"mock-{self.invocations}",
            usage={"http_status": 200, "output_tokens": 1},
            model={"provider": "mock", "model": "mock-1"},
        )
