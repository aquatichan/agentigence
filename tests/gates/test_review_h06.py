"""Regression tests for the H06 independent review (docs/reviews/2026-12-06-H06-review.md)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from typing import Any

import pytest

from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.gates.engine import evaluate_brief, load_policy
from intelligence_harness.gates.export import LEGEND_TEXT, evaluate_export, export_decision, plan
from intelligence_harness.ledger.independence import label
from intelligence_harness.ledger.records import ClaimRecord, Scope
from intelligence_harness.ledger.store import LedgerError

from ..ledger.support import REVIEWER, SOURCE_META, TEXT, Env

NEEDLE = b"Household electricity prices in the EU rose 12% in 2023."
CLAIM = "EU household electricity prices rose 12% in 2023."
BRIEF = load_policy("brief.v1")
EXPORT = load_policy("export.v1")


def _brief(env: Env) -> Any:
    return evaluate_brief("evidence_gate", BRIEF, env.ledger.snapshot(env.run_id), env.ledger.allow)


def _attempt(env: Env, effect: str, *, status: int = 200, state: str = "SETTLED", model: Any = None) -> str:
    task_id = env.ctrl.tasks(env.run_id)[0]["task_id"]
    grant_id, attempt_id = f"grant_{effect}_{status}_{state}", f"attempt_{effect}_{status}_{state}"
    with env.ctrl._txn() as conn:
        digest = env.ctrl.artifacts.put(conn, TEXT, media_type="text/plain")
        conn.execute(
            "INSERT INTO grants VALUES (?, 'task:x', 'mock', ?, NULL, '[]', 1, 1, '2099-01-01T00:00:00Z', 0, NULL)",
            (grant_id, effect),
        )
        conn.execute(
            "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
            " receiver_dedup_json, state, reservation_usd_micros, settled_usd_micros, grant_id, policy_revision,"
            " model_json, usage_json, response_artifact, lease_token, created_at, updated_at)"
            " VALUES (?,?,?,?,'billable_read','mock','{}',?,1,1,?,0,?,?,?,0,'t','t')",
            (
                attempt_id, "effect_" + attempt_id, "sha256:" + "0" * 64, task_id, state, grant_id,
                json.dumps(model) if model else None, json.dumps({"http_status": status}), digest,
            ),
        )  # fmt: skip
    return attempt_id


# ---------------------------------------------------------------------- B1


def test_b1_model_output_is_never_a_verified_source(env: Env) -> None:
    src = env.ledger.source_from_attempt(env.run_id, _attempt(env, "model_call"), **SOURCE_META)
    assert src.existence_check == "unverified" and src.retrieval_kind is None
    claim = env.claim(CLAIM, [replace(env.locator(src, TEXT, NEEDLE), content_digest=sha256_bytes(TEXT))])
    env.semantic(claim)
    out = env.checked(claim)
    assert (out.reproduction_level, out.support_status) == ("R0", "not_checked")


@pytest.mark.parametrize(
    ("status", "state", "expected"),
    [(200, "SETTLED", "verified"), (404, "SETTLED", "not_found"), (500, "SETTLED", "unverified")],
)
def test_b1_read_source_attempts(env: Env, status: int, state: str, expected: str) -> None:
    src = env.ledger.source_from_attempt(
        env.run_id, _attempt(env, "read_source", status=status, state=state), **SOURCE_META
    )
    assert src.existence_check == expected
    if expected == "verified":
        claim = env.claim(CLAIM, [env.locator(src, TEXT, NEEDLE)])
        env.semantic(claim)
        assert env.checked(claim).reproduction_level == "R2"


def test_b1_attempt_from_another_run_is_refused(env: Env) -> None:
    with pytest.raises(LedgerError):
        env.ledger.source_from_attempt("run_other", _attempt(env, "read_source"), **SOURCE_META)


# ---------------------------------------------------------------------- B2


def test_b2_reused_check_with_a_different_quote_fails_for_that_claim(env: Env) -> None:
    src = env.ingest()
    good = env.claim(CLAIM, [env.locator(src, TEXT, NEEDLE)])
    env.semantic(good)
    assert env.checked(good).support_status == "supported"
    wrong = env.locator(src, TEXT, NEEDLE, quote=b"Household electricity prices in the EU rose 21% in 2023.")
    bad = env.claim("EU household electricity prices rose 21% in 2023.", [wrong])
    env.semantic(bad)
    out = env.checked(bad)
    assert out.support_status == "unsupported"
    snap = env.ledger.snapshot(env.run_id)
    assert plan(snap, _brief(env))[bad.claim_id] == "unresolved"
    assert any(o.kind == "citation" for o in snap.objections_for(bad.claim_id))


# ---------------------------------------------------------------------- M1, M2


@pytest.mark.parametrize("verdict", ["ERROR", "FAIL", "BLOCKED", "PROVISIONAL"])
def test_m1_unusable_semantic_verdicts_do_not_support(env: Env, verdict: str) -> None:
    src = env.ingest()
    claim = env.claim(CLAIM, [env.locator(src, TEXT, NEEDLE)])
    env.semantic(claim, status="supported", verdict=verdict)
    assert env.checked(claim).support_status == "not_checked"
    assert _brief(env).verdict == "ERROR"


def test_m2_support_status_outside_the_vocabulary_is_refused(env: Env) -> None:
    claim = env.claim(CLAIM, [])
    with pytest.raises(LedgerError, match="vocabulary"):
        env.semantic(claim, status="verified (R5, reproduced)")


# ---------------------------------------------------------------------- M3


def test_m3_one_failing_locator_caps_support_and_the_run_does_not_fail(env: Env) -> None:
    src = env.ingest()
    good = env.locator(src, TEXT, NEEDLE)
    bad = env.locator(src, TEXT, b"The average household used 3.2 MWh.", quote=b"something else")
    claim = env.claim(CLAIM, [good, bad])
    env.semantic(claim)
    out = env.checked(claim)
    assert out.support_status == "partially_supported"
    assert _brief(env).verdict != "FAIL"


# ---------------------------------------------------------------------- M4


def test_m4_later_claim_citing_a_failed_span_gets_its_own_objection(env: Env) -> None:
    src = env.ingest()
    loc = env.locator(src, TEXT, NEEDLE, quote=b"not this")
    c1 = env.checked(env.claim(CLAIM, [loc]))
    c2 = env.claim("Prices rose 12% in 2023.", [loc])
    env.semantic(c2)
    env.checked(c2)
    snap = env.ledger.snapshot(env.run_id)
    for c in (c1, c2):
        assert [o.kind for o in snap.objections_for(c.claim_id) if o.kind == "citation"] == ["citation"]
    assert plan(snap, _brief(env))[c2.claim_id] == "unresolved"


def test_m4_numeric_fail_opens_an_objection_and_stays_out_of_the_body(env: Env) -> None:
    src = env.ingest()
    claim = env.claim(
        "The average household used 3.2 GWh.", [env.locator(src, TEXT, b"The average household used 3.2 MWh.")]
    )
    env.semantic(claim)
    env.checked(claim)
    snap = env.ledger.snapshot(env.run_id)
    assert [o.kind for o in snap.objections_for(claim.claim_id)] == ["arithmetic"]
    assert plan(snap, _brief(env))[claim.claim_id] == "unresolved"


def test_m7_citation_objection_closes_when_a_revision_drops_the_bad_span(env: Env) -> None:
    src = env.ingest()
    claim = env.checked(env.claim(CLAIM, [env.locator(src, TEXT, NEEDLE, quote=b"not this")]))
    fixed = env.ledger.revise_claim(claim.claim_id, actor="controller", reason="fixed locator", evidence=[])
    from intelligence_harness.ledger.records import Evidence

    fixed = env.ledger.revise_claim(
        fixed.claim_id, actor="controller", reason="fixed locator",
        evidence=[Evidence(env.locator(src, TEXT, NEEDLE), "supports")],
    )  # fmt: skip
    env.semantic(fixed)
    out = env.checked(fixed)
    snap = env.ledger.snapshot(env.run_id)
    assert {o.status for o in snap.objections_for(claim.claim_id) if o.kind == "citation"} == {"resolved_narrowed"}
    assert out.support_status == "supported"


# ---------------------------------------------------------------------- M5


@pytest.mark.parametrize(
    ("claim", "span", "verdict"),
    [
        ("used 3.2 GWh", "Table 3.2: The average household used 3.2 MWh.", "FAIL"),
        ("used 3.2 GWh", "used 3200 MWh in total", "PASS"),
        ("capacity is 5 MW", "capacity is 5 mW", "FAIL"),
        ("revenue was $3.2bn", "revenue was $3.2m", "FAIL"),
        ("revenue was $3.2bn", "revenue was $3,200 million", "PASS"),
        ("30-50 km of track", "30 stations", "ERROR"),
        ("3e6 t of steel", "3 sites", "ERROR"),
        ("5 GJ of heat", "5 sites", "ERROR"),
    ],
)
def test_m5_numeric_false_passes(claim: str, span: str, verdict: str) -> None:
    from intelligence_harness.checks.numeric import check_numbers

    assert check_numbers(claim, [span]).verdict == verdict


def test_m5_t_ev_3_needs_a_real_conversion(env: Env) -> None:
    data = b"Table 3.2: The average household used 3.2 MWh.\n"
    src = env.ingest(data)
    claim = env.claim("The average household used 3.2 GWh.", [env.locator(src, data, data.strip())])
    env.semantic(claim)
    assert env.checked(claim).support_status == "unsupported"


# ---------------------------------------------------------------------- M6


def _doc(snap: Any, sections: dict[str, list[dict[str, Any]]], completion: str = "complete") -> dict[str, Any]:
    return {
        "format": "brief-document.v1", "run_id": snap.run_id, "ledger_digest": snap.digest, "completion": completion,
        "sections": [{"kind": k, "sentences": v} for k, v in sections.items()],
    }  # fmt: skip


def _supported(env: Env, text: str = CLAIM) -> ClaimRecord:
    src = env.ingest()
    claim = env.claim(text, [env.locator(src, TEXT, NEEDLE)])
    env.semantic(claim)
    return env.checked(claim)


@pytest.mark.parametrize(
    "sentence",
    [
        {"text": "Prices also doubled in 2024.", "factual": False, "anchors": []},
        {"text": "Prices doubled in 2024.", "anchors": ["CLAIM"]},
    ],
)
def test_m6_body_text_must_be_the_claims_text(env: Env, sentence: dict[str, Any]) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    s = {**sentence, "anchors": [claim.ref if a == "CLAIM" else a for a in sentence["anchors"]]}
    doc = _doc(snap, {"body": [{"text": claim.text, "anchors": [claim.ref]}, s]})
    assert evaluate_export("export_gate", EXPORT, snap, doc, _brief(env)).verdict == "FAIL"


def test_m6_header_and_legend_only_from_templates(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    ok = _doc(snap, {"header": [{"text": "Complete for brokered inputs only."}], "legend": [{"text": LEGEND_TEXT}],
                     "body": [{"text": claim.text, "anchors": [claim.ref]}]})  # fmt: skip
    assert evaluate_export("export_gate", EXPORT, snap, ok, _brief(env)).verdict == "PASS"
    bad = _doc(
        snap, {"header": [{"text": "Prices doubled in 2024."}], "body": [{"text": claim.text, "anchors": [claim.ref]}]}
    )
    assert evaluate_export("export_gate", EXPORT, snap, bad, _brief(env)).verdict == "FAIL"


def test_m6_t_inv_3_execution_assertion_never_renders_as_current(env: Env) -> None:
    claim = _supported(env, text="The test suite passed and prices rose 12% in 2023.")
    snap = env.ledger.snapshot(env.run_id)
    doc = _doc(snap, {"body": [{"text": claim.text, "anchors": [claim.ref]}]})
    result = evaluate_export("export_gate", EXPORT, snap, doc, _brief(env))
    assert result.verdict == "FAIL"
    assert any("execution record" in r for r in result.reasons)


def test_m6_old_revision_anchor_fails(env: Env) -> None:
    claim = _supported(env)
    new = env.ledger.revise_claim(
        claim.claim_id, actor="controller", reason="reworded", text="Prices rose 12% in 2023."
    )
    env.semantic(new)
    env.checked(new)
    snap = env.ledger.snapshot(env.run_id)
    doc = _doc(snap, {"body": [{"text": claim.text, "anchors": [claim.ref]}]})
    assert evaluate_export("export_gate", EXPORT, snap, doc, _brief(env)).verdict == "FAIL"


# ---------------------------------------------------------------------- M7


def test_m7_partial_run_with_failed_evidence_gate_gets_no_report(env: Env) -> None:
    claim = _supported(env)
    snap = env.ledger.snapshot(env.run_id)
    ev = replace(_brief(env), verdict="FAIL")
    ex = evaluate_export(
        "export_gate", EXPORT, snap, _doc(snap, {"body": [{"text": claim.text, "anchors": [claim.ref]}]}), _brief(env)
    )
    decision = export_decision("PARTIAL", snap.digest, ev, ex)
    assert not decision.report_allowed and decision.bundle_allowed


# ---------------------------------------------------------------------- M8


def test_m8_caller_cannot_claim_independence(env: Env) -> None:
    claim = env.claim(CLAIM, [])
    rid = env.ledger.add_review(
        env.run_id, audit_kind="entailment", verdict="PASS", subject_ids=[claim.ref],
        subject_digests=["sha256:" + "0" * 64],
        independence={**REVIEWER, "measured_catch_rate": 0.95},
        per_claim=[{"claim_id": claim.claim_id, "support_status": "supported", "reason": "x"}],
    )  # fmt: skip
    (review,) = [r for r in env.ledger.snapshot(env.run_id).reviews if r.review_id == rid]
    assert review.independence["measured_catch_rate"] is None
    assert review.independence["reviewer"]["identity_source"] == "caller-declared"
    assert label(review) == "second reader"


def test_m8_reviewer_identity_comes_from_the_attempt(env: Env) -> None:
    attempt = _attempt(env, "model_call", model={"requested": "r-1", "returned": "r-1-2026", "provider_family": "y"})
    claim = env.claim(CLAIM, [])
    rid = env.ledger.add_review(
        env.run_id, audit_kind="entailment", verdict="PASS", subject_ids=[claim.ref],
        subject_digests=["sha256:" + "0" * 64],
        independence={**REVIEWER, "reviewer": {"requested": "x", "returned": "fake", "provider_family": "z",
                                               "identity_source": "host-attested"}},
        attempt_id=attempt,
    )  # fmt: skip
    (review,) = [r for r in env.ledger.snapshot(env.run_id).reviews if r.review_id == rid]
    assert review.independence["reviewer"]["returned"] == "r-1-2026"
    assert review.independence["reviewer"]["identity_source"] == "provider-reported"


# ---------------------------------------------------------------------- minors


def test_m2_minor_review_columns_and_subjects_are_frozen(env: Env) -> None:
    _supported(env)
    for sql in (
        "UPDATE reviews SET checker_digest = 'sha256:x'",
        "UPDATE reviews SET audit_kind = 'entailment'",
        "UPDATE review_subjects SET subject_id = 'other@1'",
        "DELETE FROM review_subjects",
    ):
        with pytest.raises(sqlite3.IntegrityError, match="immutable"), env.ctrl._txn() as conn:
            conn.execute(sql)
    rid = env.ctrl.conn.execute("SELECT review_id FROM reviews LIMIT 1").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="fixed"), env.ctrl._txn() as conn:
        conn.execute("INSERT INTO review_subjects VALUES (?, 'claim_x@1', NULL)", (rid,))


def test_m5_minor_scope_level_is_normalised() -> None:
    from intelligence_harness.ledger.scope import Order, compare

    assert compare(Scope("Global", "EU"), Scope("local", "eu")) is Order.WIDER


def test_m6_minor_workers_cannot_raise_as_controller_or_open_resolved(env: Env) -> None:
    claim = env.claim(CLAIM, [])
    with pytest.raises(LedgerError):
        env.ledger.add_objection(
            env.run_id, claim_ids=[claim.claim_id], raised_by="controller", kind="other", statement="x"
        )
    with pytest.raises(LedgerError):
        env.ledger.add_objection(
            env.run_id, claim_ids=[claim.claim_id], raised_by="worker:t", kind="other", statement="x",
            status="resolved_narrowed",
        )  # fmt: skip


def test_m11_minor_bad_export_policy_is_an_error_verdict_not_a_crash(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    from intelligence_harness.gates import hook

    def weakened(pid: str) -> dict[str, Any]:
        policy = load_policy(pid)
        return {**policy, "rules": ["anchors"]} if pid.startswith("export") else policy

    monkeypatch.setattr(hook, "load_policy", weakened)
    _supported(env)
    gates = hook.LedgerGates(env.ledger)
    pair = ({"id": "evidence_gate", "policy": "brief.v1"}, {"id": "export_gate", "policy": "export.v1"})
    assert gates.evaluate_all(env.run_id, pair)[1].verdict == "ERROR"


def test_m3_minor_policy_change_forces_reevaluation(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    from intelligence_harness.control.compile import lock_for
    from intelligence_harness.gates import hook

    from .test_gates import GATED, _finish

    def documents(run_id: str) -> dict[str, Any]:
        snap = env.ledger.snapshot(run_id)
        return _doc(snap, {"body": [{"text": c.text, "anchors": [c.ref]} for c in snap.claims]})

    gates = hook.LedgerGates(env.ledger, documents)
    env.ctrl.gate_evaluator = gates
    env.run_id = env.ctrl.create_run(GATED, lock_for(GATED), {"doc": b"x"})
    _supported(env)
    assert _finish(env, env.run_id) == "COMPLETED"

    def count() -> int:
        return int(env.ctrl.conn.execute("SELECT COUNT(*) FROM events WHERE type='gate.evaluated'").fetchone()[0])

    before = count()
    gates.decide_export(env.run_id, env.ctrl.graph(env.run_id))
    assert count() == before  # fresh: no re-evaluation
    monkeypatch.setattr(hook, "load_policy", lambda pid: {**load_policy(pid), "description": "edited"})
    gates.decide_export(env.run_id, env.ctrl.graph(env.run_id))
    assert count() == before + 2  # both gates re-evaluated under the changed policies
