"""Receiver contract tests on mock transports (ADR-028 §1). No network."""

from __future__ import annotations

import json

import httpx2
import pytest

from intelligence_harness.providers.base import NotSent, Uncertain
from intelligence_harness.retrieval import receivers as rv

from .support import no_sleep, public, transport

OK_JSON: dict[str, list[str]] = {"results": []}


def _ok(req: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json=OK_JSON)


def _b(obj: object) -> bytes:
    return json.dumps(obj).encode()


# ---------------------------------------------------------------------- fetch


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x",
        "http://10.0.0.5/x",
        "http://[::1]/x",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost/x",
        "http://printer.local/x",
        "ftp://example.org/x",
        "file:///etc/passwd",
    ],
)
def test_fetch_refuses_private_and_non_http_urls_before_send(url: str) -> None:
    t, seen = transport(_ok)
    r = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public)
    with pytest.raises(NotSent):
        r.invoke("e", _b({"url": url}))
    assert seen == []


def test_fetch_follows_redirects_hop_by_hop_and_refuses_a_private_target() -> None:
    def handler(req: httpx2.Request) -> httpx2.Response:
        if req.url.path == "/a":
            return httpx2.Response(301, headers={"location": "/b"})
        if req.url.path == "/b":
            return httpx2.Response(302, headers={"location": "http://127.0.0.1/secret"})
        return httpx2.Response(200, content=b"never")

    t, seen = transport(handler)
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://example.org/a"})
    )
    assert out.status == 302  # the refused hop is not taken; the redirect itself is the answer
    assert [str(r.url) for r in seen] == ["https://example.org/a", "https://example.org/b"]
    assert out.usage["redirects"][-1] == {"refused": "redirect target is not a public http(s) URL"}


def test_fetch_stops_after_five_redirects() -> None:
    def handler(req: httpx2.Request) -> httpx2.Response:
        n = int(req.url.path.strip("/") or 0)
        return httpx2.Response(302, headers={"location": f"/{n + 1}"})

    t, seen = transport(handler)
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://example.org/0"})
    )
    assert out.status == 302 and len(seen) == rv.MAX_REDIRECTS + 1


def test_fetch_records_final_url_and_content_type_and_costs_nothing() -> None:
    t, _ = transport(lambda req: httpx2.Response(200, content=b"<p>x</p>", headers={"content-type": "text/html"}))
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://Example.org/r"})
    )
    assert (out.status, out.body, out.cost_usd_micros) == (200, b"<p>x</p>", 0)
    assert out.usage["final_url"] == "https://Example.org/r" and out.usage["content_type"] == "text/html"


def test_fetch_body_over_the_cap_is_a_413_with_a_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rv, "MAX_BODY_BYTES", 10)
    t, _ = transport(lambda req: httpx2.Response(200, content=b"x" * 11))
    out = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public).invoke(
        "e", _b({"url": "https://example.org/big"})
    )
    assert out.status == 413 and out.usage["flags"] == ["body_exceeded_cap"] and out.body == b""


def test_fetch_extra_fields_are_refused() -> None:
    t, seen = transport(_ok)
    with pytest.raises(NotSent):
        rv.FetchReceiver(_test_transport=t, resolve=public).invoke(
            "e", _b({"url": "https://example.org", "headers": {"a": "b"}})
        )
    assert seen == []


# ---------------------------------------------------------------------- failure classification


def test_connect_error_is_not_sent_and_read_timeout_is_uncertain() -> None:
    def refuse(req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=req)

    def slow(req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=req)

    with pytest.raises(NotSent):
        rv.CrossrefWorks(_test_transport=transport(refuse)[0], sleep=no_sleep).invoke("e", _b({"query": "q"}))
    with pytest.raises(Uncertain):
        rv.CrossrefWorks(_test_transport=transport(slow)[0], sleep=no_sleep).invoke("e", _b({"query": "q"}))


def test_no_receiver_retries_a_server_error() -> None:
    t, seen = transport(lambda req: httpx2.Response(503))
    out = rv.OpenAlexWorks(_test_transport=t, sleep=no_sleep).invoke("e", _b({"query": "q"}))
    assert out.status == 503 and len(seen) == 1


# ---------------------------------------------------------------------- pacing


def test_each_receiver_keeps_its_minimum_interval() -> None:
    now = [100.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    t, _ = transport(lambda req: httpx2.Response(200, content=b"<feed xmlns='http://www.w3.org/2005/Atom'/>"))
    r = rv.ArxivQuery(_test_transport=t, sleep=sleep, clock=lambda: now[0])
    r.invoke("e1", _b({"query": "q"}))
    now[0] += 1.0
    r.invoke("e2", _b({"query": "q"}))
    assert slept == [pytest.approx(2.0)]


def test_crossref_interval_depends_on_the_polite_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    r = rv.CrossrefWorks()
    assert r.min_interval == 1.0
    monkeypatch.setenv("IH_CROSSREF_MAILTO", "ops@example.org")
    assert r.min_interval == 0.34
    _item, url, _h = r.build({"query": "x"})
    assert "mailto=ops%40example.org" in url


def test_crossref_sends_no_contact_unless_configured() -> None:
    t, seen = transport(lambda req: httpx2.Response(200, json={"message": {"items": []}}))
    rv.CrossrefWorks(_test_transport=t, sleep=no_sleep).invoke("e", _b({"query": "x"}))
    assert "mailto" not in str(seen[0].url)


# ---------------------------------------------------------------------- fees


def test_fees_come_from_the_price_table() -> None:
    oa = rv.OpenAlexWorks()
    assert oa.price(_b({"query": "q"})) == 1_000
    assert oa.price(_b({"filter": "publication_year:2024"})) == 100
    assert oa.price(_b({"doi": "10.1234/x"})) == 0
    assert rv.CrossrefWorks().price(_b({"query": "q"})) == 0
    assert rv.ArxivQuery().price(_b({"query": "q"})) == 0
    assert rv.FetchReceiver(resolve=public).price(_b({"url": "https://example.org"})) == 0


def test_tavily_price_by_depth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t = rv.TavilySearch()
    assert t.price(_b({"query": "q"})) == 8_000
    assert t.price(_b({"query": "q", "search_depth": "advanced"})) == 16_000


def test_tavily_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t, seen = transport(lambda req: httpx2.Response(200, json={"results": []}))
    out = rv.TavilySearch(_test_transport=t, sleep=no_sleep).invoke("e", _b({"query": "  q  ", "limit": 3}))
    sent = seen[0]
    assert sent.method == "POST" and str(sent.url) == "https://api.tavily.com/search"
    assert sent.headers["authorization"] == "Bearer tvly-test"
    assert json.loads(sent.content) == {
        "query": "q",
        "max_results": 3,
        "search_depth": "basic",
        "include_answer": False,
        "auto_parameters": False,
    }
    assert out.cost_usd_micros == 8_000 and out.usage["fee_item"] == "search_basic"


@pytest.mark.parametrize(
    "obj",
    [
        {"query": "q", "include_answer": True},
        {"query": "q", "auto_parameters": True},
        {"query": "q", "search_depth": "fast"},
        {"query": "q", "include_raw_content": "markdown"},
        {"query": "q", "limit": 0},
        {"query": "q", "limit": 21},
        {"query": ""},
        {"query": "q", "topic": 3},
    ],
)
def test_tavily_refuses_unpriceable_or_unsupported_requests(monkeypatch: pytest.MonkeyPatch, obj: object) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    t, seen = transport(_ok)
    with pytest.raises(NotSent):
        rv.TavilySearch(_test_transport=t).invoke("e", _b(obj))
    assert seen == []


@pytest.mark.parametrize("cls", [rv.TavilySearch, rv.BraveWebSearch])
def test_web_search_without_a_key_is_refused_before_send(cls: type[rv.HttpReceiver]) -> None:
    t, seen = transport(_ok)
    with pytest.raises(NotSent):
        cls(_test_transport=t).invoke("e", _b({"query": "q"}))
    with pytest.raises(ValueError):
        cls().price(_b({"query": "q"}))
    assert seen == []


def test_openalex_key_is_sent_only_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "api_key" not in rv.OpenAlexWorks().build({"query": "q"})[1]
    monkeypatch.setenv("OPENALEX_API_KEY", "k&1")
    assert rv.OpenAlexWorks().build({"query": "q"})[1].endswith("&api_key=k%261")
    assert rv.OpenAlexWorks().build({"doi": "10.1234/x"})[1].endswith("/works/doi:10.1234/x?api_key=k%261")


def test_every_receiver_is_first_party_and_public_web() -> None:
    from intelligence_harness.providers.base import FirstPartyReceiver

    for cls in (*rv.SEARCH_RECEIVERS, rv.FetchReceiver):
        r: rv.HttpReceiver = cls()
        assert isinstance(cls(), FirstPartyReceiver)
        assert r.destination == rv.PUBLIC_WEB and r.max_retries == 0
