"""Retrieval receivers (ADR-028 §1): page fetch, scholarly search (OpenAlex, Crossref, arXiv) and web search.

Each receiver takes a small JSON request, builds one HTTP GET, and returns the provider's raw bytes as the response
body. They share the adapter rules of ADR-027: no client retries, no automatic redirects, a hop counter for
classifying failures, a per-request price from the price table, and no request text in logs. Each keeps a minimum
interval between its own requests, to honour the providers' rate limits.

Requests (all JSON objects):

- ``http.fetch``: ``{"url": str}``.
- ``openalex.works``: ``{"query": str, "limit": int}`` (search), ``{"filter": str, "limit": int}`` (list) or
  ``{"doi": str}`` (singleton).
- ``crossref.works``: ``{"query": str, "limit": int}`` or ``{"doi": str}``.
- ``arxiv.query``: ``{"query": str, "limit": int}`` or ``{"id_list": [str, ...]}``.
- ``tavily.search`` (the default web search, owner's choice 2026-12-07): ``{"query": str, "limit": int,
  "search_depth": "basic"|"advanced", ...}``.
- ``brave.web_search`` (kept as an alternative; the web-search receiver is swappable): ``{"query": str, "limit": int}``.
"""

from __future__ import annotations

import ipaddress
import json
import os
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import httpx2

from intelligence_harness.providers import _common
from intelligence_harness.providers._common import request_object
from intelligence_harness.providers.base import NO_DEDUP, FirstPartyReceiver, NotSent, ReceiverDedup, Response
from intelligence_harness.providers.pricing import PriceTable, UnpricedModel, load_prices

PUBLIC_WEB = "public_web"
MAX_BODY_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_QUERY_CHARS = 1_000
USER_AGENT = "agentigence/0.1 (+https://github.com/aquatichan/agentigence)"


class Refused(ValueError):
    """The request is not allowed (bad URL, private address, malformed). Nothing is sent."""


def _check_public_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Refused("only http(s) URLs with a host can be fetched")
    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise Refused("local host names are refused")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url  # a name: DNS rebinding to a private address is a known v0.1 gap (ADR-028 §1)
    if not ip.is_global:
        raise Refused("private, loopback, link-local and reserved addresses are refused")
    return url


def _limit(obj: dict[str, Any], default: int, maximum: int) -> int:
    n = obj.get("limit", default)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= maximum:
        raise Refused(f"limit must be an integer in 1..{maximum}")
    return n


def _query(obj: dict[str, Any]) -> str:
    q = obj.get("query")
    if not isinstance(q, str) or not q.strip() or len(q) > MAX_QUERY_CHARS:
        raise Refused(f"query must be a non-empty string of at most {MAX_QUERY_CHARS} characters")
    return q.strip()


class HttpReceiver(FirstPartyReceiver):
    """One GET per invoke, through a client that neither retries nor follows redirects."""

    name = "http.base"
    destination = PUBLIC_WEB
    dedup: ReceiverDedup = NO_DEDUP
    max_retries = 0
    min_interval = 0.0  # seconds between this receiver's requests
    fee_provider = ""

    def __init__(
        self,
        *,
        prices: PriceTable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        _test_transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.prices = prices or load_prices()
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self._client = httpx2.Client(
            transport=_test_transport or httpx2.HTTPTransport(retries=0),
            timeout=httpx2.Timeout(60.0, connect=10.0),
            follow_redirects=False,
            headers={"user-agent": USER_AGENT},
        )
        self._sent = _common.harden(self._client)
        _common.quiet_sdk_loggers()

    # subclasses: (fee item, url, headers) for a parsed request; a POST receiver also sets ``self.body_for``
    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        raise NotImplementedError

    def body_for(self, obj: dict[str, Any]) -> bytes | None:
        """The POST body for a request, or None for a GET."""
        return None

    def price(self, request: bytes) -> int:
        item, _url, _headers = self.build(request_object(request))
        return self.prices.fee(self.fee_provider, item)

    def _pace(self) -> None:
        if self._last is not None and self.min_interval > 0:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    def _get(self, url: str, headers: dict[str, str], body: bytes | None = None) -> httpx2.Response:
        method = "GET" if body is None else "POST"
        with self._client.stream(method, url, headers=headers, content=body) as resp:
            chunks: list[bytes] = []
            size = 0
            for chunk in resp.iter_bytes():
                size += len(chunk)
                if size > MAX_BODY_BYTES:
                    return httpx2.Response(413, headers={"x-agentigence-truncated": "1"}, request=resp.request)
                chunks.append(chunk)
            return httpx2.Response(
                resp.status_code, headers=resp.headers, content=b"".join(chunks), request=resp.request
            )

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            item, url, headers = self.build(obj)
            body = self.body_for(obj)
            cost = self.prices.fee(self.fee_provider, item)
        except (ValueError, UnpricedModel) as exc:
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        _common.quiet_sdk_loggers()
        self._pace()
        self._sent.hops = 0
        try:
            http = self._get(url, headers, body)
        except Exception as exc:
            raise _common.classify(self.name, exc, self._sent.hops) from None
        usage: dict[str, Any] = {
            "price_table_digest": self.prices.digest,
            "fee_item": item,
            "content_type": http.headers.get("content-type"),
            "bytes": len(http.content),
        }
        if http.headers.get("x-agentigence-truncated"):
            usage["flags"] = ["body_exceeded_cap"]
        return Response(
            status=http.status_code,
            body=http.content,
            cost_usd_micros=cost,
            request_id=http.headers.get("x-request-id"),
            usage=usage,
            model=None,
        )


class FetchReceiver(HttpReceiver):
    """``read_source``: GET one public URL. Redirects are followed here, hop by hop, each hop checked."""

    name = "http.fetch"
    fee_provider = "public_web"

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        url = obj.get("url")
        if not isinstance(url, str) or set(obj) - {"url"}:
            raise Refused('request must be {"url": "<http(s) URL>"}')
        return "fetch", _check_public_url(url), {}

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            _item, url, _h = self.build(obj)
        except ValueError as exc:
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        _common.quiet_sdk_loggers()
        self._pace()
        self._sent.hops = 0
        chain: list[dict[str, Any]] = []
        try:
            http = self._get(url, {})
            while 300 <= http.status_code < 400 and "location" in http.headers:
                if len(chain) >= MAX_REDIRECTS:
                    break
                nxt = urljoin(url, http.headers["location"])
                chain.append({"from": url, "status": http.status_code})
                try:
                    url = _check_public_url(nxt)
                except Refused:
                    chain.append({"refused": "redirect target is not a public http(s) URL"})
                    break
                http = self._get(url, {})
        except Exception as exc:
            raise _common.classify(self.name, exc, self._sent.hops) from None
        usage: dict[str, Any] = {
            "price_table_digest": self.prices.digest,
            "fee_item": "fetch",
            "final_url": url,
            "redirects": chain,
            "content_type": http.headers.get("content-type"),
            "bytes": len(http.content),
        }
        if http.headers.get("x-agentigence-truncated"):
            usage["flags"] = ["body_exceeded_cap"]
        return Response(status=http.status_code, body=http.content, cost_usd_micros=0, usage=usage)


class OpenAlexWorks(HttpReceiver):
    name = "openalex.works"
    fee_provider = "openalex"
    min_interval = 0.1
    base = "https://api.openalex.org"

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        item, url = self._target(obj)
        key = os.environ.get("OPENALEX_API_KEY")  # OpenAlex takes the key as the api_key query parameter
        if key:
            url += ("&" if "?" in url else "?") + f"api_key={quote(key, safe='')}"
        return item, url, {}

    def _target(self, obj: dict[str, Any]) -> tuple[str, str]:
        if "doi" in obj:
            return "singleton", f"{self.base}/works/doi:{quote(str(obj['doi']), safe='/.:')}"
        n = _limit(obj, 25, 200)
        if "filter" in obj:
            f = obj["filter"]
            if not isinstance(f, str) or not f:
                raise Refused("filter must be a non-empty string")
            return "list", f"{self.base}/works?filter={quote(f, safe=':,|')}&per-page={n}"
        return "search", f"{self.base}/works?search={quote(_query(obj))}&per-page={n}"


class CrossrefWorks(HttpReceiver):
    name = "crossref.works"
    fee_provider = "crossref"
    base = "https://api.crossref.org"

    @property
    def min_interval(self) -> float:  # type: ignore[override]
        return 0.34 if os.environ.get("IH_CROSSREF_MAILTO") else 1.0  # polite pool 3/s lists, public pool 1/s

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        mailto = os.environ.get("IH_CROSSREF_MAILTO")
        suffix = f"mailto={quote(mailto)}" if mailto else ""
        if "doi" in obj:
            url = f"{self.base}/works/{quote(str(obj['doi']), safe='/.:')}"
            return "singleton", url + (f"?{suffix}" if suffix else ""), {}
        n = _limit(obj, 20, 100)
        url = f"{self.base}/works?query={quote(_query(obj))}&rows={n}"
        return "list", url + (f"&{suffix}" if suffix else ""), {}


class ArxivQuery(HttpReceiver):
    name = "arxiv.query"
    fee_provider = "arxiv"
    min_interval = 3.0  # arXiv API terms: one request every three seconds
    base = "https://export.arxiv.org/api/query"

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        if "id_list" in obj:
            ids = obj["id_list"]
            if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids):
                raise Refused("id_list must be a non-empty list of arXiv ids")
            return "query", f"{self.base}?id_list={quote(','.join(ids), safe=',')}&max_results={len(ids)}", {}
        n = _limit(obj, 20, 100)
        return "query", f"{self.base}?search_query={quote('all:' + _query(obj))}&max_results={n}", {}


class BraveWebSearch(HttpReceiver):
    name = "brave.web_search"
    fee_provider = "brave"
    min_interval = 0.1
    base = "https://api.search.brave.com/res/v1/web/search"

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        n = _limit(obj, 10, 20)
        key = os.environ.get("BRAVE_SEARCH_API_KEY")
        if not key:
            raise Refused("BRAVE_SEARCH_API_KEY is not set")
        return "web_search", f"{self.base}?q={quote(_query(obj))}&count={n}", {"x-subscription-token": key}


class TavilySearch(HttpReceiver):
    """Owner's choice of web search (2026-12-07). One POST to /search at a stated depth.

    Price is per request from the price table: credits by depth times the pay-as-you-go credit price. Answers
    (an LLM summary) and auto parameters (which can change the depth, and so the price) are refused. Result text,
    including ``raw_content``, is search output, never a source: a source needs a ``read_source`` fetch (I3).
    """

    name = "tavily.search"
    fee_provider = "tavily"
    min_interval = 0.1
    base = "https://api.tavily.com/search"
    ALLOWED = frozenset({"query", "limit", "search_depth", "topic", "time_range", "include_raw_content"})

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        extra = set(obj) - self.ALLOWED
        if extra:
            raise Refused(f"unsupported fields: {sorted(extra)}")
        _query(obj)
        _limit(obj, 10, 20)
        depth = obj.get("search_depth", "basic")
        if depth not in ("basic", "advanced"):
            raise Refused("search_depth must be basic or advanced")
        if obj.get("topic", "general") not in ("general", "news", "finance"):
            raise Refused("topic must be general, news or finance")
        if "time_range" in obj and obj["time_range"] not in ("day", "week", "month", "year"):
            raise Refused("time_range must be day, week, month or year")
        if obj.get("include_raw_content", False) not in (False, "text"):
            raise Refused('include_raw_content must be false or "text"')
        key = os.environ.get("TAVILY_API_KEY")
        if not key:
            raise Refused("TAVILY_API_KEY is not set")
        return f"search_{depth}", self.base, {"authorization": f"Bearer {key}", "content-type": "application/json"}

    def body_for(self, obj: dict[str, Any]) -> bytes | None:
        body: dict[str, Any] = {
            "query": _query(obj),
            "max_results": _limit(obj, 10, 20),
            "search_depth": obj.get("search_depth", "basic"),
            "include_answer": False,
            "auto_parameters": False,
        }
        for k in ("topic", "time_range", "include_raw_content"):
            if k in obj:
                body[k] = obj[k]
        return json.dumps(body, sort_keys=True).encode()


SEARCH_RECEIVERS: tuple[type[HttpReceiver], ...] = (
    OpenAlexWorks,
    CrossrefWorks,
    ArxivQuery,
    TavilySearch,
    BraveWebSearch,
)
