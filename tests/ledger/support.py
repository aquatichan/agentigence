"""Ledger fixtures: a controller with one run, a ledger, and helpers that build claims citing real bytes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from intelligence_harness.control.controller import Controller
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.ledger.records import ClaimRecord, Dependency, Evidence, Locator, Scope, SourceRecord
from intelligence_harness.ledger.store import Ledger

from ..control.support import make_run

OPEN: list[Controller] = []

SCOPE = Scope(level="domain", subject="EU electricity", time_window="2023", population="households")
SOURCE_META: dict[str, Any] = {
    "kind": "document",
    "title": "Fixture report",
    "identifier": "file:fixture.txt",
    "source_family": "fixture",
    "quality": "primary",
}
TEXT = (
    b"Line one is context.\n"
    b"Household electricity prices in the EU rose 12% in 2023.\n"
    b"The average household used 3.2 MWh.\n"
)
REVIEWER: dict[str, Any] = {
    "executor": {"requested": "m", "returned": "m", "provider_family": "x", "identity_source": "provider-reported"},
    "reviewer": {"requested": "r", "returned": "r", "provider_family": "y", "identity_source": "provider-reported"},
    "fresh_context": True,
    "saw_executor_conclusions": False,
    "independent_retrieval": False,
    "read_primary_artifacts": True,
    "recomputed": False,
    "shared_source_families": [],
    "shared_prompt_template_digest": None,
    "measured_catch_rate": None,
}


@dataclass
class Env:
    ctrl: Controller
    ledger: Ledger
    run_id: str

    def ingest(self, data: bytes = TEXT, **meta: Any) -> SourceRecord:
        return self.ledger.ingest_source(self.run_id, data, **{**SOURCE_META, **meta})

    def locator(self, src: SourceRecord, data: bytes, needle: bytes, *, quote: bytes | None = None) -> Locator:
        start = data.index(needle)
        return Locator(
            source_id=src.source_id,
            content_digest=src.content_digest,
            kind="byte_range",
            start=start,
            end=start + len(needle),
            quote_digest=sha256_bytes(quote if quote is not None else needle),
        )

    def deps(self, locs: Sequence[Locator]) -> list[Dependency]:
        out = [Dependency("source", loc.source_id, loc.content_digest) for loc in locs]
        checker = "agentigence/locator-match"
        out.append(Dependency("package", checker, self.ledger.allow[checker]))
        return out

    def claim(
        self,
        text: str,
        locs: Sequence[Locator],
        *,
        claim_type: str = "observation",
        claimed: Scope = SCOPE,
        evidence: Scope = SCOPE,
        deps: Sequence[Dependency] | None = None,
    ) -> ClaimRecord:
        return self.ledger.add_claim(
            self.run_id,
            text=text,
            claim_type=claim_type,
            claimed_scope=claimed,
            evidence_scope=evidence,
            evidence=[Evidence(loc, "supports") for loc in locs],
            depends_on=self.deps(locs) if deps is None else deps,
        )

    def semantic(self, claim: ClaimRecord, status: str = "supported", verdict: str = "PASS") -> str:
        return self.ledger.add_review(
            self.run_id,
            audit_kind="entailment",
            verdict=verdict,
            subject_ids=[claim.ref],
            subject_digests=[sha256_bytes(claim.text.encode())],
            independence=REVIEWER,
            per_claim=[{"claim_id": claim.claim_id, "support_status": status, "reason": "fixture"}],
        )

    def checked(self, claim: ClaimRecord) -> ClaimRecord:
        self.ledger.run_checks(self.run_id, [claim.claim_id])
        self.ledger.refresh(self.run_id)
        return self.ledger.current(claim.claim_id)


def new_env(tmp_path: Path) -> Env:
    ctrl = Controller(tmp_path)
    OPEN.append(ctrl)
    run_id = make_run(ctrl)
    return Env(ctrl, Ledger(ctrl), run_id)
