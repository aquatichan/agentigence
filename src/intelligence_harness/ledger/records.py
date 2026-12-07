"""Plain, immutable ledger records (docs/01 §7, ADR-024, ADR-025).

These are what the pure functions (levels, scope, gates) read. The store
(:mod:`.store`) builds them from run.db; a bundle rebuilds them from JSON
(T-BUN-2). Nothing here touches the database or the network.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from intelligence_harness.core.canonical import digest

ClaimType = Literal["observation", "computation", "inference", "assumption", "forecast", "recommendation", "abstention"]
SOURCED_TYPES: frozenset[str] = frozenset({"observation", "inference", "recommendation"})
NO_EVIDENCE_TYPES: frozenset[str] = frozenset({"assumption", "forecast", "abstention"})

Writer = Literal["controller", "worker"]


@dataclass(frozen=True)
class Scope:
    level: str
    subject: str
    time_window: str | None = None
    population: str | None = None
    parent_scope_id: str | None = None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"level": self.level, "subject": self.subject}
        for key in ("time_window", "population", "parent_scope_id"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Scope:
        return cls(
            level=data["level"],
            subject=data["subject"],
            time_window=data.get("time_window"),
            population=data.get("population"),
            parent_scope_id=data.get("parent_scope_id"),
        )


@dataclass(frozen=True)
class Locator:
    source_id: str
    content_digest: str
    kind: str
    start: int | str
    end: int | str
    quote_digest: str | None = None

    @property
    def key(self) -> str:
        """Identity of the cited span, independent of any claim (ADR-024 §2: checks are reused across revisions)."""
        return digest([self.source_id, self.content_digest, self.kind, self.start, self.end])

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "source_id": self.source_id,
            "content_digest": self.content_digest,
            "kind": self.kind,
            "start": self.start,
            "end": self.end,
        }
        if self.quote_digest is not None:
            out["quote_digest"] = self.quote_digest
        return out

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Locator:
        return cls(
            source_id=data["source_id"],
            content_digest=data["content_digest"],
            kind=data["kind"],
            start=data["start"],
            end=data["end"],
            quote_digest=data.get("quote_digest"),
        )


@dataclass(frozen=True)
class Evidence:
    locator: Locator
    relation: Literal["supports", "contradicts", "qualifies", "context"]

    def to_json(self) -> dict[str, Any]:
        return {"locator": self.locator.to_json(), "relation": self.relation}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Evidence:
        return cls(locator=Locator.from_json(data["locator"]), relation=data["relation"])


@dataclass(frozen=True)
class Dependency:
    kind: str
    ref: str
    digest: str

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "ref": self.ref, "digest": self.digest}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Dependency:
        return cls(kind=data["kind"], ref=data["ref"], digest=data["digest"])


@dataclass(frozen=True)
class SourceRecord:
    """A pinned source. ``retrieval_*`` name the record that proves the bytes were obtained (ADR-024 §2 R1a)."""

    source_id: str
    kind: str
    title: str
    identifier: str
    content_digest: str
    existence_check: Literal["verified", "unverified", "not_found"]
    source_family: str
    quality: str
    edition: str | None = None
    requested_edition: str | None = None
    retrieval_kind: Literal["attempt", "ingest", "extraction"] | None = None
    retrieval_ref: str | None = None  # attempt id, ingestion event id, or (extraction) the parent source id
    retrieval_digest: str | None = None
    canonical_id: str | None = None  # ADR-028 §2: one source per canonical id per run (T-DR-7)
    retrieved_by: tuple[str, ...] = ()  # the lanes that retrieved it
    extractor_id: str | None = None  # extraction only (ADR-028 §3)
    extractor_digest: str | None = None

    def to_json(self) -> dict[str, Any]:
        out = dict(self.__dict__)
        out["retrieved_by"] = list(self.retrieved_by)
        return out

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> SourceRecord:
        fields = dict(data)
        fields["retrieved_by"] = tuple(fields.get("retrieved_by") or ())
        return cls(**fields)


@dataclass(frozen=True)
class ClaimRecord:
    claim_id: str
    revision: int
    run_id: str
    text: str
    claim_type: str
    claimed_scope: Scope
    evidence_scope: Scope
    evidence: tuple[Evidence, ...]
    depends_on: tuple[Dependency, ...]
    status: str = "current"
    support_status: str = "not_checked"
    reproduction_level: str = "R0"
    supersedes: str | None = None
    date_sensitive: bool = False

    @property
    def ref(self) -> str:
        return f"{self.claim_id}@{self.revision}"

    def support_locators(self) -> tuple[Locator, ...]:
        return tuple(e.locator for e in self.evidence if e.relation == "supports")

    def to_json(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "revision": self.revision,
            "run_id": self.run_id,
            "text": self.text,
            "claim_type": self.claim_type,
            "claimed_scope": self.claimed_scope.to_json(),
            "evidence_scope": self.evidence_scope.to_json(),
            "evidence": [e.to_json() for e in self.evidence],
            "depends_on": [d.to_json() for d in self.depends_on],
            "status": self.status,
            "support_status": self.support_status,
            "reproduction_level": self.reproduction_level,
            "supersedes": self.supersedes,
            "date_sensitive": self.date_sensitive,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ClaimRecord:
        return cls(
            claim_id=data["claim_id"],
            revision=int(data["revision"]),
            run_id=data["run_id"],
            text=data["text"],
            claim_type=data["claim_type"],
            claimed_scope=Scope.from_json(data["claimed_scope"]),
            evidence_scope=Scope.from_json(data["evidence_scope"]),
            evidence=tuple(Evidence.from_json(e) for e in data["evidence"]),
            depends_on=tuple(Dependency.from_json(d) for d in data["depends_on"]),
            status=data.get("status", "current"),
            support_status=data.get("support_status", "not_checked"),
            reproduction_level=data.get("reproduction_level", "R0"),
            supersedes=data.get("supersedes"),
            date_sensitive=bool(data.get("date_sensitive", False)),
        )


@dataclass(frozen=True)
class ReviewRecord:
    """A review artifact. A *check record* is one that :func:`is_check_record` accepts (ADR-024 §1)."""

    review_id: str
    audit_kind: str
    verdict: str
    deterministic: bool
    writer: Writer
    subject_ids: tuple[str, ...]
    subject_digests: tuple[str, ...]
    checker_id: str | None = None
    checker_digest: str | None = None
    attempt_id: str | None = None
    independence: Mapping[str, Any] = field(default_factory=dict)
    per_claim: tuple[Mapping[str, str], ...] = ()
    result: Mapping[str, Any] = field(default_factory=dict)
    stale: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "review_id": self.review_id,
            "audit_kind": self.audit_kind,
            "verdict": self.verdict,
            "deterministic": self.deterministic,
            "writer": self.writer,
            "subject_ids": list(self.subject_ids),
            "subject_digests": list(self.subject_digests),
            "checker_id": self.checker_id,
            "checker_digest": self.checker_digest,
            "attempt_id": self.attempt_id,
            "independence": dict(self.independence),
            "per_claim": [dict(p) for p in self.per_claim],
            "result": dict(self.result),
            "stale": self.stale,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ReviewRecord:
        return cls(
            review_id=data["review_id"],
            audit_kind=data["audit_kind"],
            verdict=data["verdict"],
            deterministic=bool(data["deterministic"]),
            writer=data["writer"],
            subject_ids=tuple(data["subject_ids"]),
            subject_digests=tuple(data["subject_digests"]),
            checker_id=data.get("checker_id"),
            checker_digest=data.get("checker_digest"),
            attempt_id=data.get("attempt_id"),
            independence=dict(data.get("independence") or {}),
            per_claim=tuple(dict(p) for p in data.get("per_claim") or ()),
            result=dict(data.get("result") or {}),
            stale=bool(data.get("stale", False)),
        )


@dataclass(frozen=True)
class ObjectionRecord:
    objection_id: str
    claim_ids: tuple[str, ...]
    raised_by: str
    kind: str
    statement: str
    evidence: tuple[Locator, ...] = ()
    status: str = "open"
    resolution_note: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "objection_id": self.objection_id,
            "claim_ids": list(self.claim_ids),
            "raised_by": self.raised_by,
            "kind": self.kind,
            "statement": self.statement,
            "evidence": [loc.to_json() for loc in self.evidence],
            "status": self.status,
            "resolution_note": self.resolution_note,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ObjectionRecord:
        return cls(
            objection_id=data["objection_id"],
            claim_ids=tuple(data["claim_ids"]),
            raised_by=data["raised_by"],
            kind=data["kind"],
            statement=data["statement"],
            evidence=tuple(Locator.from_json(e) for e in data.get("evidence") or ()),
            status=data.get("status", "open"),
            resolution_note=data.get("resolution_note"),
        )


@dataclass(frozen=True)
class LedgerSnapshot:
    """The current revision of every claim in a run, with the sources, reviews and objections they refer to."""

    run_id: str
    claims: tuple[ClaimRecord, ...]
    sources: Mapping[str, SourceRecord]
    reviews: tuple[ReviewRecord, ...]
    objections: tuple[ObjectionRecord, ...]
    scope_registry: Mapping[str, str] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "claims": [c.to_json() for c in sorted(self.claims, key=lambda c: c.claim_id)],
            "sources": {k: self.sources[k].to_json() for k in sorted(self.sources)},
            "reviews": [r.to_json() for r in sorted(self.reviews, key=lambda r: r.review_id)],
            "objections": [o.to_json() for o in sorted(self.objections, key=lambda o: o.objection_id)],
            "scope_registry": dict(sorted(self.scope_registry.items())),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> LedgerSnapshot:
        return cls(
            run_id=data["run_id"],
            claims=tuple(ClaimRecord.from_json(c) for c in data["claims"]),
            sources={k: SourceRecord.from_json(v) for k, v in data["sources"].items()},
            reviews=tuple(ReviewRecord.from_json(r) for r in data["reviews"]),
            objections=tuple(ObjectionRecord.from_json(o) for o in data["objections"]),
            scope_registry=dict(data.get("scope_registry") or {}),
        )

    @property
    def digest(self) -> str:
        """ADR-025 §1: the export fence compares this against the digest a gate result was computed over."""
        return digest(self.to_json())

    def claim(self, claim_id: str) -> ClaimRecord:
        for c in self.claims:
            if c.claim_id == claim_id:
                return c
        raise KeyError(claim_id)

    def reviews_for(self, claim_id: str) -> tuple[ReviewRecord, ...]:
        return tuple(r for r in self.reviews if claim_id in r.subject_ids and not r.stale)

    def objections_for(self, claim_id: str) -> tuple[ObjectionRecord, ...]:
        return tuple(o for o in self.objections if claim_id in o.claim_ids)


CheckerAllowlist = Mapping[str, str]  # checker package id -> current package digest


def is_check_record(review: ReviewRecord, allowlist: CheckerAllowlist) -> bool:
    """ADR-024 §1: trust where a deterministic record came from, never the flag alone."""
    return (
        review.deterministic
        and review.writer == "controller"
        and review.checker_id is not None
        and review.checker_digest is not None
        and allowlist.get(review.checker_id) == review.checker_digest
        and not review.stale
    )
