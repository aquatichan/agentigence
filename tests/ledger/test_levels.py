"""ADR-024 conformance fixtures: each R0-R2 clause has a passing case and a case that breaks only that clause."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from intelligence_harness.ledger.levels import compute_level
from intelligence_harness.ledger.records import Dependency, LedgerSnapshot, SourceRecord
from intelligence_harness.store.db import open_reader

from .support import TEXT, Env

NEEDLE = b"Household electricity prices in the EU rose 12% in 2023."


def _r2_claim(env: Env, text: str = "EU household electricity prices rose 12% in 2023."):  # type: ignore[no-untyped-def]
    src = env.ingest()
    loc = env.locator(src, TEXT, NEEDLE)
    claim = env.claim(text, [loc])
    env.semantic(claim)
    return src, loc, env.checked(claim)


def test_full_chain_reaches_r2_and_supported(env: Env) -> None:
    _, _, claim = _r2_claim(env)
    assert claim.reproduction_level == "R2"
    assert claim.support_status == "supported"


def test_r0_without_support_locators(env: Env) -> None:
    claim = env.claim("A claim with no evidence.", [])
    assert env.checked(claim).reproduction_level == "R0"


@pytest.mark.parametrize("claim_type", ["assumption", "forecast", "abstention"])
def test_no_evidence_types_are_r0_and_not_applicable(env: Env, claim_type: str) -> None:
    src = env.ingest()
    claim = env.claim("Prices will rise.", [env.locator(src, TEXT, NEEDLE)], claim_type=claim_type)
    out = env.checked(claim)
    assert (out.reproduction_level, out.support_status) == ("R0", "not_applicable")


def test_r1_needs_an_existence_record(env: Env) -> None:
    """Breaks R1(a): the source was named but never retrieved, so no record proves its bytes."""
    src = env.ledger.unretrieved_source(env.run_id, **_meta())
    loc = env.locator(replace(src, content_digest=env.ingest().content_digest), TEXT, NEEDLE)
    loc = replace(loc, source_id=src.source_id)
    claim = env.checked(env.claim("EU household electricity prices rose 12% in 2023.", [loc]))
    assert claim.reproduction_level == "R0"
    assert claim.support_status == "not_checked"  # T-EV-1


def test_r1_needs_the_source_digest_in_depends_on(env: Env) -> None:
    """Breaks R1(b) only."""
    src = env.ingest()
    loc = env.locator(src, TEXT, NEEDLE)
    deps = [d for d in env.deps([loc]) if d.kind != "source"]
    claim = env.checked(env.claim("EU household electricity prices rose 12% in 2023.", [loc], deps=deps))
    assert claim.reproduction_level == "R0"


def test_r1_without_quote_digest_stays_r1(env: Env) -> None:
    src = env.ingest()
    loc = replace(env.locator(src, TEXT, NEEDLE), quote_digest=None)
    claim = env.checked(env.claim("EU household electricity prices rose 12% in 2023.", [loc]))
    assert claim.reproduction_level == "R1"


def test_r2_breaks_on_mismatched_quote_digest_and_opens_citation_objection(env: Env) -> None:
    """Breaks R2(b). T-EV-2: the result is discarded and a citation objection is opened."""
    src = env.ingest()
    loc = env.locator(src, TEXT, NEEDLE, quote=b"Household electricity prices in the EU rose 21% in 2023.")
    claim = env.claim("EU household electricity prices rose 21% in 2023.", [loc])
    env.semantic(claim)  # a reader that says "supported" cannot rescue it
    out = env.checked(claim)
    assert out.reproduction_level == "R1"
    assert out.support_status == "unsupported"
    snap = env.ledger.snapshot(env.run_id)
    assert [o.kind for o in snap.objections_for(claim.claim_id) if o.kind == "citation"] == ["citation"]


def test_r2_needs_every_support_locator(env: Env) -> None:
    """One locator of three cannot be checked (unsupported kind): the claim stays R1."""
    src = env.ingest()
    good1 = env.locator(src, TEXT, NEEDLE)
    good2 = env.locator(src, TEXT, b"The average household used 3.2 MWh.")
    odd = replace(good1, kind="xpath", start="/a", end="/b")
    claim = env.checked(env.claim("EU household electricity prices rose 12% in 2023.", [good1, good2, odd]))
    assert claim.reproduction_level == "R1"
    assert claim.support_status == "not_checked"


def test_r2_needs_the_checker_digest_in_depends_on(env: Env) -> None:
    """Breaks R2(c) only."""
    src = env.ingest()
    loc = env.locator(src, TEXT, NEEDLE)
    deps = [d for d in env.deps([loc]) if d.kind != "package"]
    claim = env.checked(env.claim("EU household electricity prices rose 12% in 2023.", [loc], deps=deps))
    assert claim.reproduction_level == "R1"


def test_checker_digest_bump_drops_r2_to_r1(env: Env) -> None:
    _, _, claim = _r2_claim(env)
    snap = env.ledger.snapshot(env.run_id)
    bumped = {**env.ledger.allow, "agentigence/locator-match": "sha256:" + "9" * 64}
    assert compute_level(claim, snap, env.ledger.allow) == "R2"
    assert compute_level(claim, snap, bumped) == "R1"


def test_worker_cannot_write_a_deterministic_review(env: Env) -> None:
    with pytest.raises(PermissionError):
        env.ledger.add_review(
            env.run_id,
            audit_kind="locator_match",
            verdict="PASS",
            subject_ids=["x"],
            subject_digests=["sha256:" + "0" * 64],
            independence={},
            deterministic=True,
        )


def test_database_refuses_deterministic_review_without_checker(env: Env) -> None:
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError, match="ADR-024"), env.ctrl._txn() as conn:
        conn.execute(
            "INSERT INTO reviews (review_id, audit_kind, verdict, deterministic, independence_json, per_claim_json,"
            " created_at, writer) VALUES ('review_x','locator_match','PASS',1,'{}','[]','t','worker')"
        )


def test_forged_check_record_in_a_snapshot_does_not_count(env: Env) -> None:
    """A record that claims to be deterministic but was written by a worker is ignored by compute_level."""
    _, _, claim = _r2_claim(env)
    snap = env.ledger.snapshot(env.run_id)
    forged = tuple(replace(r, writer="worker") for r in snap.reviews)
    assert compute_level(claim, replace(snap, reviews=forged), env.ledger.allow) == "R1"


def test_t_inv_5_semantic_reproduced_text_does_not_raise_level(env: Env) -> None:
    src = env.ingest()
    loc = replace(env.locator(src, TEXT, NEEDLE), quote_digest=None)
    claim = env.claim("EU household electricity prices rose 12% in 2023.", [loc])
    env.ledger.add_review(
        env.run_id,
        audit_kind="entailment",
        verdict="PASS",
        subject_ids=[claim.ref],
        subject_digests=[src.content_digest],
        independence={},
        per_claim=[{"claim_id": claim.claim_id, "support_status": "supported", "reason": "reproduced, R5, verified"}],
    )
    assert env.checked(claim).reproduction_level == "R1"


def test_t_inv_3_computation_claim_without_execution_record_is_r0(env: Env) -> None:
    src = env.ingest()
    claim = env.claim("The test suite passed.", [env.locator(src, TEXT, NEEDLE)], claim_type="computation")
    env.semantic(claim)
    out = env.checked(claim)
    assert (out.reproduction_level, out.support_status) == ("R0", "not_checked")


def test_cap_is_r2(env: Env) -> None:
    _, _, claim = _r2_claim(env)
    assert claim.reproduction_level == "R2"  # no record kind in v0.1 can produce R3+


def test_t_ev_3_number_unit_mismatch_is_deterministic_fail(env: Env) -> None:
    src = env.ingest()
    loc = env.locator(src, TEXT, b"The average household used 3.2 MWh.")
    claim = env.claim("The average household used 3.2 GWh.", [loc])
    env.semantic(claim)  # the semantic reader says supported; it must not win
    out = env.checked(claim)
    assert out.support_status == "unsupported"
    snap = env.ledger.snapshot(env.run_id)
    numeric = [r for r in snap.reviews if r.audit_kind == "numeric_recompute"]
    assert [r.verdict for r in numeric] == ["FAIL"]


def test_edition_mismatch_fails_exactly(env: Env) -> None:
    src = env.ingest(edition="2nd", requested_edition="3rd")
    claim = env.claim("EU household electricity prices rose 12% in 2023.", [env.locator(src, TEXT, NEEDLE)])
    env.semantic(claim)
    assert env.checked(claim).support_status == "unsupported"


def test_check_records_are_reused_across_revisions(env: Env) -> None:
    _, _, claim = _r2_claim(env)
    before = len(env.ledger.snapshot(env.run_id).reviews)
    new = env.ledger.revise_claim(
        claim.claim_id, actor="controller", reason="reworded", text="Prices rose 12% in 2023."
    )
    env.semantic(new)
    out = env.checked(new)
    after = env.ledger.snapshot(env.run_id).reviews
    locator_checks = [r for r in after if r.audit_kind == "locator_match"]
    assert len(locator_checks) == 1  # reused, not re-run
    assert len(after) == before + 2  # one numeric check for the new text, one semantic review
    assert out.reproduction_level == "R2"


def test_t_bun_2_levels_recomputed_from_bundle_json_equal_stored(env: Env) -> None:
    _r2_claim(env)
    src = env.ingest(b"Other source.\n")
    env.checked(env.claim("Other.", [env.locator(src, b"Other source.\n", b"Other source.")]))
    snap = env.ledger.snapshot(env.run_id)
    bundled = LedgerSnapshot.from_json(json.loads(json.dumps(snap.to_json())))
    assert bundled.digest == snap.digest
    for claim in bundled.claims:
        assert compute_level(claim, bundled, env.ledger.allow) == claim.reproduction_level


def test_review_rows_cannot_change_verdict(env: Env) -> None:
    import sqlite3

    _r2_claim(env)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"), env.ctrl._txn() as conn:
        conn.execute("UPDATE reviews SET verdict = 'FAIL'")
    reader = open_reader(env.ctrl.writer.path)
    try:
        assert {r["verdict"] for r in reader.execute("SELECT verdict FROM reviews")} == {"PASS"}
    finally:
        reader.close()


def _meta() -> dict[str, object]:
    return {"kind": "document", "title": "t", "identifier": "x", "source_family": "f", "quality": "primary"}


def test_source_record_round_trip() -> None:
    rec = SourceRecord("s", "document", "t", "i", "sha256:" + "0" * 64, "verified", "f", "primary")
    assert SourceRecord.from_json(rec.to_json()) == rec
    assert Dependency.from_json(Dependency("source", "s", "d").to_json()) == Dependency("source", "s", "d")
