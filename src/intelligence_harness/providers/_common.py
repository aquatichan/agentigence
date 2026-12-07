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
from collections.abc import Iterator
from typing import Any

import httpx2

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


_SDK_LOGGERS = ("anthropic", "openai", "httpx2", "httpcore")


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


def request_object(request: bytes) -> dict[str, Any]:
    try:
        obj = json.loads(request)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("request is not JSON") from exc
    if not isinstance(obj, dict):
        raise ValueError("request must be a JSON object")
    return obj
