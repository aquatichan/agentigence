"""The receiver interface the broker dispatches to (docs/13 §2, ADR-016, ADR-023).

A receiver never retries. It reports exactly one of three outcomes:

- a :class:`Response` (the receiver processed the request; it has an HTTP-like status),
- :class:`NotSent` (provably never left: DNS failure, refused connection before write, TLS handshake),
- :class:`Uncertain` (it may have been delivered: timeout or reset after send).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ReceiverDedup:
    supports_idempotency_key: bool
    window_seconds: int | None
    supports_lookup: bool

    def as_json(self) -> dict[str, Any]:
        return {
            "supports_idempotency_key": self.supports_idempotency_key,
            "window_seconds": self.window_seconds,
            "supports_lookup": self.supports_lookup,
        }


NO_DEDUP = ReceiverDedup(supports_idempotency_key=False, window_seconds=None, supports_lookup=False)


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    cost_usd_micros: int
    request_id: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    model: dict[str, Any] | None = None


class FirstPartyReceiver:
    """Marker for receivers this project ships. Only their ``price()`` is trusted at zero: the broker admits a
    zero reservation only for a first-party receiver whose own price for the request is zero (ADR-027 §4,
    ADR-028 §1). This is a convention inside this codebase, not a security boundary: any subclass is trusted."""


class NotSent(Exception):
    """The request provably never left this process."""


class Uncertain(Exception):
    """The request may have reached the receiver; its outcome is unknown."""


class Receiver(Protocol):
    name: str  # e.g. "anthropic.messages", "mock.receiver"
    destination: str  # flow destination this receiver sends data to, e.g. "provider:anthropic"
    dedup: ReceiverDedup
    # Optional ``effects: frozenset[str]``: the grant effects the receiver performs. Shipped receivers declare it and
    # the broker refuses any other effect, so search output can never be fetched under ``read_source`` (ADR-028).

    def invoke(self, effect_id: str, request: bytes) -> Response: ...
