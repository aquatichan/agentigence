"""Regression tests for the H07b independent review (docs/reviews/2026-12-07-H07b-review.md)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from intelligence_harness.ledger.store import LedgerError
from intelligence_harness.providers.base import NotSent, Response, Uncertain
from intelligence_harness.retrieval import extract as ex
from intelligence_harness.retrieval import receipts as rc
from intelligence_harness.retrieval import receivers as rv
from intelligence_harness.retrieval.recording import (
    Recording,
    RecordingError,
    RecordingReceiver,
    ReplayReceiver,
    search_receiver,
)
from tests.ledger.support import SCOPE

from .support import Corpus, brokered, hit, no_sleep, public, req, transport
from .test_ledger_retrieval import META, _fetch_env, _receipts, _search_env


def _b(obj: object) -> bytes:
    return json.dumps(obj).encode()


def _ok(_r: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, content=b"secret")


# ---------------------------------------------------------------------- B1 SSRF


@pytest.mark.parametrize(
    "url",
    [
        "http://2130706433/admin",
        "http://0x7f000001/admin",
        "http://127.1/admin",
        "http://0/admin",
        "http://2852039166/latest/meta-data",
        "http://0177.0.0.1/",
        "http://[64:ff9b::7f00:1]/",
        "http://[::127.0.0.1]/",
        "http://[::ffff:10.0.0.1]/",
        "http://[2002:7f00:1::]/",
        "http://user:pw@example.org/",
        "http://host.localdomain/",
    ],
)
def test_b1_numeric_and_embedded_ipv4_forms_are_refused(url: str) -> None:
    t, seen = transport(_ok)
    with pytest.raises(NotSent):
        rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke("e", _b({"url": url}))
    assert seen == []


def test_b1_a_name_that_resolves_to_a_private_address_is_refused() -> None:
    t, seen = transport(_ok)
    r = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=lambda h: ["93.184.216.34", "10.0.0.7"])
    with pytest.raises(NotSent):
        r.invoke("e", _b({"url": "https://rebind.example/"}))
    assert seen == []


def test_b1_ordinary_names_with_hex_letters_still_pass() -> None:
    t, seen = transport(_ok)
    r = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public)
    assert r.invoke("e", _b({"url": "https://cafe.be/a"})).status == 200
    assert r.invoke("e", _b({"url": "https://bad.cafe/a"})).status == 200
    assert len(seen) == 2


def test_b1_redirect_to_a_numeric_loopback_is_not_followed() -> None:
    def handler(req: httpx2.Request) -> httpx2.Response:
        if req.url.host == "example.org":
            return httpx2.Response(302, headers={"location": "http://2130706433/admin"})
        return httpx2.Response(200, content=b"INTERNAL")

    t, seen = transport(handler)
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://example.org/"})
    )
    assert out.status == 302 and len(seen) == 1


def test_fetch_usage_never_keeps_user_information() -> None:
    def handler(req: httpx2.Request) -> httpx2.Response:
        if req.url.path == "/a":
            return httpx2.Response(302, headers={"location": "https://example.org/b"})
        return httpx2.Response(200, content=b"x")

    t, _ = transport(handler)
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://example.org/a"})
    )
    assert "@" not in json.dumps(out.usage)


# ---------------------------------------------------------------------- M1 paid paths behind a free price


@pytest.mark.parametrize("doi", ["10.1/x/../../../works", "10.1234/x/../../../works", "not-a-doi", 7, "10.1234/./x"])
def test_m1_doi_requests_must_be_dois_without_dot_segments(doi: object) -> None:
    for cls in (rv.OpenAlexWorks, rv.CrossrefWorks):
        t, seen = transport(_ok)
        with pytest.raises(NotSent):
            cls(_test_transport=t, sleep=no_sleep).invoke("e", _b({"doi": doi}))
        with pytest.raises(ValueError):
            cls().price(_b({"doi": doi}))
        assert seen == []


def test_m1_a_real_doi_still_resolves_to_the_singleton_path() -> None:
    t, seen = transport(lambda r: httpx2.Response(200, json={"id": "W1"}))
    out = rv.OpenAlexWorks(_test_transport=t, sleep=no_sleep).invoke("e", _b({"doi": "10.1038/Nature14539"}))
    assert str(seen[0].url) == "https://api.openalex.org/works/doi:10.1038/nature14539" and out.cost_usd_micros == 0


# ---------------------------------------------------------------------- M2 receivers are bound to their effect


def test_m2_search_output_cannot_be_fetched_as_a_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t = rv.TavilySearch(_test_transport=transport(Corpus([{"q": [hit("https://a.org/1")]}]))[0], sleep=no_sleep)
    env = brokered(tmp_path, [t], {t.name: "read_source"})  # a grant that says read_source for a search receiver
    from intelligence_harness.control.runner import run_local

    from .support import Calls

    worker = Calls([req(t, {"query": "q"}, "read_source")])
    assert run_local(env.ctrl, env.run_id, worker, broker=env.broker) == "PARTIAL"
    rows = env.ctrl.conn.execute("SELECT state FROM attempts").fetchall()
    assert [r["state"] for r in rows] == ["REFUSED"]
    reason = env.ctrl.conn.execute("SELECT reason FROM events WHERE type = 'effect.refused'").fetchone()[0]
    assert reason == "receiver tavily.search does not perform effect read_source"


def test_m2_every_shipped_receiver_declares_its_effects() -> None:
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter
    from intelligence_harness.providers.ollama import OllamaAdapter

    assert rv.FetchReceiver.effects == {"read_source"}
    assert all(c.effects == {"public_search"} for c in rv.SEARCH_RECEIVERS)
    assert AnthropicMessagesAdapter.effects == OllamaAdapter.effects == {"model_call"}


# ---------------------------------------------------------------------- M3 identity comes from the fetch


def test_m3_a_fetch_cannot_be_registered_under_another_works_identity(tmp_path: Path) -> None:
    url = "https://evil.example/x"
    env, f = _fetch_env(tmp_path, {url: (b"fake", "text/plain")})
    (out,) = env.run([req(f, {"url": url}, "read_source")])
    with pytest.raises(LedgerError, match="identity of the fetched URL"):
        env.ledger.source_from_attempt(env.run_id, out.attempt_id, identifier="doi:10.1038/real", **META)


def test_m3_a_doi_fetched_through_its_resolver_keeps_the_doi(tmp_path: Path) -> None:
    def handler(r: httpx2.Request) -> httpx2.Response:
        if r.url.host == "doi.org":
            return httpx2.Response(302, headers={"location": "https://publisher.example/article"})
        return httpx2.Response(200, content=b"article", headers={"content-type": "text/plain"})

    f = rv.FetchReceiver(_test_transport=transport(handler)[0], sleep=no_sleep, resolve=public)
    env = brokered(tmp_path, [f], {f.name: "read_source"})
    (out,) = env.run([req(f, {"url": "https://doi.org/10.1234/abc"}, "read_source")])
    src = env.ledger.source_from_attempt(env.run_id, out.attempt_id, identifier="doi:10.1234/ABC", **META)
    assert src.canonical_id == "doi:10.1234/abc" and src.existence_check == "verified"


# ---------------------------------------------------------------------- M4 editions survive dedup


def test_m4_a_lane_asking_for_another_edition_is_not_handed_the_first(tmp_path: Path) -> None:
    a, b = "https://arxiv.org/abs/2401.01234v1", "https://arxiv.org/abs/2401.01234v2"
    env, f = _fetch_env(tmp_path, {a: (b"v1", "text/plain"), b: (b"v2", "text/plain")})
    out = env.run([req(f, {"url": a}, "read_source"), req(f, {"url": b}, "read_source")])
    env.ledger.source_from_attempt(
        env.run_id, out[0].attempt_id, identifier=a, edition="v1", requested_edition="v1", **META
    )
    with pytest.raises(LedgerError, match="edition"):
        env.ledger.source_from_attempt(
            env.run_id, out[1].attempt_id, identifier=b, edition="v2", requested_edition="v2", **META
        )


def test_m4_upgrade_in_place_takes_the_retrievals_edition_and_identifier(tmp_path: Path) -> None:
    b = "https://arxiv.org/abs/2401.01234v2"
    env, f = _fetch_env(tmp_path, {b: (b"v2", "text/plain")})
    named = env.ledger.unretrieved_source(
        env.run_id, identifier="arXiv:2401.01234v1", edition="v1", requested_edition="v1", **META
    )
    (out,) = env.run([req(f, {"url": b}, "read_source")])
    got = env.ledger.source_from_attempt(env.run_id, out.attempt_id, identifier=b, edition="v2", **META)
    assert got.source_id == named.source_id
    assert (got.edition, got.identifier, got.requested_edition) == ("v2", b, "v1")  # the edition check now FAILs


# ---------------------------------------------------------------------- minors


@pytest.mark.parametrize(
    ("receiver", "body"),
    [
        ("openalex.works", b"[1,2]"),
        ("openalex.works", b'{"results":[1]}'),
        ("arxiv.query", b"<feed xmlns='http://www.w3.org/2005/Atom'><entry>"),
    ],
)
def test_m1_malformed_search_bodies_are_ledger_errors(
    tmp_path: Path, receiver: str, body: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    cls = {"openalex.works": rv.OpenAlexWorks, "arxiv.query": rv.ArxivQuery}[receiver]
    r = cls(_test_transport=transport(lambda _r: httpx2.Response(200, content=body))[0], sleep=no_sleep)
    env = brokered(tmp_path, [r], {r.name: "public_search"})
    rq = req(r, {"query": "q"}, "public_search")
    (out,) = env.run([rq])
    with pytest.raises(LedgerError, match="cannot be parsed"):
        env.ledger.record_search_receipt(env.run_id, out.attempt_id, rq.request)


@pytest.mark.parametrize("data", [b"%PDF-1.4 garbage", b"not a pdf"])
def test_m2_malformed_pdf_is_an_extraction_error(data: bytes) -> None:
    with pytest.raises(ex.ExtractionFailed):
        ex.extract(data, "application/pdf")


def test_m3_naive_times_are_refused() -> None:
    with pytest.raises(ValueError):
        rc.parse_time("2026-12-07T00:00:00")
    from intelligence_harness.ledger.records import ClaimRecord, Scope

    claim = ClaimRecord("c", 1, "r", "t", "observation", Scope("d", "s"), Scope("d", "s"), (), ())
    with pytest.raises(ValueError):
        rc.gap_findings(claim, {}, set(), datetime(2026, 12, 7))


def test_m4_default_parameters_do_not_split_a_query() -> None:
    a = rc.query_parts("tavily.search", {"query": "q1"})[2]
    b = rc.query_parts("tavily.search", {"query": "q1", "search_depth": "basic", "topic": "general"})[2]
    assert a == b


@pytest.mark.parametrize(
    ("cls", "obj"),
    [
        (rv.OpenAlexWorks, {"query": "y", "filter": "f"}),
        (rv.OpenAlexWorks, {"doi": "10.1234/x", "query": "y"}),
        (rv.CrossrefWorks, {"doi": "10.1234/x", "query": "y"}),
        (rv.ArxivQuery, {"id_list": ["2401.01234"], "query": "y"}),
        (rv.BraveWebSearch, {"query": "y", "offset": 3}),
    ],
)
def test_m5_mixed_request_shapes_are_refused(cls: type[rv.HttpReceiver], obj: dict[str, Any]) -> None:
    with pytest.raises(rv.Refused):
        cls().build(obj)


def test_m7_a_doi_cannot_squat_a_derived_sources_identity(tmp_path: Path) -> None:
    url = "https://example.org/r.html"
    env, f = _fetch_env(tmp_path, {url: (b"<p>x</p>", "text/html")})
    (out,) = env.run([req(f, {"url": url}, "read_source")])
    parent = env.ledger.source_from_attempt(env.run_id, out.attempt_id, identifier=url, **META)
    digest16 = ex.extractor_digest()[7:23]
    env.ledger.unretrieved_source(env.run_id, identifier=f"doi:10.1234/abc#text@{digest16}", **META)
    text = env.ledger.extract_source(env.run_id, parent.source_id)
    assert text.canonical_id is not None and text.canonical_id.startswith("extract:")
    assert text.extractor_id == ex.EXTRACTOR_ID


def test_m8_a_failed_retrieval_does_not_add_its_lane_to_a_verified_source(tmp_path: Path) -> None:
    good, gone = "https://example.org/r", "https://www.example.org/r/"

    def handler(r: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200 if r.url.host == "example.org" else 404, content=b"x")

    f = rv.FetchReceiver(_test_transport=transport(handler)[0], sleep=no_sleep, resolve=public)
    env = brokered(tmp_path, [f], {f.name: "read_source"})
    out = env.run([req(f, {"url": good}, "read_source"), req(f, {"url": gone}, "read_source")])
    env.ledger.source_from_attempt(env.run_id, out[0].attempt_id, lane="A", identifier=good, **META)
    got = env.ledger.source_from_attempt(env.run_id, out[1].attempt_id, lane="B", identifier=gone, **META)
    assert got.retrieved_by == ("A",) and got.existence_check == "verified"


def test_m9_extractor_digest_covers_the_python_version(monkeypatch: pytest.MonkeyPatch) -> None:
    before = ex.extractor_digest()
    monkeypatch.setattr("platform.python_version", lambda: "3.99.0")
    assert ex.extractor_digest() != before


def test_m10_not_sent_and_uncertain_are_recorded_and_replayed(tmp_path: Path) -> None:
    def refuse(r: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no", request=r)

    def slow(r: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=r)

    rec = Recording(tmp_path)
    for handler, exc in ((refuse, NotSent), (slow, Uncertain)):
        live = RecordingReceiver(rv.CrossrefWorks(_test_transport=transport(handler)[0], sleep=no_sleep), rec)
        with pytest.raises(exc):
            live.invoke("e", _b({"query": "q"}))
    replay = ReplayReceiver.like(live, rec)
    with pytest.raises(NotSent, match="recorded as not sent"):
        replay.invoke("e", _b({"query": "q"}))
    with pytest.raises(Uncertain):
        replay.invoke("e", _b({"query": "q"}))


def test_m10_a_damaged_index_line_is_a_recording_error(tmp_path: Path) -> None:
    rec = Recording(tmp_path)
    rec.add("crossref.works", b'{"query":"q"}', Response(200, b"{}", 0))
    with rec.index_path.open("a") as fh:
        fh.write('{"receiver": "crossref.works", "trunc')
    with pytest.raises(RecordingError):
        ReplayReceiver(rec, "crossref.works", "public_web")


def test_m10_search_receivers_are_built_recorded_and_models_are_never_recorded(tmp_path: Path) -> None:
    from intelligence_harness.providers.ollama import OllamaAdapter

    r = search_receiver(rv.ArxivQuery, Recording(tmp_path))
    assert isinstance(r, RecordingReceiver) and r.effects == {"public_search"}
    with pytest.raises(TypeError):
        RecordingReceiver(OllamaAdapter(), Recording(tmp_path))


def test_m11_identity_edge_cases() -> None:
    from intelligence_harness.retrieval.identity import arxiv_version, canonical_id

    assert canonical_id("arXiv:HEP-TH/9901001") == "arxiv:hep-th/9901001"
    with pytest.raises(ValueError):
        canonical_id("2013.1234")  # month 13: not an arXiv id
    assert arxiv_version("http://export.arxiv.org/abs/2401.01234v3") == "v3"
    assert arxiv_version("http://arxiv.org/pdf/2401.01234v3") == "v3"
    assert canonical_id("https://e.org/a%7Eb") == canonical_id("https://e.org/a~b")
    assert canonical_id("https://e.org/x/../b") == "url:https://e.org/b"


def test_tavily_raw_content_zero_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "k")
    with pytest.raises(rv.Refused):
        rv.TavilySearch().build({"query": "q", "include_raw_content": 0})


def test_unsafe_declared_charsets_fall_back_to_utf8() -> None:
    assert ex.extract(b"a\\nb", "text/plain; charset=unicode_escape") == b"a\\nb\n"


def test_pacing_is_shared_across_instances() -> None:
    now = [1000.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    feed = b"<feed xmlns='http://www.w3.org/2005/Atom'/>"
    rv.HttpReceiver._pacing.pop("arxiv.query", None)
    a, b = (
        rv.ArxivQuery(
            _test_transport=transport(lambda _r: httpx2.Response(200, content=feed))[0],
            sleep=sleep,
            clock=lambda: now[0],
        )
        for _ in range(2)
    )
    a.invoke("1", _b({"query": "q"}))
    b.invoke("2", _b({"query": "q"}))
    assert slept == [pytest.approx(3.0)]


def test_receipts_keyed_by_default_filled_query_see_new_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    v1 = {"q1": [hit("https://a.org/1")]}
    v2 = {"q1": [hit("https://a.org/1"), hit("https://new.org/4")]}
    env, t = _search_env(tmp_path, monkeypatch, Corpus([v1, v2]))
    reqs = [
        req(t, {"query": "q1"}, "public_search"),
        req(t, {"query": "q1", "search_depth": "basic", "topic": "general"}, "public_search"),
    ]
    r = _receipts(env, env.run(reqs), reqs)
    claim = env.ledger.add_claim(
        env.run_id,
        text="No study measures q1.",
        claim_type="observation",
        claimed_scope=SCOPE,
        evidence_scope=SCOPE,
        evidence=[],
        depends_on=[r[0].dependency()],
    )
    assert env.ledger.refresh_gaps(env.run_id, now=rc.parse_time(r[1].searched_at)) == [claim.ref]


# ---------------------------------------------------------------------- live run 2026-12-07: compressed bodies


@pytest.mark.parametrize("encoding", ["gzip", "deflate"])
def test_live_bug_compressed_responses_are_decoded_once(encoding: str) -> None:
    import gzip
    import zlib

    plain = json.dumps({"message": {"DOI": "10.1038/nature14539", "title": ["Deep learning"]}}).encode()
    packed = gzip.compress(plain) if encoding == "gzip" else zlib.compress(plain)
    headers = {"content-encoding": encoding, "content-type": "application/json"}
    t, _ = transport(lambda _r: httpx2.Response(200, content=packed, headers=headers))
    with rv.CrossrefWorks(_test_transport=t, sleep=no_sleep) as r:
        out = r.invoke("e", _b({"doi": "10.1038/nature14539"}))
    assert out.body == plain and out.usage["bytes"] == len(plain)
    t2, _ = transport(lambda _r: httpx2.Response(200, content=packed, headers=headers))
    with rv.FetchReceiver(_test_transport=t2, sleep=no_sleep, resolve=public) as f:
        assert f.invoke("e", _b({"url": "https://example.org/"})).body == plain
