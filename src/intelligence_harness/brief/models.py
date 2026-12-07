"""Model calls for the brief's prompt packages, always through the broker (ADR-029 §1, §5).

The role's routing policy picks the tier and model (``routing.yaml``); the binding never names a model. v0.1
builds Anthropic Messages requests only: the brief's live arm is Anthropic, and the other adapters are reached
through the same port once their request shape is added here.

``MockMessages`` is the MockAdapter of the handoff: a broker receiver named like the Anthropic adapter that
answers with an Anthropic-shaped body from a scripted ``responder``. Offline end-to-end runs use it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from intelligence_harness.providers.base import NO_DEDUP, ReceiverDedup, Response
from intelligence_harness.providers.pricing import PriceTable, load_prices
from intelligence_harness.providers.routing import Route, Routing

if TYPE_CHECKING:
    from intelligence_harness.broker.broker import EffectPort

RECEIVERS = {"anthropic": "anthropic.messages"}


class ModelUnavailable(RuntimeError):
    """The routed provider has no request builder here, or the call could not be made."""


@dataclass(frozen=True)
class Reply:
    text: str
    attempt_id: str
    model_returned: str | None
    cost_usd_micros: int
    status: int


def anthropic_request(route: Route, system: str, user: str, max_tokens: int) -> bytes:
    body = {
        "model": route.model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    return json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")


def exposure(prices: PriceTable, request: bytes) -> int:
    """The reservation the broker will demand for this exact request: the adapter's own maximum-exposure rule
    (ADR-027), so the host never builds a call its budget cannot reserve (review M1)."""
    from intelligence_harness.providers._common import request_object
    from intelligence_harness.providers.anthropic import PROVIDER, validate

    model, bound, max_tokens, caching = validate(request_object(request))
    return prices.max_exposure(PROVIDER, model, input_bound=bound, max_tokens=max_tokens, caching=caching)


def anthropic_text(body: bytes) -> tuple[str, str | None]:
    msg = json.loads(body)
    parts = [b.get("text", "") for b in msg.get("content") or [] if isinstance(b, dict) and b.get("type") == "text"]
    return "".join(parts), (str(msg["model"]) if msg.get("model") else None)


def call(
    effects: EffectPort,
    routing: Routing,
    role_id: str,
    *,
    system: str,
    user: str,
    max_tokens: int,
    max_cost_usd_micros: int,
) -> Reply:
    from intelligence_harness.broker.broker import EffectRequest

    route = routing.resolve(role_id)
    receiver = RECEIVERS.get(route.provider)
    if receiver is None:
        raise ModelUnavailable(f"the brief has no request builder for provider {route.provider} (ADR-029 §1)")
    request = anthropic_request(route, system, user, max_tokens)
    res = effects.call(
        EffectRequest(
            receiver=receiver,
            effect="model_call",
            request=request,
            max_cost_usd_micros=max_cost_usd_micros,
        )
    )
    if res.status != 200:
        return Reply("", res.attempt_id, None, res.cost_usd_micros, res.status)
    try:
        text, returned = anthropic_text(res.body)
    except (ValueError, TypeError, AttributeError):
        text, returned = "", None
    return Reply(text, res.attempt_id, returned, res.cost_usd_micros, res.status)


# ---------------------------------------------------------------------- MockAdapter

Responder = Callable[[str, dict[str, Any]], str]


@dataclass
class MockMessages:
    """Scripted Anthropic-shaped model. ``responder(system, task)`` returns the reply text for the task JSON the
    host sent (the part of the user message after the task marker)."""

    responder: Responder
    name: str = "anthropic.messages"
    destination: str = "provider:mock"
    effects: frozenset[str] = frozenset({"model_call"})
    dedup: ReceiverDedup = NO_DEDUP
    cost_usd_micros: int = 1_000
    model: str = "mock-model-1"
    calls: list[dict[str, Any]] = field(default_factory=list)
    prices: PriceTable = field(default_factory=load_prices)

    def price(self, request: bytes) -> int:
        """Priced like the real adapter, so offline runs go through the broker's exposure check (review M1)."""
        return exposure(self.prices, request)

    def invoke(self, effect_id: str, request: bytes) -> Response:
        body = json.loads(request)
        user = body["messages"][0]["content"]
        task = task_from_user(user)
        self.calls.append({"system": body["system"], "task": task, "model": body["model"], "user": user})
        text = self.responder(body["system"], task)
        out = {
            "id": f"msg_mock_{len(self.calls)}",
            "type": "message",
            "role": "assistant",
            "model": self.model,
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": len(user) // 4, "output_tokens": len(text) // 4},
        }
        return Response(
            status=200,
            body=json.dumps(out).encode("utf-8"),
            cost_usd_micros=self.cost_usd_micros,
            request_id=f"mock-{len(self.calls)}",
            usage={"http_status": 200, "output_tokens": len(text) // 4},
            model={"provider": "mock", "provider_family": "mock", "requested": body["model"], "returned": self.model},
        )


TASK_MARKER = "TASK (JSON):\n"


def task_from_user(user: str) -> dict[str, Any]:
    at = user.rfind(TASK_MARKER)
    if at < 0:
        return {}
    try:
        task, _end = json.JSONDecoder().raw_decode(user[at + len(TASK_MARKER) :])
    except json.JSONDecodeError:
        return {}
    return task if isinstance(task, dict) else {}
