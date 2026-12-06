"""Shared fixtures for broker and fault-matrix tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from intelligence_harness.broker.broker import Broker, EffectPort, EffectRequest
from intelligence_harness.control.compile import CompiledNode
from intelligence_harness.control.controller import Controller
from intelligence_harness.control.envelope import TaskEnvelope
from intelligence_harness.providers.mock import MockReceiver
from intelligence_harness.store.artifacts import ArtifactReader
from tests.control.support import make_run, node, result, workflow

LABEL = {
    "project_id": "local",
    "visibility": "private",
    "permitted_destinations": ["local", "provider:mock"],
    "tainted_by_untrusted": False,
}
RESERVE = 20_000  # micros reserved per call; the mock bills 10_000


def grants(_node: CompiledNode) -> list[dict[str, Any]]:
    return [
        {
            "audience": "mock.receiver",
            "effect": "model_call",
            "destinations": ["provider:mock"],
            "cost_cap_usd_micros": 500_000,
            "uses": 20,
        }
    ]


def request(i: int, payload: bytes | None = None) -> EffectRequest:
    return EffectRequest(
        receiver="mock.receiver",
        effect="model_call",
        request=payload or f"call {i}".encode(),
        max_cost_usd_micros=RESERVE,
        flow_label=LABEL,
    )


class CallingWorker:
    """Makes ``calls`` broker calls per task, then returns a result. ``after_calls`` may raise (K6)."""

    def __init__(self, calls: int = 2, after_calls: Any = None) -> None:
        self.calls = calls
        self.after_calls = after_calls
        self.results: list[Any] = []

    def execute(self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None) -> dict[str, Any]:
        assert effects is not None
        for i in range(self.calls):
            self.results.append(
                effects.call(
                    request(i, f"{env.node_id}:{env.obligation and env.obligation['obligation_id']}:{i}".encode())
                )
            )
        if self.after_calls is not None:
            self.after_calls(env)
        return result(env)


ONE_NODE = workflow([node("a", "obligation", ["input:doc"], cost=0.5)])


OPEN: list[Controller] = []  # closed after each test by tests/broker/conftest.py


def setup(
    tmp_path: Path, receiver: MockReceiver | None = None, wf: bytes = ONE_NODE, **broker_kw: Any
) -> tuple[Controller, Broker, MockReceiver, str]:
    rec = receiver or MockReceiver()
    c = Controller(tmp_path, grant_templates=grants)
    OPEN.append(c)
    b = Broker(c, [rec], sleep=lambda _s: None, **broker_kw)
    r = make_run(c, wf)
    c.start(r)
    return c, b, rec, r
