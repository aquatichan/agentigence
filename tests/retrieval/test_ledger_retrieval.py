"""Retrieval through the real broker into the ledger (ADR-028 §2-§5).

T-DR-7 (one source per work), derived sources and the R1 amendment, search receipts, and the gap-freshness
refresh test on a versioned mock corpus. All receivers run on mock transports.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest

from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.gates.engine import evaluate_brief, load_policy
from intelligence_harness.ledger.records import Dependency, Evidence, Locator
from intelligence_harness.ledger.store import LedgerError
from intelligence_harness.providers.base import NotSent
from intelligence_harness.retrieval import receipts as rc
from intelligence_harness.retrieval.extract import EXTRACTOR_ID
from intelligence_harness.retrieval.receivers import FetchReceiver, TavilySearch
from intelligence_harness.retrieval.recording import Recording, RecordingReceiver, ReplayReceiver
from tests.ledger.support import REVIEWER, SCOPE

from .support import Brokered, Corpus, brokered, hit, no_sleep, public, req, transport

META: dict[str, Any] = {"kind": "paper", "title": "Paper", "source_family": "f", "quality": "peer_reviewed"}
HTML = (
    b"<html><head><title>Report</title><script>x()</script></head><body>"
    b"<p>Household electricity prices in the EU rose 12% in 2023.</p></body></html>"
)
NEEDLE = b"Household electricity prices in the EU rose 12% in 2023."


def _pages(pages: dict[str, tuple[bytes, str]]) -> Any:
    def handler(r: httpx2.Request) -> httpx2.Response:
        body, ctype = pages[str(r.url)]
        return httpx2.Response(200, content=body, headers={"content-type": ctype})

    return handler


def _fetcher(pages: dict[str, tuple[bytes, str]]) -> FetchReceiver:
    return FetchReceiver(_test_transport=transport(_pages(pages))[0], sleep=no_sleep, resolve=public)


def _fetch_env(tmp_path: Path, pages: dict[str, tuple[bytes, str]]) -> tuple[Brokered, FetchReceiver]:
    f = _fetcher(pages)
    return brokered(tmp_path, [f], {f.name: "read_source"}), f


# ---------------------------------------------------------------------- T-DR-7


def test_t_dr_7_two_lanes_one_work_one_source(tmp_path: Path) -> None:
    a, b = "https://doi.org/10.1234/ABC", "http://dx.doi.org/10.1234%2Fabc"
    env, f = _fetch_env(tmp_path, {a: (b"same", "text/plain"), b: (b"same", "text/plain")})
    out = env.run([req(f, {"url": a}, "read_source"), req(f, {"url": b}, "read_source")])
    s1 = env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, lane="lane-a", identifier=a, **META)
    s2 = env.ledger.source_from_attempt(env.run_id, out[1].attempt_id, lane="lane-b", identifier=b, **META)
    assert s1.source_id == s2.source_id and s2.canonical_id == "doi:10.1234/abc"
    assert s2.retrieved_by == ("lane-a", "lane-b")
    snap = env.ledger.snapshot(env.run_id)
    assert len(snap.sources) == 1  # one record: two lanes are never independent corroboration
    events = [r["type"] for r in env.ctrl.conn.execute("SELECT type FROM events WHERE subject_id = ?", (s1.source_id,))]
    assert events == ["source.registered", "source.retrieved_again"]


def test_differing_bytes_for_one_work_keep_the_first_and_say_so(tmp_path: Path) -> None:
    a, b = "https://arxiv.org/abs/2401.01234v1", "https://arxiv.org/abs/2401.01234v2"
    env, f = _fetch_env(tmp_path, {a: (b"v1", "text/plain"), b: (b"v2", "text/plain")})
    out = env.run([req(f, {"url": a}, "read_source"), req(f, {"url": b}, "read_source")])
    s1 = env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, identifier=a, **META)
    s2 = env.ledger.source_from_attempt(env.run_id, out[1].attempt_id, identifier=b, **META)
    assert s2.source_id == s1.source_id and s2.content_digest == sha256_bytes(b"v1")
    payload = env.ctrl.conn.execute("SELECT payload_json FROM events WHERE type = 'source.retrieved_again'").fetchone()[
        0
    ]
    assert json.loads(payload)["kept_first_bytes"] is True


def test_a_named_work_is_verified_in_place_when_fetched_later(tmp_path: Path) -> None:
    url = "https://example.org/report"
    env, f = _fetch_env(tmp_path, {url: (b"bytes", "text/plain")})
    named = env.ledger.unretrieved_source(env.run_id, identifier="https://www.example.org/report/", **META)
    out = env.run([req(f, {"url": url}, "read_source")])
    got = env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, identifier=url, **META)
    assert got.source_id == named.source_id
    assert (got.existence_check, got.retrieval_kind, got.content_digest) == (
        "verified",
        "attempt",
        sha256_bytes(b"bytes"),
    )
    assert got.retrieved_by == ("input", env.ctrl.tasks(env.run_id)[0]["task_id"])


# ---------------------------------------------------------------------- derived sources and R1


def _derived(tmp_path: Path) -> tuple[Brokered, Any, Any]:
    url = "https://example.org/report.html"
    env, f = _fetch_env(tmp_path, {url: (HTML, "text/html; charset=utf-8")})
    out = env.run([req(f, {"url": url}, "read_source")])
    parent = env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, identifier=url, **META)
    return env, parent, env.ledger.extract_source(env.run_id, parent.source_id)


def _cite(env: Brokered, src: Any, deps: list[Dependency]) -> Any:
    text = env.ctrl.artifacts.read(src.content_digest)
    start = text.index(NEEDLE)
    loc = Locator(src.source_id, src.content_digest, "byte_range", start, start + len(NEEDLE), sha256_bytes(NEEDLE))
    claim = env.ledger.add_claim(
        env.run_id,
        text="EU household electricity prices rose 12% in 2023.",
        claim_type="observation",
        claimed_scope=SCOPE,
        evidence_scope=SCOPE,
        evidence=[Evidence(loc, "supports")],
        depends_on=deps,
    )
    env.ledger.add_review(
        env.run_id,
        audit_kind="entailment",
        verdict="PASS",
        subject_ids=[claim.ref],
        subject_digests=[sha256_bytes(claim.text.encode())],
        independence=REVIEWER,
        per_claim=[{"claim_id": claim.claim_id, "support_status": "supported", "reason": "fixture"}],
    )
    env.ledger.run_checks(env.run_id, [claim.claim_id])
    env.ledger.refresh(env.run_id)
    return env.ledger.current(claim.claim_id)


def _full_deps(env: Brokered, parent: Any, text: Any) -> list[Dependency]:
    allow = env.ledger.allow
    return [
        Dependency("source", text.source_id, text.content_digest),
        Dependency("source", parent.source_id, parent.content_digest),
        Dependency("package", EXTRACTOR_ID, allow[EXTRACTOR_ID]),
        Dependency("package", "agentigence/locator-match", allow["agentigence/locator-match"]),
    ]


def test_derived_source_reaches_r2_with_all_four_conditions(tmp_path: Path) -> None:
    env, parent, text = _derived(tmp_path)
    assert (text.retrieval_kind, text.retrieval_ref, text.extractor_id) == (
        "extraction",
        parent.source_id,
        EXTRACTOR_ID,
    )
    assert env.ctrl.artifacts.read(text.content_digest).startswith(b"Report\n")
    claim = _cite(env, text, _full_deps(env, parent, text))
    assert (claim.support_status, claim.reproduction_level) == ("supported", "R2")
    ev = env.ctrl.conn.execute("SELECT payload_json FROM events WHERE subject_id = ?", (text.source_id,)).fetchone()
    assert json.loads(ev[0])["reproduced"] is True


@pytest.mark.parametrize("drop", ["parent", "extractor"])
def test_derived_source_without_its_dependencies_is_r0(tmp_path: Path, drop: str) -> None:
    env, parent, text = _derived(tmp_path)
    deps = _full_deps(env, parent, text)
    deps = [d for d in deps if not (drop == "parent" and d.digest == parent.content_digest)]
    deps = [d for d in deps if not (drop == "extractor" and d.ref == EXTRACTOR_ID)]
    assert _cite(env, text, deps).reproduction_level == "R0"


def test_derived_source_with_an_extractor_outside_the_allowlist_is_r0(tmp_path: Path) -> None:
    env, parent, text = _derived(tmp_path)
    deps = _full_deps(env, parent, text)
    env.ledger.allow[EXTRACTOR_ID] = "sha256:" + "0" * 64  # the extractor changed since the text was made
    assert _cite(env, text, deps).reproduction_level == "R0"


def test_extraction_is_idempotent_and_needs_a_verified_parent(tmp_path: Path) -> None:
    env, parent, text = _derived(tmp_path)
    assert env.ledger.extract_source(env.run_id, parent.source_id).source_id == text.source_id
    with pytest.raises(LedgerError, match="verified"):
        env.ledger.extract_source(env.run_id, text.source_id)  # no extraction of an extraction
    named = env.ledger.unretrieved_source(env.run_id, identifier="https://example.org/other", **META)
    with pytest.raises(LedgerError, match="verified"):
        env.ledger.extract_source(env.run_id, named.source_id)


def test_extraction_that_does_not_reproduce_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = "https://example.org/r.txt"
    env, f = _fetch_env(tmp_path, {url: (b"text", "text/plain")})
    out = env.run([req(f, {"url": url}, "read_source")])
    parent = env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, identifier=url, **META)
    from intelligence_harness.retrieval import extract as ex

    counter = iter(range(100))
    monkeypatch.setattr(ex, "extract", lambda data, mt: str(next(counter)).encode())
    with pytest.raises(LedgerError, match="reproduce"):
        env.ledger.extract_source(env.run_id, parent.source_id)


def test_a_derived_source_whose_parent_is_also_a_derivation_never_holds_r1(tmp_path: Path) -> None:
    env, parent, text = _derived(tmp_path)
    snap = env.ledger.snapshot(env.run_id)
    fake = replace(snap.sources[text.source_id], retrieval_ref=text.source_id)
    from intelligence_harness.ledger.levels import r1_holds

    snap2 = replace(snap, sources={**snap.sources, text.source_id: fake})
    claim = env.ledger.add_claim(
        env.run_id,
        text="x",
        claim_type="observation",
        claimed_scope=SCOPE,
        evidence_scope=SCOPE,
        evidence=[],
        depends_on=_full_deps(env, parent, text),
    )
    loc = Locator(text.source_id, text.content_digest, "byte_range", 0, 1)
    assert not r1_holds(claim, loc, snap2, env.ledger.allow)


# ---------------------------------------------------------------------- receipts and gap freshness

V1 = {"q1": [hit("https://a.org/1"), hit("https://b.org/2")], "q2": [hit("https://c.org/3")]}
V2 = {"q1": [*V1["q1"], hit("https://new.org/4")], "q2": V1["q2"]}


def _search_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corpus: Corpus) -> tuple[Brokered, TavilySearch]:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t = TavilySearch(_test_transport=transport(corpus)[0], sleep=no_sleep)
    return brokered(tmp_path, [t], {t.name: "public_search"}), t


def _receipts(env: Brokered, out: list[Any], reqs: list[Any]) -> list[rc.Receipt]:
    pairs = zip(out, reqs, strict=True)
    return [env.ledger.record_search_receipt(env.run_id, o.attempt_id, q.request) for o, q in pairs]


def _gap(env: Brokered, receipt: rc.Receipt, text: str) -> Any:
    return env.ledger.add_claim(
        env.run_id,
        text=text,
        claim_type="observation",
        claimed_scope=SCOPE,
        evidence_scope=SCOPE,
        evidence=[],
        depends_on=[receipt.dependency()],
    )


def test_refresh_marks_only_the_gap_claim_whose_query_found_new_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, t = _search_env(tmp_path, monkeypatch, Corpus([V1, V2]))
    reqs = [req(t, {"query": q, "limit": 5}, "public_search") for q in ("q1", "q2", "q1", "q2")]
    out = env.run(reqs)
    r = [
        env.ledger.record_search_receipt(env.run_id, o.attempt_id, rq.request) for o, rq in zip(out, reqs, strict=True)
    ]
    assert r[0].canonical_ids == ("url:https://a.org/1", "url:https://b.org/2")
    assert r[2].canonical_ids[-1] == "url:https://new.org/4"
    affected = _gap(env, r[0], "No study measures q1.")
    unaffected = _gap(env, r[1], "No study measures q2.")
    now = rc.parse_time(r[3].searched_at) + timedelta(days=1)
    assert env.ledger.refresh_gaps(env.run_id, now=now) == [affected.ref]
    assert env.ledger.current(affected.claim_id).status == "stale"
    assert env.ledger.current(unaffected.claim_id).status == "current"
    snap = env.ledger.snapshot(env.run_id)
    (obj,) = snap.objections_for(affected.claim_id)
    assert obj.kind == "omission" and "new_evidence_unreviewed" in obj.statement and "new.org/4" in obj.statement
    gate = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, env.ledger.allow)
    assert {c.claim_ref: c.verdict for c in gate.per_claim}[affected.ref] == "STALE"
    # a second refresh changes nothing
    assert env.ledger.refresh_gaps(env.run_id, now=now) == []
    # earlier receipts are untouched and the cost of every search is on the effect ledger
    assert env.ledger.receipts(env.run_id)[r[0].receipt_id] == r[0]
    assert json.loads(env.ctrl.artifacts.read(r[0].artifact_digest))["canonical_ids"] == list(r[0].canonical_ids)
    costs = [row[0] for row in env.ctrl.conn.execute("SELECT settled_usd_micros FROM attempts ORDER BY rowid")]
    assert costs == [8_000] * 4


def test_dispositioned_new_work_keeps_the_claim_fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env, t = _search_env(tmp_path, monkeypatch, Corpus([V1, V2]))
    reqs = [req(t, {"query": "q1"}, "public_search"), req(t, {"query": "Q1  ", "limit": 7}, "public_search")]
    out = env.run(reqs)
    r = [
        env.ledger.record_search_receipt(env.run_id, o.attempt_id, rq.request) for o, rq in zip(out, reqs, strict=True)
    ]
    assert r[0].query_key == r[1].query_key  # case, spacing and limit do not make a new query
    claim = _gap(env, r[0], "No study measures q1.")
    with pytest.raises(LedgerError):
        env.ledger.disposition(env.run_id, "url:https://new.org/4", actor="worker", note="irrelevant")
    env.ledger.disposition(env.run_id, "url:https://new.org/4", actor="human:luck", note="off topic")
    now = rc.parse_time(r[1].searched_at)
    assert env.ledger.refresh_gaps(env.run_id, now=now) == []
    assert env.ledger.current(claim.claim_id).status == "current"


def test_receipts_expire_after_thirty_days(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env, t = _search_env(tmp_path, monkeypatch, Corpus([V1]))
    rq = req(t, {"query": "q2"}, "public_search")
    (out,) = env.run([rq])
    rec = env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request)
    claim = _gap(env, rec, "No study measures q2.")
    at = rc.parse_time(rec.searched_at)
    assert env.ledger.refresh_gaps(env.run_id, now=at + timedelta(days=30)) == []
    assert env.ledger.refresh_gaps(env.run_id, now=at + timedelta(days=31)) == [claim.ref]
    (obj,) = env.ledger.snapshot(env.run_id).objections_for(claim.claim_id)
    assert "receipt_expired" in obj.statement


def test_a_dependency_on_an_unknown_or_altered_receipt_is_not_fresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, t = _search_env(tmp_path, monkeypatch, Corpus([V1]))
    rq = req(t, {"query": "q2"}, "public_search")
    (out,) = env.run([rq])
    rec = env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request)
    claim = _gap(env, replace(rec, artifact_digest="sha256:" + "f" * 64), "No study measures q2.")
    assert env.ledger.refresh_gaps(env.run_id, now=rc.parse_time(rec.searched_at)) == [claim.ref]


def test_receipt_needs_the_bytes_that_were_sent_and_a_search_receiver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, t = _search_env(tmp_path, monkeypatch, Corpus([V1]))
    rq = req(t, {"query": "q2"}, "public_search")
    (out,) = env.run([rq])
    with pytest.raises(LedgerError, match="digest"):
        env.ledger.record_search_receipt(env.run_id, out.attempt_id, b'{"query": "other"}')
    first = env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request)
    assert env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request) == first
    body = json.loads(env.ctrl.artifacts.read(first.artifact_digest))
    assert body["schema"] == "search-receipt.v1" and body["query"] == "q2" and body["result_count"] == 1
    assert body["corpus"] == {"receiver": "tavily.search", "version": first.searched_at[:10]}


def test_fetch_attempt_cannot_become_a_receipt(tmp_path: Path) -> None:
    url = "https://example.org/x"
    env, f = _fetch_env(tmp_path, {url: (b"x", "text/plain")})
    rq = req(f, {"url": url}, "read_source")
    (out,) = env.run([rq])
    with pytest.raises(LedgerError, match="not a search receiver"):
        env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request)


# ---------------------------------------------------------------------- record and replay


def test_recorded_run_replays_exactly_with_the_original_search_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    recording = Recording(tmp_path / "rec")
    live = RecordingReceiver(TavilySearch(_test_transport=transport(Corpus([V1, V2]))[0], sleep=no_sleep), recording)
    env = brokered(tmp_path / "live", [live], {live.name: "public_search"})
    reqs = [req(live, {"query": "q1"}, "public_search"), req(live, {"query": "q1"}, "public_search")]
    out = env.run(reqs)
    live_receipts = [
        env.ledger.record_search_receipt(env.run_id, o.attempt_id, rq.request) for o, rq in zip(out, reqs, strict=True)
    ]
    entries = list(recording.entries())
    assert [e.request for e in entries] == [{"query": "q1"}, {"query": "q1"}]
    assert "tvly-test" not in recording.index_path.read_text()

    monkeypatch.delenv("TAVILY_API_KEY")  # a replay needs no key and no network
    replay = ReplayReceiver.like(live, recording)
    env2 = brokered(tmp_path / "replay", [replay], {replay.name: "public_search"})
    reqs2 = [req(replay, {"query": "q1"}, "public_search"), req(replay, {"query": "q1"}, "public_search")]
    assert all(r.max_cost_usd_micros == 0 for r in reqs2)
    out2 = env2.run(reqs2)
    assert [o.body for o in out2] == [o.body for o in out]
    replayed = [
        env2.ledger.record_search_receipt(env2.run_id, o.attempt_id, rq.request)
        for o, rq in zip(out2, reqs2, strict=True)
    ]
    assert [(r.searched_at, r.canonical_ids) for r in replayed] == [
        (r.searched_at, r.canonical_ids) for r in live_receipts
    ]
    rows = env2.ctrl.conn.execute("SELECT settled_usd_micros FROM attempts").fetchall()
    assert [row[0] for row in rows] == [0, 0]


def test_replay_miss_is_not_sent_and_a_damaged_body_is_detected(tmp_path: Path) -> None:
    recording = Recording(tmp_path / "rec")
    replay = ReplayReceiver(recording, "tavily.search", "public_web")
    with pytest.raises(NotSent):
        replay.invoke("e", b'{"query": "never recorded"}')
    from intelligence_harness.providers.base import Response
    from intelligence_harness.retrieval.recording import RecordingError

    entry = recording.add("tavily.search", b'{"query":"q"}', Response(200, b"body", 8000))
    (tmp_path / "rec" / "bodies" / entry.body_digest.removeprefix("sha256:")).write_bytes(b"tampered")
    with pytest.raises(RecordingError):
        ReplayReceiver(recording, "tavily.search", "public_web").invoke("e", b'{ "query" : "q" }')


def test_only_first_party_receivers_can_be_recorded(tmp_path: Path) -> None:
    class Outside:
        name, destination = "x", "public_web"

    with pytest.raises(TypeError):
        RecordingReceiver(Outside(), Recording(tmp_path))


def test_ledger_allowlist_has_the_extractor() -> None:
    from intelligence_harness.checks import first_party_allowlist
    from intelligence_harness.retrieval.extract import extractor_digest

    assert first_party_allowlist()[EXTRACTOR_ID] == extractor_digest()


def test_new_work_that_a_current_claim_cites_counts_as_reviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t = TavilySearch(_test_transport=transport(Corpus([V1, V2]))[0], sleep=no_sleep)
    new_url = "https://new.org/4"
    f = _fetcher({new_url: (HTML, "text/html")})
    env = brokered(tmp_path, [t, f], {t.name: "public_search", f.name: "read_source"})
    reqs = [req(t, {"query": "q1"}, "public_search"), req(t, {"query": "q1"}, "public_search")]
    out = env.run([*reqs, req(f, {"url": new_url}, "read_source")])
    r = _receipts(env, out[:2], reqs)
    gap = _gap(env, r[0], "No study measures q1.")
    parent = env.ledger.source_from_attempt(env.run_id, out[2].attempt_id, identifier=new_url, **META)
    text = env.ledger.extract_source(env.run_id, parent.source_id)
    _cite(env, text, _full_deps(env, parent, text))  # the new work is now the subject of a claim
    assert env.ledger.refresh_gaps(env.run_id, now=rc.parse_time(r[1].searched_at)) == []
    assert env.ledger.current(gap.claim_id).status == "current"
