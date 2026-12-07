"""Reproduction levels R0-R2, computed from records only (docs/01 §7, ADR-024, invariants I3 and I8).

``compute_level`` is pure. It reads source records, and check records that pass
:func:`is_check_record`. It never reads claim text, semantic reviews or
objections, so no model output can raise a level (T-INV-5). v0.1 caps the
result at R2 (ADR-024 §6).
"""

from __future__ import annotations

from .records import (
    NO_EVIDENCE_TYPES,
    SOURCED_TYPES,
    CheckerAllowlist,
    ClaimRecord,
    LedgerSnapshot,
    Locator,
    SourceRecord,
)
from .support import locator_check, locator_verdict

MAX_LEVEL_V01 = "R2"


def _has_dep(claim: ClaimRecord, kind: str, digest: str, ref: str | None = None) -> bool:
    return any(d.kind == kind and d.digest == digest and (ref is None or d.ref == ref) for d in claim.depends_on)


def _retrieved(src: SourceRecord) -> bool:
    """ADR-024 §2 R1 (a): a record proves these exact bytes were obtained."""
    return (
        src.existence_check == "verified"
        and src.retrieval_kind in ("attempt", "ingest")
        and src.retrieval_ref is not None
        and src.retrieval_digest == src.content_digest
    )


def r1_holds(claim: ClaimRecord, loc: Locator, snap: LedgerSnapshot, allowlist: CheckerAllowlist) -> bool:
    """ADR-024 §2 R1 (a) and (b) for one support locator, with the ADR-028 §3 amendment for derived sources."""
    src = snap.sources.get(loc.source_id)
    if src is None or src.content_digest != loc.content_digest or not _has_dep(claim, "source", loc.content_digest):
        return False
    if src.retrieval_kind != "extraction":
        return _retrieved(src)
    parent = snap.sources.get(src.retrieval_ref or "")
    return (
        parent is not None
        and parent.retrieval_kind != "extraction"
        and _retrieved(parent)
        and src.existence_check == "verified"
        and src.retrieval_digest == src.content_digest
        and src.extractor_id is not None
        and src.extractor_digest is not None
        and allowlist.get(src.extractor_id) == src.extractor_digest
        and _has_dep(claim, "source", parent.content_digest)
        and _has_dep(claim, "package", src.extractor_digest, ref=src.extractor_id)
    )


def r2_holds(claim: ClaimRecord, loc: Locator, snap: LedgerSnapshot, allowlist: CheckerAllowlist) -> bool:
    """ADR-024 §2 R2 (a)-(c) for one support locator, given R1. Uses the newest check of that span."""
    if loc.quote_digest is None:
        return False
    if locator_verdict(snap, loc, allowlist) != "PASS":
        return False
    review = locator_check(snap, loc, allowlist)
    assert review is not None
    assert review.checker_digest is not None and review.checker_id is not None  # is_check_record guarantees it
    return _has_dep(claim, "package", review.checker_digest, ref=review.checker_id)


def compute_level(claim: ClaimRecord, snap: LedgerSnapshot, allowlist: CheckerAllowlist) -> str:
    if claim.claim_type in NO_EVIDENCE_TYPES:
        return "R0"
    if claim.claim_type not in SOURCED_TYPES:
        # computation: v0.1 produces no execution records (ADR-024 §5), so nothing can lift it.
        return "R0"
    locs = claim.support_locators()
    if not locs:
        return "R0"
    if not all(r1_holds(claim, loc, snap, allowlist) for loc in locs):
        return "R0"
    if not all(r2_holds(claim, loc, snap, allowlist) for loc in locs):
        return "R1"
    return MAX_LEVEL_V01
