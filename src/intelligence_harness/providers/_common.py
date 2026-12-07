"""What every hosted adapter shares: failure classification, the input-token bound, and quiet SDK loggers.

Failure classification (docs/13 §2, master architecture §6). An exception is *pre-send* only when the request
provably never left: the connection was never made (refused, DNS failure, TLS handshake failure, connect timeout),
no pooled connection was ever acquired, or the URL scheme was unusable. Everything else, including a read or write
timeout, a reset, a protocol error on a reused connection and an error we do not recognise, may have been
delivered and is *uncertain*. Both SDKs raise their own error ``from`` the httpx2 exception, so the cause chain
says which phase failed.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator
from typing import Any

import httpx2

from intelligence_harness.providers.base import NotSent, Uncertain

# Phases in which nothing was written to the receiver.
PRE_SEND = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout, httpx2.UnsupportedProtocol)

# Each string block costs at most one token per UTF-8 byte (byte-level BPE), plus framing. These constants are the
# framing allowance: per request (covers the tool-use system prompt, 286-406 tokens on current Claude models) and
# per message or block. They are deliberately generous; the bound is a reservation, not an estimate.
PER_REQUEST_OVERHEAD = 1024
PER_ITEM_OVERHEAD = 16


def chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def is_pre_send(exc: BaseException) -> bool:
    """True only if the transport error proves the request never left this process."""
    for err in chain(exc):
        if isinstance(err, httpx2.TransportError):
            return isinstance(err, PRE_SEND)
    return False


class UnpriceableRequest(ValueError):
    """The request uses something whose cost cannot be bounded in advance (images, documents, server tools)."""


def utf8_len(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


_SDK_LOGGERS = ("anthropic", "openai", "httpx2", "httpcore2", "httpcore", "httpx")


class _DropBelowWarning(logging.Filter):
    """Drops DEBUG and INFO records. At DEBUG the SDKs log 'Request options', which include the prompt."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.WARNING


_FILTER = _DropBelowWarning()


def quiet_sdk_loggers() -> None:
    """Keep prompt and response text out of logs (docs/09 §1 rule 5, T-LOG-1).

    A logger's filter applies only to records logged on that logger, not to records its children propagate, and
    the SDKs log on module loggers such as ``anthropic._base_client``. So the filter goes on every logger under the
    SDK prefixes that exists when this runs (adapters call it after importing their SDK). It holds whatever level a
    logger or the root is later set to, ``ANTHROPIC_LOG=debug`` included. A logger an SDK creates later is not
    covered; T-LOG-1 runs a real call at DEBUG to catch that. Idempotent.
    """
    names = set(_SDK_LOGGERS)
    names.update(n for n in logging.root.manager.loggerDict if n.split(".")[0] in _SDK_LOGGERS)
    for name in names:
        logger = logging.getLogger(name)
        if _FILTER not in logger.filters:
            logger.addFilter(_FILTER)


MAX_DEPTH = 64


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite number {name} in request")


def _depth_ok(value: Any) -> bool:
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_DEPTH:
            return False
        if isinstance(item, dict):
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            stack.extend((v, depth + 1) for v in item)
    return True


def request_object(request: bytes) -> dict[str, Any]:
    """Parse a request. Refuses non-JSON, NaN/Infinity (the SDKs' encoders reject them only at send time) and
    nesting deeper than MAX_DEPTH (which would otherwise surface as RecursionError inside the SDK)."""
    try:
        obj = json.loads(request, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ValueError("request is not finite JSON") from exc
    if not isinstance(obj, dict):
        raise ValueError("request must be a JSON object")
    if not _depth_ok(obj):
        raise ValueError(f"request nests deeper than {MAX_DEPTH}")
    return obj


class SendCounter(threading.local):
    """An httpx2 request hook. httpx2 calls it immediately before each hop goes to the transport, so ``hops`` is
    the number of requests that may have left: 0 means the SDK failed before anything was sent.

    Its attributes are per thread (the sync client calls the hook on the invoking thread), so concurrent invokes on
    one receiver keep their own hop counts and deadlines (H08 review minor 11)."""

    def __init__(self) -> None:
        self.hops = 0

    def __call__(self, request: httpx2.Request) -> None:
        self.hops += 1


def harden(http: httpx2.Client) -> SendCounter:
    """No redirects (a 307/308 would re-POST the prompt to another host), and count the hops."""
    http.follow_redirects = False
    counter = SendCounter()
    hooks = http.event_hooks
    hooks["request"] = [*hooks.get("request", []), counter]
    http.event_hooks = hooks
    return counter


def classify(name: str, exc: BaseException, hops: int) -> NotSent | Uncertain:
    """NotSent only if no hop reached the transport, or the single hop failed while connecting."""
    kind = type(exc).__name__
    if hops == 0:
        return NotSent(f"{name}: {kind} before any request was sent")
    if hops == 1 and is_pre_send(exc):
        return NotSent(f"{name}: {kind} before the request was written")
    return Uncertain(f"{name}: {kind} after the request may have been written")
