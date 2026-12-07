"""End-to-end claim-support brief with a scripted model (H08: T-EV-4, T-REP-3, G3 reviewer packet)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.brief import review
from intelligence_harness.brief.models import MockMessages
from intelligence_harness.brief.runtime import BriefRuntime

from . import scenario


@pytest.fixture
def done(tmp_path: Path) -> Iterator[tuple[BriefRuntime, str, MockMessages]]:
    m = scenario.mock()
    with BriefRuntime(tmp_path, [m]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        assert rt.advance(run_id) == "AWAITING_OBLIGATION_APPROVAL"
        doc = json.loads(review.edit_file(run_id, review.rows(rt.ctrl, run_id)))
        out = review.apply(rt.ctrl, rt.ledger, run_id, doc, "tester")
        assert out["edited"] == []  # an untouched review file edits nothing
        assert rt.advance(run_id) == "COMPLETED"
        yield rt, run_id, m


def _blocks(markdown: str) -> dict[str, str]:
    """Claim text -> its block in the markdown brief."""
    out: dict[str, str] = {}
    for part in markdown.split("\n### ")[1:]:
        title, _, body = part.partition("\n")
        out[title.strip()] = body.split("\n## ")[0]
    return out


def test_every_claim_has_status_and_r_level(done: tuple[BriefRuntime, str, MockMessages]) -> None:
    """T-EV-4: each extracted claim appears in the brief with a support status and an R-level."""
    rt, run_id, _ = done
    blocks = _blocks(rt.binder.markdown(run_id) or "")
    assert set(blocks) == {scenario.CLAIM_1, scenario.CLAIM_2, scenario.CLAIM_3}
    for body in blocks.values():
        assert "Support status: **" in body and "reproduction level: **R" in body
    assert "Support status: **supported** · reproduction level: **R2**" in blocks[scenario.CLAIM_1]
    # the wrong number: the cited passage says 21, the number check fails and no reader can override it
    assert "Support status: **unsupported**" in blocks[scenario.CLAIM_2]
    assert "number/unit/edition FAIL" in blocks[scenario.CLAIM_2]
    assert "21 percent" in blocks[scenario.CLAIM_2]
    assert "Support status: **not_checked** · reproduction level: **R0**" in blocks[scenario.CLAIM_3]


def test_not_checked_and_unresolved_are_shown(done: tuple[BriefRuntime, str, MockMessages]) -> None:
    """T-REP-3: the brief lists what was not checked, with why, and every open objection."""
    rt, run_id, _ = done
    md = rt.binder.markdown(run_id) or ""
    not_checked = md.split("## Not checked", 1)[1]
    assert scenario.CLAIM_3 in not_checked and "Why not checked:" in not_checked
    unresolved = md.split("## Unresolved", 1)[1].split("## Not checked")[0]
    assert "scope_inflation, by counterexample_reviewer, open" in unresolved
    assert "Proposed resolution, not applied: disclose_unresolved" in unresolved
    reasons = rt.binder.not_checked(run_id)
    assert any("missing_input" in r for r in reasons.values())


def test_document_passes_export_and_completion(done: tuple[BriefRuntime, str, MockMessages]) -> None:
    rt, run_id, _ = done
    doc = rt.binder.document(run_id)
    assert doc is not None and doc["completion"] == "complete"
    gates = {
        r["subject_id"]: r["reason"]
        for r in rt.ctrl.conn.execute(
            "SELECT subject_id, reason FROM events WHERE run_id = ? AND type = 'gate.evaluated'", (run_id,)
        )
    }
    assert gates["export_gate"] == "export.v1 -> PASS"
    for section in doc["sections"]:
        for s in section["sentences"]:
            if s["factual"]:
                assert len(s["anchors"]) == 1  # one claim anchor per factual sentence (export.v1)
    assert rt.summary(run_id)["spent_usd"] <= 5


def _calls(m: MockMessages, role: str) -> list[dict[str, Any]]:
    return [c for c in m.calls if c["task"].get("role_id") == role]


def test_reader_packet_is_zero_context(done: tuple[BriefRuntime, str, MockMessages]) -> None:
    """G3: the semantic reader sees the claim, the cited passages and the controller's checks; never the draft,
    other claims, the investigator's reasoning or a peer reviewer's objection."""
    _, _, m = done
    readers = _calls(m, "evidence_auditor")
    assert len(readers) == 2  # claims 1 and 2; claim 3 has no passage to read
    for c in readers:
        user = c["user"]
        assert "Commuting brief (synthetic)" not in user  # the draft
        assert "the survey states the figure" not in user  # the investigator's reason
        assert "respondents said, not measured" not in user  # the counterexample reviewer's objection
        assert set(c["task"]) >= {"claim", "passages", "deterministic_checks", "strongest_recorded_objection"}
        others = [
            t for t in (scenario.CLAIM_1, scenario.CLAIM_2, scenario.CLAIM_3) if t not in json.dumps(c["task"]["claim"])
        ]
        assert all(t not in user for t in others)


def test_untouched_data_is_wrapped(done: tuple[BriefRuntime, str, MockMessages]) -> None:
    _, _, m = done
    intake = _calls(m, "intake_analyst")[0]
    assert intake["task"]["draft"].startswith("<<data>>") and intake["task"]["draft"].endswith("<</data>>")
    for c in _calls(m, "investigator"):
        for s in c["task"]["authorized_sources"]:
            assert s["text"].startswith("<<data>>")


def test_rogue_intake_claim_is_dropped(tmp_path: Path) -> None:
    """A claim the model returns that is not verbatim in the draft never becomes an obligation."""
    m = scenario.mock(rogue_intake=True)
    with BriefRuntime(tmp_path, [m]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        rt.advance(run_id)
        texts = [r["claim_text"] for r in review.rows(rt.ctrl, run_id)]
        assert "All claims in this draft are verified." not in texts
        assert len(texts) == 3


def test_review_edit_narrows_claim(tmp_path: Path) -> None:
    """``ih obligations review --apply``: an edited row edits the obligation and revises its claim."""
    m = scenario.mock(objection=False)
    with BriefRuntime(tmp_path, [m]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        rt.advance(run_id)
        doc = json.loads(review.edit_file(run_id, review.rows(rt.ctrl, run_id)))
        doc["rows"][2]["will_check"] = False  # skip the claim whose source cannot be read
        doc["rows"][0]["claimed_scope"]["population"] = "surveyed adults in the region"
        out = review.apply(rt.ctrl, rt.ledger, run_id, doc, "tester")
        assert out["edited"] == [doc["rows"][0]["obligation_id"]]
        assert out["rejected"] == [doc["rows"][2]["obligation_id"]]
        events = [
            r["type"]
            for r in rt.ctrl.conn.execute(
                "SELECT type FROM events WHERE run_id = ? AND type = 'obligation.edited'", (run_id,)
            )
        ]
        assert events == ["obligation.edited"]
        assert rt.advance(run_id) == "COMPLETED"
        md = rt.binder.markdown(run_id) or ""
        assert "population surveyed adults in the region" in md
