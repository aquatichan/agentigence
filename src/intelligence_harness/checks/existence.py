"""Source existence from records (T-EV-1, ADR-024 §2 R1a).

A source is ``verified`` only when a record proves its bytes were obtained: a
SETTLED ``read_source`` attempt with a 2xx status whose response artifact is the
source's content, or a ``source.ingested`` event for a local file. A settled
404 or 410 is ``not_found``. Anything else stays ``unverified``. A model's word
that a source exists counts for nothing (I3).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

CHECKER_ID = "agentigence/source-existence"
RETRIEVAL_EFFECTS = frozenset({"read_source"})  # a model_call's output is never a source (I8)


def from_attempt(attempt: Mapping[str, Any]) -> tuple[str, str | None, str]:
    """Return (existence_check, content_digest or None, reason) for one effect-ledger row.

    ``attempt["effect"]`` is the effect of the grant the attempt ran under. Only retrieval effects count.
    """
    if attempt.get("effect") not in RETRIEVAL_EFFECTS:
        return "unverified", None, f"attempt effect {attempt.get('effect')!r} is not a source retrieval"
    if attempt["state"] != "SETTLED":
        return "unverified", None, f"retrieval attempt is {attempt['state']}, not SETTLED"
    status = (attempt.get("usage") or {}).get("http_status")
    if status in (404, 410):
        return "not_found", None, f"receiver answered HTTP {status}"
    if not isinstance(status, int) or not 200 <= status < 300:
        return "unverified", None, f"receiver answered HTTP {status}"
    digest = attempt.get("response_artifact")
    if not digest:
        return "unverified", None, "settled without a response artifact"
    return "verified", str(digest), f"HTTP {status}; bytes stored as {digest}"
