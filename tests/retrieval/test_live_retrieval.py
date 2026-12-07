"""Live retrieval checks. Skipped unless IH_LIVE=1 (see tests/conftest.py).

Free receivers (Crossref, arXiv, OpenAlex singleton, page fetch) run with no key. Tavily runs only when
TAVILY_API_KEY is set: one basic search, 1 credit ($0.008 at the pay-as-you-go price; free-tier credits first).
Every response is recorded under a temporary directory and replayed, to check the replay path against real bytes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from intelligence_harness.retrieval import receivers as rv
from intelligence_harness.retrieval.recording import Recording, RecordingReceiver, ReplayReceiver
from intelligence_harness.retrieval.results import parse

DOI = "10.1038/nature14539"  # LeCun, Bengio, Hinton, "Deep learning", Nature 2015


def _b(obj: object) -> bytes:
    return json.dumps(obj).encode()


@pytest.mark.live
def test_live_crossref_doi_and_replay(tmp_path: Path) -> None:
    rec = Recording(tmp_path)
    live = RecordingReceiver(rv.CrossrefWorks(), rec)
    try:
        resp = live.invoke("live-cr", _b({"doi": DOI}))
    finally:
        live.close()
    assert resp.status == 200 and resp.cost_usd_micros == 0
    rows, _ = parse("crossref.works", resp.body)
    assert [r.canonical_id for r in rows] == [f"doi:{DOI}"]
    again = ReplayReceiver.like(live, rec).invoke("replay", _b({"doi": DOI}))
    assert again.body == resp.body and again.cost_usd_micros == 0


@pytest.mark.live
def test_live_arxiv_and_openalex_singleton() -> None:
    with rv.ArxivQuery() as ax:
        feed = ax.invoke("live-ax", _b({"id_list": ["1706.03762"]}))
    assert feed.status == 200
    assert [r.canonical_id for r in parse("arxiv.query", feed.body)[0]] == ["arxiv:1706.03762"]
    with rv.OpenAlexWorks() as oa:
        work = oa.invoke("live-oa", _b({"doi": DOI}))
    assert work.status == 200 and work.cost_usd_micros == 0
    assert parse("openalex.works", work.body)[0][0].canonical_id == f"doi:{DOI}"


@pytest.mark.live
def test_live_fetch_of_a_public_page() -> None:
    with rv.FetchReceiver() as f:
        out = f.invoke("live-fetch", _b({"url": "https://example.com/"}))
    assert out.status == 200 and b"Example Domain" in out.body
    assert out.usage["content_type"].startswith("text/html")


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("TAVILY_API_KEY"), reason="TAVILY_API_KEY not set")
def test_live_tavily_basic_search_costs_one_credit() -> None:
    request = _b({"query": "transformer architecture attention is all you need", "limit": 3})
    with rv.TavilySearch() as t:
        assert t.price(request) == 8_000
        out = t.invoke("live-tvly", request)
    assert out.status == 200 and out.cost_usd_micros == 8_000
    rows, _ = parse("tavily.search", out.body)
    assert 1 <= len(rows) <= 3
