"""Context packets: what each brief role is shown (docs/06 §2, ADR-029 §5).

Packets are built by the host from the ledger snapshot and stored artifacts, never by a model. Source text is
wrapped in data delimiters. A packet's size is bounded by the task's budget and by 60% of the context window,
and truncation is stated in the packet itself.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot, Locator, ObjectionRecord
from intelligence_harness.ledger.support import locator_check, numeric_check
from intelligence_harness.providers.pricing import PriceTable
from intelligence_harness.providers.routing import Route

from . import text as tx
from .state import BoundSource

CONTEXT_RADIUS = 600
MAX_PACKET_BYTES = 400_000  # 60% of a 200k-token window at <=4 bytes/token, rounded down (docs/06 §2)
Read = Callable[[str], bytes]


def fit_bytes(prices: PriceTable, route: Route, *, fixed_bytes: int, max_tokens: int, budget_micros: int) -> int:
    """How many more prompt bytes a call can carry and still reserve no more than ``budget_micros``."""
    if not prices.has(route.provider, route.model):
        return MAX_PACKET_BYTES  # local models cost nothing; the context cap still applies

    def cost(n: int) -> int:
        return prices.max_exposure(
            route.provider, route.model, input_bound=fixed_bytes + n + 2048, max_tokens=max_tokens, caching=False
        )

    if cost(0) > budget_micros:
        return 0
    lo, hi = 0, MAX_PACKET_BYTES
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if cost(mid) <= budget_micros:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _clip(text: str, limit: int) -> tuple[str, bool]:
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text, False
    return data[: max(limit, 0)].decode("utf-8", "ignore"), True


def source_texts(
    keys: Sequence[str], bound: Mapping[str, BoundSource], snap: LedgerSnapshot, read: Read, limit: int
) -> tuple[list[dict[str, Any]], list[str]]:
    """Full text of each usable source, sharing ``limit`` bytes in order. Unusable keys are listed separately."""
    out: list[dict[str, Any]] = []
    missing: list[str] = []
    left = limit
    for key in keys:
        b = bound.get(key)
        src = snap.sources.get(b.text_source_id) if b and b.text_source_id else None
        if b is None or src is None or src.existence_check != "verified":
            missing.append(key)
            continue
        body = read(src.content_digest).decode("utf-8", "replace")
        clipped, cut = _clip(body, left)
        left -= len(clipped.encode("utf-8"))
        entry: dict[str, Any] = {"source_id": key, "title": b.title, "edition": b.edition, "text": tx.wrap(clipped)}
        if cut:
            entry["truncated"] = f"only the first {len(clipped.encode('utf-8'))} bytes are shown (budget)"
        out.append(entry)
    return out, missing


def passage(loc: Locator, snap: LedgerSnapshot, read: Read, key_of: Mapping[str, str]) -> dict[str, Any] | None:
    src = snap.sources.get(loc.source_id)
    if src is None or loc.kind != "byte_range":
        return None
    data = read(loc.content_digest)
    before, span, after = tx.context(data, tx.Span(int(loc.start), int(loc.end)), CONTEXT_RADIUS)
    return {
        "locator": {"source_id": key_of.get(loc.source_id, loc.source_id), "start": loc.start, "end": loc.end},
        "source": {
            "title": src.title,
            "edition": src.edition,
            "identifier": src.identifier,
            "content_digest": src.content_digest,
        },
        "text_before": tx.wrap(before),
        "passage": tx.wrap(span),
        "text_after": tx.wrap(after),
    }


def deterministic_results(claim: ClaimRecord, snap: LedgerSnapshot, allow: Mapping[str, str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for loc in claim.support_locators():
        rec = locator_check(snap, loc, allow)
        out.append(
            {
                "check": "locator_match",
                "verdict": rec.verdict if rec else "not run",
                "reason": str(rec.result.get("reason", "")) if rec else "",
            }
        )
    num = numeric_check(snap, claim, allow)
    out.append(
        {
            "check": "number_unit_edition",
            "verdict": num.verdict if num else "not run",
            "reason": "; ".join(str(x) for x in [num.result.get("numbers"), *num.result.get("mismatches", [])])
            if num
            else "",
        }
    )
    return out


def controller_objection(snap: LedgerSnapshot, claim: ClaimRecord) -> dict[str, Any] | None:
    """The strongest objection the controller itself recorded (its deterministic checks); never a peer's."""
    mine: list[ObjectionRecord] = [
        o for o in snap.objections_for(claim.claim_id) if o.raised_by == "controller" and o.status == "open"
    ]
    if not mine:
        return None
    o = sorted(mine, key=lambda o: (0 if o.evidence else 1, o.objection_id))[0]
    return {"kind": o.kind, "statement": o.statement}


def claim_view(claim: ClaimRecord) -> dict[str, Any]:
    return {
        "claim_id": claim.ref,
        "text": tx.wrap(claim.text),
        "claim_type": claim.claim_type,
        "claimed_scope": claim.claimed_scope.to_json(),
    }


def reader_packet(
    claim: ClaimRecord, snap: LedgerSnapshot, read: Read, allow: Mapping[str, str], key_of: Mapping[str, str]
) -> dict[str, Any]:
    """Zero-context semantic reader (G3). Nothing about how the claim was produced, and no peer review."""
    passages = [p for loc in claim.support_locators() if (p := passage(loc, snap, read, key_of)) is not None]
    return {
        "claim": claim_view(claim),
        "passages": passages,
        "deterministic_checks": deterministic_results(claim, snap, allow),
        "strongest_recorded_objection": controller_objection(snap, claim),
    }
