"""What a run may render as current, the anchor check (export.v1), and the export decision (ADR-025 §4-§5).

The renderer (H08/H10-slim) produces a ``brief-document.v1`` object::

    {"format": "brief-document.v1", "run_id": ..., "ledger_digest": ..., "completion": "complete" | "partial",
     "sections": [{"kind": "header" | "legend" | "body" | "not_checked" | "unresolved" | "stale" | "narrowed"
                           | "withdrawn",
                   "sentences": [{"text": ..., "factual": true, "anchors": ["<claim_id>@<revision>"],
                                  "discloses": ["<objection_id>", ...]}]}]}

The markdown a person reads is rendered from that object, so the anchor check
reads structure, not prose.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot

from .engine import PASSING, GateResult, aggregate, policy_digest

SECTIONS = ("header", "legend", "body", "not_checked", "unresolved", "stale", "narrowed", "withdrawn")
OPEN_OBJECTION = frozenset({"open"})  # unresolved_disclosed is rendered with the claim, disclosed
EXPORT_RULES = frozenset(
    {
        "anchors",
        "current_only_in_body",
        "list_every_non_current_claim",
        "no_unexecuted_computation_results",
        "partial_header",
    }
)


def plan_section(claim: ClaimRecord, snap: LedgerSnapshot, evidence: GateResult) -> str:
    """ADR-025 §5: the one section a claim may appear in. Only 'body' renders it as current."""
    if claim.status == "stale":
        return "stale"
    if claim.status == "withdrawn":
        return "withdrawn"
    if claim.status == "narrowed":
        return "narrowed"
    if claim.status != "current":
        return "unresolved"
    if any(o.status in OPEN_OBJECTION for o in snap.objections_for(claim.claim_id)):
        return "unresolved"
    if claim.support_status in ("not_checked", "not_applicable") or claim.claim_type == "computation":
        return "not_checked"
    if evidence.snapshot_digest != snap.digest:
        return "unresolved"
    verdict = evidence.claim_verdict(claim.ref)
    if verdict is None or verdict not in PASSING:
        return "unresolved"
    return "body"


def plan(snap: LedgerSnapshot, evidence: GateResult) -> dict[str, str]:
    return {c.claim_id: plan_section(c, snap, evidence) for c in snap.claims}


def evaluate_export(
    gate_id: str,
    policy: Mapping[str, Any],
    snap: LedgerSnapshot,
    document: Mapping[str, Any] | None,
    evidence: GateResult | None,
) -> GateResult:
    """export.v1 over a rendered document. Every failure is recorded with its reason.

    The export rules are not switchable: a policy that names a different set is refused rather than
    silently evaluated with fewer checks.
    """
    if set(policy["rules"]) != EXPORT_RULES:
        raise ValueError(f"export policy rules {sorted(policy['rules'])} differ from {sorted(EXPORT_RULES)}")
    base = {
        "gate_id": gate_id,
        "policy_id": policy["policy_id"],
        "policy_digest": policy_digest(policy),
        "snapshot_digest": snap.digest,
    }
    if evidence is None:
        return GateResult(**base, verdict="BLOCKED", reasons=("no evidence gate result",))
    if evidence.snapshot_digest != snap.digest:
        return GateResult(**base, verdict="STALE", reasons=("evidence gate result is for an older ledger",))
    if document is None:
        return GateResult(**base, verdict="BLOCKED", reasons=("no rendered document",))
    inputs = {"evidence_gate": evidence.snapshot_digest}
    if document.get("format") != "brief-document.v1" or document.get("run_id") != snap.run_id:
        return GateResult(**base, verdict="FAIL", reasons=("document is not a brief-document.v1 for this run",))
    if document.get("ledger_digest") != snap.digest:
        return GateResult(**base, verdict="STALE", reasons=("document was rendered from an older ledger",))

    reasons: list[str] = []
    verdicts: list[str] = []

    def flag(verdict: str, reason: str) -> None:
        verdicts.append(verdict)
        reasons.append(reason)

    sections = plan(snap, evidence)
    current = {c.ref: c for c in snap.claims}
    by_id = {c.claim_id: c for c in snap.claims}
    seen: dict[str, set[str]] = {}
    disclosed: set[str] = set()
    for section in document.get("sections", []):
        kind = section.get("kind")
        if kind not in SECTIONS:
            flag("FAIL", f"unknown section {kind!r}")
            continue
        for sentence in section.get("sentences", []):
            anchors = list(sentence.get("anchors") or [])
            if sentence.get("factual", True) and kind not in ("header", "legend") and not anchors:
                flag("FAIL", f"factual sentence without an anchor in {kind}: {str(sentence.get('text'))[:60]!r}")
            for oid in sentence.get("discloses") or []:
                disclosed.add(str(oid))
            for ref in anchors:
                claim = current.get(ref)
                if claim is None:
                    claim_id = ref.split("@", 1)[0]
                    if claim_id in by_id:
                        flag("STALE", f"anchor {ref} is not the current revision ({by_id[claim_id].ref})")
                    else:
                        flag("FAIL", f"anchor {ref} names no claim in the ledger")
                    continue
                seen.setdefault(claim.claim_id, set()).add(kind)
                if kind == "body" and sections[claim.claim_id] != "body":
                    flag("FAIL", f"{ref} rendered as current but belongs in {sections[claim.claim_id]}")
                if kind == "body" and claim.claim_type == "computation":
                    flag("FAIL", f"{ref} is a computation without an execution record, stated as a result")
    for claim_id, section in sorted(sections.items()):
        if section != "body" and section not in seen.get(claim_id, set()):
            flag("FAIL", f"{by_id[claim_id].ref} must be listed in {section} (I11)")
    for claim_id, section in sorted(sections.items()):
        if section != "body":
            continue
        for o in snap.objections_for(claim_id):
            if o.status == "unresolved_disclosed" and o.objection_id not in disclosed:
                flag("FAIL", f"objection {o.objection_id} on {by_id[claim_id].ref} is not disclosed (I11)")
    evidence_resolved = evidence.verdict in PASSING
    completion = document.get("completion")
    if not evidence_resolved and completion != "partial":
        flag("FAIL", f"evidence gate is {evidence.verdict} but the document does not say partial")
    if completion not in ("complete", "partial"):
        flag("FAIL", f"completion {completion!r} is not complete or partial")
    verdict = aggregate(verdicts) if verdicts else "PASS"
    return GateResult(**base, verdict=verdict, reasons=tuple(reasons), inputs=inputs)


# ---------------------------------------------------------------------- export decision


@dataclass(frozen=True)
class ExportDecision:
    report_allowed: bool
    bundle_allowed: bool
    completion: str
    reasons: tuple[str, ...]


def export_decision(
    run_state: str, current_digest: str, evidence: GateResult | None, export: GateResult | None
) -> ExportDecision:
    """ADR-025 §4 table. Callers must pass gate results re-evaluated against ``current_digest`` when stale."""
    reasons: list[str] = []
    for name, gate in (("evidence_gate", evidence), ("export_gate", export)):
        if gate is not None and gate.snapshot_digest != current_digest:
            raise ValueError(f"{name} result is stale; re-evaluate before deciding export")
    completion = {"COMPLETED": "complete", "PARTIAL": "partial", "FAILED": "failed"}.get(run_state)
    if completion is None:
        return ExportDecision(False, False, "in_progress", (f"run is {run_state}, not finished",))
    report = completion in ("complete", "partial")
    if completion == "failed":
        reasons.append("run FAILED: audit bundle only")
    if export is None or export.verdict not in PASSING:
        report = False
        reasons.append(f"export_gate is {export.verdict if export else 'missing'}: report refused")
    if completion == "complete" and (evidence is None or evidence.verdict not in PASSING):
        # The ledger changed after the run completed (e.g. a source was invalidated). Never export it as complete.
        report = False
        reasons.append(f"evidence_gate is now {evidence.verdict if evidence else 'missing'}: report refused")
    return ExportDecision(report, True, completion, tuple(reasons))
