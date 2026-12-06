"""Support status from check records and reviews (docs/07 §1, T-EV-1..3, ADR-025 §3 and §6).

Pure. The order of precedence is fixed:

1. Claims of type assumption, forecast and abstention are ``not_applicable``. Computation claims are
   ``not_checked`` in v0.1, because nothing produces execution records (ADR-024 §5).
2. A support source that is not ``verified`` makes the claim ``not_checked`` (T-EV-1).
3. Every support locator needs a locator check. A missing check or an ERROR leaves the claim ``not_checked``.
   A FAIL (including a quote that does not match a reused check) discards that locator (T-EV-2). With
   every locator discarded the claim is ``unsupported``; with some discarded it is at most
   ``partially_supported``.
4. The number, unit and edition check: FAIL makes the claim ``unsupported``, and no semantic review can
   override it (T-EV-3). A missing check or an ERROR leaves the claim ``not_checked``.
5. Only then does the newest semantic (entailment) review count, and only if its verdict is PASS or WARN and
   its status is in the fixed vocabulary. Otherwise the claim is ``not_checked``.
6. A ``supported`` verdict is capped at ``partially_supported`` while the claim has an open counterexample
   objection with evidence, or while its claimed scope is WIDER than its evidence scope.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from . import scope
from .records import (
    NO_EVIDENCE_TYPES,
    CheckerAllowlist,
    ClaimRecord,
    LedgerSnapshot,
    Locator,
    ObjectionRecord,
    ReviewRecord,
    is_check_record,
)

LOCATOR_CHECKER = "agentigence/locator-match"
NUMERIC_CHECKER = "agentigence/numeric-unit-edition"
OPEN_OBJECTION = frozenset({"open", "unresolved_disclosed"})
SUPPORT_STATUSES = frozenset(
    {"supported", "partially_supported", "contradicted", "unsupported", "not_checked", "not_applicable"}
)
SEMANTIC_STATUSES = frozenset({"supported", "partially_supported", "contradicted", "unsupported"})
USABLE_REVIEW = frozenset({"PASS", "WARN"})


def latest(reviews: Iterable[ReviewRecord], pred: Callable[[ReviewRecord], bool]) -> ReviewRecord | None:
    """Newest matching review. Review ids are ULIDs, so id order is creation order."""
    matching = [r for r in reviews if not r.stale and pred(r)]
    return max(matching, key=lambda r: r.review_id) if matching else None


def locator_check(snap: LedgerSnapshot, loc: Locator, allow: CheckerAllowlist) -> ReviewRecord | None:
    return latest(
        snap.reviews,
        lambda r: (
            r.audit_kind == "locator_match"
            and r.checker_id == LOCATOR_CHECKER
            and is_check_record(r, allow)
            and r.result.get("locator_key") == loc.key
            and loc.content_digest in r.subject_digests
        ),
    )


def locator_verdict(snap: LedgerSnapshot, loc: Locator, allow: CheckerAllowlist) -> str | None:
    """PASS, FAIL or ERROR for this locator *including its quote_digest*, or None when never checked.

    A check record is keyed by the span, not by the quote, so a record can be reused by a claim that quotes
    the same span differently. The quote is compared here, every time, against the span digest the checker
    computed from the stored bytes (review B2). The record's own verdict only says whether the span resolved.
    """
    check = locator_check(snap, loc, allow)
    if check is None:
        return None
    span = check.result.get("span_digest")
    if check.verdict not in ("PASS", "FAIL") or (check.verdict == "FAIL" and span is None):
        return check.verdict  # ERROR, or a span that does not resolve at all
    if loc.quote_digest is None:
        return "ERROR"
    return "PASS" if span == loc.quote_digest else "FAIL"


def numeric_check(snap: LedgerSnapshot, claim: ClaimRecord, allow: CheckerAllowlist) -> ReviewRecord | None:
    return latest(
        snap.reviews,
        lambda r: (
            r.audit_kind == "numeric_recompute"
            and r.checker_id == NUMERIC_CHECKER
            and is_check_record(r, allow)
            and claim.ref in r.subject_ids
        ),
    )


def semantic_review(snap: LedgerSnapshot, claim: ClaimRecord) -> ReviewRecord | None:
    return latest(snap.reviews, lambda r: r.audit_kind == "entailment" and claim.ref in r.subject_ids)


def semantic_status(review: ReviewRecord, claim: ClaimRecord) -> str | None:
    """The reader's status for this claim, only from a usable review and only from the fixed vocabulary."""
    if review.verdict not in USABLE_REVIEW:
        return None
    for entry in review.per_claim:
        if entry.get("claim_id") in (claim.claim_id, claim.ref):
            status = entry.get("support_status")
            return status if status in SEMANTIC_STATUSES else None
    return None


def open_counterexamples(snap: LedgerSnapshot, claim: ClaimRecord) -> list[ObjectionRecord]:
    return [
        o
        for o in snap.objections_for(claim.claim_id)
        if o.kind == "counterexample" and o.status in OPEN_OBJECTION and o.evidence
    ]


def scope_order(snap: LedgerSnapshot, claim: ClaimRecord) -> scope.Order:
    return scope.compare(claim.claimed_scope, claim.evidence_scope, snap.scope_registry)


def derive_support(claim: ClaimRecord, snap: LedgerSnapshot, allow: CheckerAllowlist) -> str:
    if claim.claim_type in NO_EVIDENCE_TYPES:
        return "not_applicable"
    if claim.claim_type == "computation":
        return "not_checked"
    locs = claim.support_locators()
    if not locs:
        return "not_checked"
    for loc in locs:
        src = snap.sources.get(loc.source_id)
        if src is None or src.existence_check != "verified":
            return "not_checked"
    verdicts = [locator_verdict(snap, loc, allow) for loc in locs]
    if any(v is None or v not in ("PASS", "FAIL") for v in verdicts):
        return "not_checked"
    if "PASS" not in verdicts:
        return "unsupported"
    some_failed = "FAIL" in verdicts
    numeric = numeric_check(snap, claim, allow)
    if numeric is None or numeric.verdict not in ("PASS", "FAIL", "NOT_APPLICABLE"):
        return "not_checked"
    if numeric.verdict == "FAIL":
        return "unsupported"
    review = semantic_review(snap, claim)
    status = semantic_status(review, claim) if review else None
    if status is None:
        return "not_checked"
    if status == "supported" and (
        some_failed or open_counterexamples(snap, claim) or scope_order(snap, claim) is scope.Order.WIDER
    ):
        return "partially_supported"
    return status
