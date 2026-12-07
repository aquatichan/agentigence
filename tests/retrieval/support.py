"""Retrieval fixtures: receivers on mock transports, a versioned mock corpus, and a run driven through the broker."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2

from intelligence_harness.broker.broker import Broker, EffectRequest, EffectResult
from intelligence_harness.control.controller import Controller
from intelligence_harness.control.runner import run_local
from intelligence_harness.ledger.store import Ledger
from tests.broker.support import OPEN
from tests.control.support import make_run, node, result, workflow

Handler = Callable[[httpx2.Request], httpx2.Response]


def transport(handler: Handler) -> tuple[httpx2.MockTransport, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def record(req: httpx2.Request) -> httpx2.Response:
        seen.append(req)
        return handler(req)

    return httpx2.MockTransport(record), seen


def no_sleep(_s: float) -> None:
    return None


def public(_host: str) -> list[str]:
    """A resolver for offline tests: every name resolves to one public address."""
    return ["93.184.216.34"]


@dataclass
class Corpus:
    """A web-search corpus whose results change by version. The n-th search for a query sees version n (capped)."""

    versions: list[dict[str, list[dict[str, str]]]]
    calls: dict[str, int] = field(default_factory=dict)

    def __call__(self, req: httpx2.Request) -> httpx2.Response:
        body = json.loads(req.content)
        q = " ".join(body["query"].split()).casefold()
        n = self.calls.get(q, 0)
        self.calls[q] = n + 1
        hits = self.versions[min(n, len(self.versions) - 1)].get(q, [])
        payload = {"query": q, "results": hits[: body["max_results"]], "response_time": 0.1}
        return httpx2.Response(200, json=payload, headers={"x-request-id": f"tvly-{q}-{n}"})


def hit(url: str, title: str = "t") -> dict[str, str]:
    return {"url": url, "title": title, "content": "snippet", "score": "0.5"}


class Calls:
    """A worker that makes a fixed list of broker calls and keeps the results."""

    def __init__(self, reqs: Sequence[EffectRequest]) -> None:
        self.reqs = list(reqs)
        self.out: list[EffectResult] = []

    def execute(self, env: Any, artifacts: Any, effects: Any) -> dict[str, Any]:
        for r in self.reqs:
            self.out.append(effects.call(r))
        return result(env)


def grants(receivers: Sequence[Any], effect_of: dict[str, str]) -> Callable[[Any], list[dict[str, Any]]]:
    def make(_node: Any) -> list[dict[str, Any]]:
        return [
            {
                "audience": r.name,
                "effect": effect_of[r.name],
                "destinations": [r.destination],
                "cost_cap_usd_micros": 400_000,
                "uses": 20,
            }
            for r in receivers
        ]

    return make


@dataclass
class Brokered:
    ctrl: Controller
    broker: Broker
    run_id: str
    ledger: Ledger

    def run(self, reqs: Sequence[EffectRequest]) -> list[EffectResult]:
        worker = Calls(reqs)
        state = run_local(self.ctrl, self.run_id, worker, broker=self.broker)
        assert state == "COMPLETED", state
        return worker.out


def brokered(tmp_path: Path, receivers: Sequence[Any], effect_of: dict[str, str]) -> Brokered:
    c = Controller(tmp_path, grant_templates=grants(receivers, effect_of))
    OPEN.append(c)
    b = Broker(c, list(receivers), sleep=no_sleep)
    dests = sorted({r.destination for r in receivers})
    r = make_run(c, workflow([node("a", "obligation", ["input:doc"], cost=1.0)]), input_destinations={"doc": dests})
    c.start(r)
    return Brokered(c, b, r, Ledger(c))


def req(receiver: Any, obj: dict[str, Any], effect: str) -> EffectRequest:
    body = json.dumps(obj).encode()
    return EffectRequest(receiver.name, effect, body, receiver.price(body))
