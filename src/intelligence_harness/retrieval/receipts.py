"""Search receipts and gap freshness (ADR-028 §4, §5; gate G2).

A receipt says what a search returned: the receiver, the query as sent, the corpus, when it ran, and the sorted
canonical ids of its results. A gap claim ("nothing in the literature does X") depends on one or more receipts.
:func:`gap_findings` is pure: given the receipts a claim depends on, every receipt in the run, the canonical ids that
have been dispositioned, and the time, it says why the claim is no longer fresh, if it is not.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from intelligence_harness.core.canonical import digest
from intelligence_harness.ledger.records import ClaimRecord, Dependency

SCHEMA = "search-receipt.v1"
REF_PREFIX = "search_receipt:"
MAX_RECEIPT_AGE_DAYS = 30
EXPIRED = "receipt_expired"
NEW_EVIDENCE = "new_evidence_unreviewed"
UNKNOWN = "receipt_unknown"
# Parameters a receiver sends when the request leaves them out. The query key fills them in, so two requests that
# send the same body get the same key (review m4).
DEFAULTS: dict[str, dict[str, Any]] = {
    "tavily.search": {"search_depth": "basic", "topic": "general", "include_raw_content": False},
}


def normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def query_parts(receiver: str, request: Mapping[str, Any]) -> tuple[str, dict[str, Any], str]:
    """(normalized query text, the other parameters, the query key).

    The key is the receiver, the normalized query and every parameter except ``limit``: a later search that asks for
    more results of the same query is the same query, and the extra results it finds count as new evidence.
    """
    params = {**DEFAULTS.get(receiver, {}), **{k: v for k, v in request.items() if k not in ("query", "limit")}}
    q = request.get("query")
    text = normalize_query(q) if isinstance(q, str) else ""
    return text, params, digest({"receiver": receiver, "query": text, "params": params})


def parse_time(stamp: str) -> datetime:
    """An ISO 8601 time with a zone. A time without one is refused: ordering naive and aware times is meaningless."""
    out = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if out.tzinfo is None:
        raise ValueError(f"time without a zone: {stamp!r}")
    return out


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    receiver: str
    query_key: str
    searched_at: str
    artifact_digest: str
    attempt_id: str
    canonical_ids: tuple[str, ...]
    seq: int = 0  # insertion order in the run, to order receipts with equal timestamps

    def dependency(self) -> Dependency:
        return Dependency(kind="artifact", ref=REF_PREFIX + self.receipt_id, digest=self.artifact_digest)


def receipt_refs(claim: ClaimRecord) -> list[Dependency]:
    return [d for d in claim.depends_on if d.kind == "artifact" and d.ref.startswith(REF_PREFIX)]


def gap_findings(
    claim: ClaimRecord,
    receipts: Mapping[str, Receipt],
    dispositioned: Collection[str],
    now: datetime,
    max_age_days: int = MAX_RECEIPT_AGE_DAYS,
) -> list[tuple[str, str]]:
    """Why ``claim`` is not fresh, as (reason, statement) pairs. Empty when fresh or not a gap claim."""
    if now.tzinfo is None:
        raise ValueError("now must carry a time zone")
    out: list[tuple[str, str]] = []
    for dep in receipt_refs(claim):
        rid = dep.ref.removeprefix(REF_PREFIX)
        r = receipts.get(rid)
        if r is None or r.artifact_digest != dep.digest:
            out.append((UNKNOWN, f"{dep.ref} is not a receipt of this run at that digest"))
            continue
        age = now - parse_time(r.searched_at)
        if age > timedelta(days=max_age_days):
            out.append((EXPIRED, f"{dep.ref} is {age.days} days old (limit {max_age_days})"))
        new: set[str] = set()
        for later in _later(r, receipts.values()):
            new |= set(later.canonical_ids) - set(r.canonical_ids)
        new -= set(dispositioned)
        if new:
            shown = ", ".join(sorted(new)[:5]) + (" ..." if len(new) > 5 else "")
            out.append((NEW_EVIDENCE, f"a later search for the query of {dep.ref} found {len(new)} new works: {shown}"))
    return out


def _later(r: Receipt, all_receipts: Iterable[Receipt]) -> list[Receipt]:
    mine = (parse_time(r.searched_at), r.seq)
    return [
        o
        for o in all_receipts
        if o.receiver == r.receiver
        and o.query_key == r.query_key
        and o.receipt_id != r.receipt_id
        and (parse_time(o.searched_at), o.seq) > mine
    ]
