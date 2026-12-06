"""Gate aggregation, brief.v1, export.v1, the export decision and the controller wiring (ADR-025). T-IND-1/2."""

from __future__ import annotations

import itertools
from dataclasses import replace
from typing import Any

import pytest

from intelligence_harness.control.compile import lock_for
from intelligence_harness.gates.engine import ALL_VERDICTS, aggregate, evaluate_brief, load_policy, outcome
from intelligence_harness.gates.export import evaluate_export, export_decision, plan
from intelligence_harness.gates.hook import LedgerGates
from intelligence_harness.ledger.independence import label
from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot, ReviewRecord

from ..control.support import MockWorker, node, workflow
from ..ledger.support import REVIEWER, TEXT, Env

NEEDLE = b"Household electricity prices in the EU rose 12% in 2023."
BRIEF = load_policy("brief.v1")
EXPORT = load_policy("export.v1")

# ---------------------------------------------------------------------- aggregation


@pytest.mark.parametrize(("a", "b"), list(itertools.product(sorted(ALL_VERDICTS), repeat=2)))
def test_aggregate_pairs(a: str, b: str) -> None:
    got = aggregate([a, b])
    if "FAIL" in (a, b):
        assert got == "FAIL"
    elif {"ERROR", "BLOCKED", "STALE", "REVIEW_UNAVAILABLE", "PROVISIONAL"} & {a, b}:
        assert outcome(got) == "unresolved"
    elif "WARN" in (a, b):
        assert got == "WARN"
    else:
        assert got == "PASS"
    if "REVIEW_UNAVAILABLE" in (a, b):
        assert got not in ("PASS", "WARN")


def test_unresolved_order_is_fixed() -> None:
    assert aggregate(["PROVISIONAL", "REVIEW_UNAVAILABLE", "STALE", "BLOCKED", "ERROR"]) == "ERROR"
    assert aggregate(["PROVISIONAL", "REVIEW_UNAVAILABLE", "STALE"]) == "STALE"
    with pytest.raises(ValueError):
        aggregate(["MAYBE"])


# ---------------------------------------------------------------------- brief.v1


def _supported(env: Env) -> ClaimRecord:
    src = env.ingest()
    claim = env.claim("EU household electricity prices rose 12% in 2023.", [env.locator(src, TEXT, NEEDLE)])
    env.semantic(claim)
    return env.checked(claim)


def _brief(env: Env) -> Any:
    return evaluate_brief("evidence_gate", BRIEF, env.ledger.snapshot(env.run_id), env.ledger.allow)


def test_brief_passes_a_fully_checked_claim(env: Env) -> None:
    _supported(env)
    assert _brief(env).verdict == "PASS"


def test_brief_blocks_an_empty_ledger(env: Env) -> None:
    assert _brief(env).verdict == "BLOCKED"


def test_review_unavailable_blocks_the_gate(env: Env) -> None:
    src = env.ingest()
    claim = env.claim("EU household electricity prices rose 12% in 2023.", [env.locator(src, TEXT, NEEDLE)])
    env.semantic(claim, status="supported", verdict="REVIEW_UNAVAILABLE")
    out = env.checked(claim)
    assert out.support_status == "not_checked"
    result = _brief(env)
    assert result.verdict == "REVIEW_UNAVAILABLE"
    assert outcome(result.verdict) == "unresolved"


def test_not_checked_claims_warn_and_are_listed(env: Env) -> None:
    env.checked(env.claim("No evidence yet.", []))
    result = _brief(env)
    assert result.verdict == "WARN"
    assert "not checked" in result.per_claim[0].reasons[0]


def test_a_claim_that_fails_is_not_a_gate_that_fails(env: Env) -> None:
    """ADR-025 §3: a number mismatch makes the claim unsupported; the gate still resolves."""
    src = env.ingest()
    claim = env.claim(
        "The average household used 3.2 GWh.", [env.locator(src, TEXT, b"The average household used 3.2 MWh.")]
    )
    env.semantic(claim)
    assert env.checked(claim).support_status == "unsupported"
    assert outcome(_brief(env).verdict) == "pass"


def test_supported_without_passing_checks_is_an_integrity_fail(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    no_checks = replace(snap, reviews=tuple(r for r in snap.reviews if not r.deterministic))
    result = evaluate_brief("evidence_gate", BRIEF, no_checks, env.ledger.allow)
    assert result.verdict == "FAIL"
    assert claim.support_status == "supported"


def test_supported_with_open_counterexample_is_fail_but_derivation_never_produces_it(env: Env) -> None:
    claim = _supported(env)
    loc = env.locator(
        env.ingest(b"Prices fell 3% in 2023.\n"), b"Prices fell 3% in 2023.\n", b"Prices fell 3% in 2023."
    )
    env.ledger.add_objection(
        env.run_id,
        claim_ids=[claim.claim_id],
        raised_by="worker:counter",
        kind="counterexample",
        statement="another source says prices fell",
        evidence=[loc],
    )
    stale_snap = env.ledger.snapshot(env.run_id)  # stored status still says supported
    assert evaluate_brief("evidence_gate", BRIEF, stale_snap, env.ledger.allow).verdict == "FAIL"
    env.ledger.refresh(env.run_id)  # derivation caps it
    assert env.ledger.current(claim.claim_id).support_status == "partially_supported"
    assert outcome(_brief(env).verdict) != "fail"


def test_stale_claim_leaves_the_gate_unresolved(env: Env) -> None:
    claim = _supported(env)
    env.ledger.set_status(claim.claim_id, "stale", actor="controller", reason="source changed")
    assert _brief(env).verdict == "STALE"


# ---------------------------------------------------------------------- export.v1 and the plan


def _doc(
    snap: LedgerSnapshot, sections: dict[str, list[dict[str, Any]]], completion: str = "complete"
) -> dict[str, Any]:
    return {
        "format": "brief-document.v1",
        "run_id": snap.run_id,
        "ledger_digest": snap.digest,
        "completion": completion,
        "sections": [{"kind": k, "sentences": v} for k, v in sections.items()],
    }


def _sentence(claim: ClaimRecord, **extra: Any) -> dict[str, Any]:
    return {"text": claim.text, "factual": True, "anchors": [claim.ref], **extra}


def test_export_passes_a_correct_document(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    evidence = _brief(env)
    doc = _doc(
        snap, {"header": [{"text": "Complete for brokered inputs only.", "factual": False}], "body": [_sentence(claim)]}
    )
    assert evaluate_export("export_gate", EXPORT, snap, doc, evidence).verdict == "PASS"


def test_unanchored_factual_sentence_fails(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    doc = _doc(snap, {"body": [_sentence(claim), {"text": "Also, prices doubled.", "factual": True, "anchors": []}]})
    result = evaluate_export("export_gate", EXPORT, snap, doc, _brief(env))
    assert result.verdict == "FAIL"
    assert any("exactly one anchor" in r for r in result.reasons)


def test_not_checked_claim_in_body_fails_and_must_be_listed(env: Env) -> None:
    unchecked = env.checked(env.claim("No evidence yet.", []))
    snap = env.ledger.snapshot(env.run_id)
    evidence = _brief(env)
    assert plan(snap, evidence)[unchecked.claim_id] == "not_checked"
    bad = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": [_sentence(unchecked)]}), evidence)
    assert bad.verdict == "FAIL"
    missing = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": []}), evidence)
    assert any("must be listed in not_checked" in r for r in missing.reasons)
    good = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"not_checked": [_sentence(unchecked)]}), evidence)
    assert good.verdict == "PASS"


def test_stale_claim_rendered_as_current_fails_the_anchor_check(env: Env) -> None:
    claim = _supported(env)
    env.ledger.set_status(claim.claim_id, "stale", actor="controller", reason="source changed")
    snap = env.ledger.snapshot(env.run_id)
    evidence = _brief(env)
    result = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": [_sentence(claim)]}, "partial"), evidence)
    assert result.verdict == "FAIL"
    assert any("belongs in stale" in r for r in result.reasons)


def test_anchor_to_old_revision_is_stale(env: Env) -> None:
    claim = _supported(env)
    new = env.ledger.revise_claim(
        claim.claim_id, actor="controller", reason="reworded", text="Prices rose 12% in 2023."
    )
    env.semantic(new)
    env.checked(new)
    snap = env.ledger.snapshot(env.run_id)
    result = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": [_sentence(claim)]}), _brief(env))
    assert result.verdict in ("FAIL", "STALE")
    assert any("not the current revision" in r for r in result.reasons)


def test_partial_header_required_when_evidence_unresolved(env: Env) -> None:
    src = env.ingest()
    claim = env.claim("EU household electricity prices rose 12% in 2023.", [env.locator(src, TEXT, NEEDLE)])
    env.checked(claim)  # no semantic review -> REVIEW_UNAVAILABLE
    snap = env.ledger.snapshot(env.run_id)
    evidence = _brief(env)
    assert evidence.verdict == "REVIEW_UNAVAILABLE"
    assert plan(snap, evidence)[claim.claim_id] == "not_checked"
    doc = _doc(snap, {"not_checked": [_sentence(claim)]}, completion="complete")
    assert evaluate_export("export_gate", EXPORT, snap, doc, evidence).verdict == "FAIL"
    doc = _doc(snap, {"not_checked": [_sentence(claim)]}, completion="partial")
    assert evaluate_export("export_gate", EXPORT, snap, doc, evidence).verdict == "PASS"


def test_disclosed_objection_must_be_disclosed(env: Env) -> None:
    from intelligence_harness.ledger.records import Scope

    from ..ledger.support import SCOPE

    src = env.ingest()
    no_pop = Scope(level="domain", subject="EU electricity", time_window="2023")
    claim = env.claim("Prices rose 12% in 2023.", [env.locator(src, TEXT, NEEDLE)], claimed=SCOPE, evidence=no_pop)
    env.semantic(claim)
    claim = env.checked(claim)
    snap = env.ledger.snapshot(env.run_id)
    evidence = _brief(env)
    assert evidence.verdict == "WARN"
    (obj,) = snap.objections_for(claim.claim_id)
    assert (
        evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": [_sentence(claim)]}), evidence).verdict
        == "FAIL"
    )
    doc = _doc(snap, {"body": [_sentence(claim, discloses=[obj.objection_id])]})
    assert evaluate_export("export_gate", EXPORT, snap, doc, evidence).verdict == "PASS"


def test_document_from_an_older_ledger_is_stale(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    doc = _doc(snap, {"body": [_sentence(claim)]})
    env.ledger.add_objection(env.run_id, claim_ids=[claim.claim_id], raised_by="human:x", kind="other", statement="hm")
    env.ledger.refresh(env.run_id)
    snap2 = env.ledger.snapshot(env.run_id)
    assert evaluate_export("export_gate", EXPORT, snap2, doc, _brief(env)).verdict == "STALE"


def test_export_rules_cannot_be_switched_off(env: Env) -> None:
    snap = env.ledger.snapshot(env.run_id)
    with pytest.raises(ValueError):
        evaluate_export("export_gate", {**EXPORT, "rules": ["anchors"]}, snap, None, None)


# ---------------------------------------------------------------------- export decision


def test_export_decision_table(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    ev = _brief(env)
    ex = evaluate_export("export_gate", EXPORT, snap, _doc(snap, {"body": [_sentence(claim)]}), ev)
    d = snap.digest
    assert export_decision("COMPLETED", d, ev, ex).report_allowed
    assert export_decision("PARTIAL", d, ev, ex).completion == "partial"
    failed = export_decision("FAILED", d, ev, ex)
    assert (failed.report_allowed, failed.bundle_allowed) == (False, True)
    bad_export = replace(ex, verdict="FAIL")
    refused = export_decision("COMPLETED", d, ev, bad_export)
    assert (refused.report_allowed, refused.bundle_allowed) == (False, True)
    with pytest.raises(ValueError, match="stale"):
        export_decision("COMPLETED", "sha256:" + "0" * 64, ev, ex)
    running = export_decision("RUNNING", d, ev, ex)
    assert not running.report_allowed and not running.bundle_allowed


# ---------------------------------------------------------------------- independence labels


def _review(**ind: Any) -> ReviewRecord:
    return ReviewRecord(
        "review_1", "entailment", "PASS", False, "worker", ("c@1",), ("d",), independence={**REVIEWER, **ind}
    )


def test_t_ind_1_caller_declared_identity_is_never_independent() -> None:
    reviewer = {**REVIEWER["reviewer"], "identity_source": "caller-declared"}
    assert label(_review(reviewer=reviewer, measured_catch_rate=0.9)) == "second reader"


def test_t_ind_2_no_measured_catch_rate_is_second_reader() -> None:
    assert label(_review(measured_catch_rate=None)) == "second reader"


def test_independent_needs_everything() -> None:
    assert label(_review(measured_catch_rate=0.9)) == "independent"
    assert label(_review(measured_catch_rate=0.9, saw_executor_conclusions=True)) == "second reader"
    assert label(_review(measured_catch_rate=0.9, fresh_context=False)) == "second reader"
    assert label(_review(reviewer=None)) == "self-check"


# ---------------------------------------------------------------------- controller wiring


GATED = workflow(
    [node("only", "deterministic", ["input:doc"], cost=0)],
    gates=[
        {"id": "evidence_gate", "after": ["only"], "policy": "brief.v1", "blocking_verdicts": ["FAIL"]},
        {"id": "export_gate", "after": ["only"], "policy": "export.v1", "blocking_verdicts": ["FAIL"]},
    ],
)


def _run_gated(env: Env, documents: Any = None) -> str:
    gates = LedgerGates(env.ledger, documents)
    env.ctrl.gate_evaluator = gates
    run_id = env.ctrl.create_run(GATED, lock_for(GATED), {"doc": b"x"})
    env.run_id = run_id
    return run_id


def _finish(env: Env, run_id: str) -> str:
    from intelligence_harness.control.runner import run_local

    env.ctrl.start(run_id)
    run_local(env.ctrl, run_id, MockWorker(), holder="w")
    return env.ctrl.run_state(run_id)


def test_controller_ends_partial_without_a_document(env: Env) -> None:
    run_id = _run_gated(env)
    _supported(env)
    assert _finish(env, run_id) == "PARTIAL"
    reasons = [
        e
        for e in env.ctrl.conn.execute("SELECT reason FROM events WHERE type='gate.evaluated' AND run_id=?", (run_id,))
    ]
    assert [r["reason"] for r in reasons] == ["brief.v1 -> PASS", "export.v1 -> BLOCKED"]


def test_controller_completes_with_passing_gates_and_exports(env: Env) -> None:
    holder: dict[str, Any] = {}

    def documents(run_id: str) -> dict[str, Any]:
        snap = env.ledger.snapshot(run_id)
        return _doc(snap, {"body": [_sentence(c) for c in snap.claims]})

    run_id = _run_gated(env, documents)
    holder["claim"] = _supported(env)
    assert _finish(env, run_id) == "COMPLETED"
    decision = LedgerGates(env.ledger, documents).decide_export(run_id, env.ctrl.graph(run_id))
    assert decision.report_allowed and decision.completion == "complete"


def test_ledger_change_after_completion_refuses_the_report(env: Env) -> None:
    def documents(run_id: str) -> dict[str, Any]:
        snap = env.ledger.snapshot(run_id)
        return _doc(snap, {"body": [_sentence(c) for c in snap.claims]})

    run_id = _run_gated(env, documents)
    claim = _supported(env)
    assert _finish(env, run_id) == "COMPLETED"
    env.ledger.set_status(claim.claim_id, "stale", actor="controller", reason="source changed after completion")
    decision = LedgerGates(env.ledger, documents).decide_export(run_id, env.ctrl.graph(run_id))
    assert not decision.report_allowed
    assert decision.bundle_allowed


class _NoRefresh(LedgerGates):
    """Simulates a derivation bug: the stored support status is not recomputed before the gate runs."""

    def evaluate_all(self, run_id: str, gates: tuple[Any, ...]) -> Any:
        original = self.ledger.refresh
        self.ledger.refresh = self.ledger.snapshot  # type: ignore[method-assign]
        try:
            return super().evaluate_all(run_id, gates)
        finally:
            self.ledger.refresh = original  # type: ignore[method-assign]


def test_integrity_fail_ends_the_run_failed(env: Env) -> None:
    """ADR-025 §3: a ledger that says supported without passing checks is an integrity fault -> FAILED."""
    run_id = _run_gated(env)
    env.ctrl.gate_evaluator = _NoRefresh(env.ledger)
    _supported(env)
    with env.ctrl._txn() as conn:  # the checks behind 'supported' are invalidated, the status is not recomputed
        conn.execute("UPDATE reviews SET stale = 1 WHERE deterministic = 1")
    assert _finish(env, run_id) == "FAILED"
