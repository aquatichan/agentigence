"""Pure gate evaluation (docs/07 §1, ADR-025 §1-§5).

``evaluate(policy, snapshot, ...)`` returns a :class:`GateResult`. It is a pure
function of the policy, the ledger snapshot, the checker allowlist and (for
``export.v1``) the rendered document and the evidence gate's result. Nothing in
here calls a model.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from intelligence_harness.core.canonical import digest
from intelligence_harness.ledger import scope, support
from intelligence_harness.ledger.records import CheckerAllowlist, ClaimRecord, LedgerSnapshot

PASSING = frozenset({"PASS", "WARN", "NOT_APPLICABLE"})
UNRESOLVED_ORDER = ("ERROR", "BLOCKED", "STALE", "REVIEW_UNAVAILABLE", "PROVISIONAL")
ALL_VERDICTS = frozenset({"PASS", "WARN", "FAIL", "NOT_APPLICABLE", *UNRESOLVED_ORDER})


def aggregate(verdicts: Sequence[str]) -> str:
    """ADR-025 §2. REVIEW_UNAVAILABLE never becomes PASS or WARN."""
    unknown = set(verdicts) - ALL_VERDICTS
    if unknown:
        raise ValueError(f"unknown verdicts {sorted(unknown)}")
    if "FAIL" in verdicts:
        return "FAIL"
    for v in UNRESOLVED_ORDER:
        if v in verdicts:
            return v
    if "WARN" in verdicts:
        return "WARN"
    return "PASS"


def outcome(verdict: str) -> str:
    """Map a gate verdict to the controller's three outcomes."""
    if verdict == "FAIL":
        return "fail"
    return "pass" if verdict in PASSING else "unresolved"


@dataclass(frozen=True)
class ClaimOutcome:
    claim_ref: str
    verdict: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class GateResult:
    gate_id: str
    policy_id: str
    policy_digest: str
    snapshot_digest: str
    verdict: str
    per_claim: tuple[ClaimOutcome, ...] = ()
    reasons: tuple[str, ...] = ()
    inputs: Mapping[str, str] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "gate_id": self.gate_id,
            "policy_id": self.policy_id,
            "policy_digest": self.policy_digest,
            "snapshot_digest": self.snapshot_digest,
            "verdict": self.verdict,
            "per_claim": [
                {"claim_ref": c.claim_ref, "verdict": c.verdict, "reasons": list(c.reasons)} for c in self.per_claim
            ],
            "reasons": list(self.reasons),
            "inputs": dict(self.inputs),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> GateResult:
        return cls(
            gate_id=data["gate_id"],
            policy_id=data["policy_id"],
            policy_digest=data["policy_digest"],
            snapshot_digest=data["snapshot_digest"],
            verdict=data["verdict"],
            per_claim=tuple(
                ClaimOutcome(c["claim_ref"], c["verdict"], tuple(c["reasons"])) for c in data.get("per_claim", [])
            ),
            reasons=tuple(data.get("reasons", [])),
            inputs=dict(data.get("inputs") or {}),
        )

    def claim_verdict(self, claim_ref: str) -> str | None:
        for c in self.per_claim:
            if c.claim_ref == claim_ref:
                return c.verdict
        return None


# ---------------------------------------------------------------------- policies


def load_policy(policy_id: str) -> dict[str, Any]:
    text = resources.files("intelligence_harness.policies").joinpath(f"{policy_id}.json").read_text(encoding="utf-8")
    policy: dict[str, Any] = json.loads(text)
    if policy.get("policy_id") != policy_id:
        raise ValueError(f"policy file {policy_id}.json declares {policy.get('policy_id')!r}")
    return policy


def policy_digest(policy: Mapping[str, Any]) -> str:
    return digest(dict(policy))


# ---------------------------------------------------------------------- brief.v1


def _brief_claim(claim: ClaimRecord, snap: LedgerSnapshot, allow: CheckerAllowlist, rules: set[str]) -> ClaimOutcome:
    out: list[tuple[str, str]] = []
    if claim.status == "stale":
        return ClaimOutcome(claim.ref, "STALE", ("claim is stale; its dependencies changed",))
    if claim.status == "withdrawn":
        return ClaimOutcome(claim.ref, "NOT_APPLICABLE", ("withdrawn",))
    status = claim.support_status
    locs = claim.support_locators()
    checks = {loc.key: support.locator_verdict(snap, loc, allow) for loc in locs}
    numeric = support.numeric_check(snap, claim, allow)
    if "deterministic_pass_for_supported" in rules and status == "supported":
        bad = [k for k, v in checks.items() if v != "PASS"]
        if not locs or bad:
            out.append(("FAIL", f"marked supported but {len(bad) or 'no'} locator check(s) did not PASS"))
        if numeric is None or numeric.verdict not in ("PASS", "NOT_APPLICABLE"):
            out.append(("FAIL", "marked supported but the number/unit/edition check did not PASS"))
    if (
        "no_supported_with_open_counterexample" in rules
        and status == "supported"
        and support.open_counterexamples(snap, claim)
    ):
        out.append(("FAIL", "marked supported with an open counterexample objection that has evidence"))
    if "semantic_review_for_checked" in rules and "PASS" in checks.values():
        review = support.semantic_review(snap, claim)
        if review is None or review.verdict == "REVIEW_UNAVAILABLE":
            out.append(("REVIEW_UNAVAILABLE", "deterministic checks passed but no semantic review is available"))
        elif review.verdict not in support.USABLE_REVIEW or support.semantic_status(review, claim) is None:
            out.append(("ERROR", f"semantic review {review.review_id} is {review.verdict} or has no valid status"))
    if "list_not_checked" in rules and status == "not_checked":
        out.append(("WARN", "not checked; listed in the brief"))
    if "scope_order" in rules and claim.claim_type not in ("assumption", "forecast", "abstention"):
        order = support.scope_order(snap, claim)
        if order is scope.Order.WIDER:
            out.append(
                ("FAIL", "claimed scope is wider than the evidence scope and the claim is marked supported")
                if status == "supported"
                else ("WARN", "claimed scope is wider than the evidence scope (scope_inflation)")
            )
        elif order in (scope.Order.OVERLAPPING, scope.Order.INCOMPARABLE, scope.Order.UNKNOWN):
            out.append(("WARN", f"scope not shown to match the evidence: {order.value} (scope_unverified)"))
    if not out:
        return ClaimOutcome(claim.ref, "PASS", ())
    return ClaimOutcome(claim.ref, aggregate([v for v, _ in out]), tuple(r for _, r in out))


def evaluate_brief(
    gate_id: str, policy: Mapping[str, Any], snap: LedgerSnapshot, allow: CheckerAllowlist
) -> GateResult:
    rules = set(policy["rules"])
    per_claim = tuple(_brief_claim(c, snap, allow, rules) for c in sorted(snap.claims, key=lambda c: c.claim_id))
    reasons: list[str] = []
    if not per_claim:
        verdict = "BLOCKED"
        reasons.append("the ledger holds no claims")
    else:
        verdict = aggregate([c.verdict for c in per_claim])
    return GateResult(
        gate_id=gate_id,
        policy_id=policy["policy_id"],
        policy_digest=policy_digest(policy),
        snapshot_digest=snap.digest,
        verdict=verdict,
        per_claim=per_claim,
        reasons=tuple(reasons),
    )
