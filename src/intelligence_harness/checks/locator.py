"""Locator byte check (T-EV-2, ADR-024 §2 R2).

Slices the stored snapshot bytes at the locator and hashes the span. Exact byte
equality with ``quote_digest`` is the only pass. v0.1 resolves ``byte_range``
(0-based, end exclusive) and ``line_range`` (1-based, inclusive). Other locator
kinds return ERROR, so they stay unresolved instead of passing silently.
"""

from __future__ import annotations

from dataclasses import dataclass

from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.ledger.records import Locator

CHECKER_ID = "agentigence/locator-match"
SUPPORTED_KINDS = ("byte_range", "line_range")


@dataclass(frozen=True)
class LocatorResult:
    verdict: str  # PASS | FAIL | ERROR
    span_digest: str | None
    reason: str


def slice_span(data: bytes, loc: Locator) -> bytes:
    if loc.kind == "byte_range":
        start, end = int(loc.start), int(loc.end)
        if not 0 <= start < end <= len(data):
            raise ValueError(f"byte range {start}:{end} outside 0:{len(data)}")
        return data[start:end]
    if loc.kind == "line_range":
        start, end = int(loc.start), int(loc.end)
        lines = data.splitlines(keepends=True)
        if not 1 <= start <= end <= len(lines):
            raise ValueError(f"line range {start}-{end} outside 1-{len(lines)}")
        return b"".join(lines[start - 1 : end])
    raise NotImplementedError(f"locator kind {loc.kind!r} is not resolvable in v0.1")


def check(data: bytes, loc: Locator) -> LocatorResult:
    if sha256_bytes(data) != loc.content_digest:
        return LocatorResult("ERROR", None, "stored bytes do not hash to the locator's content_digest")
    try:
        span = slice_span(data, loc)
    except NotImplementedError as exc:
        return LocatorResult("ERROR", None, str(exc))
    except ValueError as exc:
        return LocatorResult("FAIL", None, f"locator does not resolve: {exc}")
    span_digest = sha256_bytes(span)
    if loc.quote_digest is None:
        return LocatorResult("ERROR", span_digest, "locator has no quote_digest to compare against")
    if span_digest != loc.quote_digest:
        return LocatorResult("FAIL", span_digest, "span bytes do not match quote_digest")
    return LocatorResult("PASS", span_digest, "span bytes match quote_digest")
