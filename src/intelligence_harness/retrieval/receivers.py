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

import contextlib
import ipaddress
import json
import os
import re
import socket
import threading
import time
from collections.abc import Callable
from typing import Any, ClassVar
from urllib.parse import quote, urljoin, urlsplit

import httpx2

from intelligence_harness.providers import _common
from intelligence_harness.providers._common import request_object
from intelligence_harness.providers.base import NO_DEDUP, FirstPartyReceiver, NotSent, ReceiverDedup, Response
from intelligence_harness.providers.pricing import PriceTable, UnpricedModel, load_prices

from .identity import _doi

PUBLIC_WEB = "public_web"
MAX_BODY_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_QUERY_CHARS = 1_000
DECODED_HEADERS = frozenset({"content-encoding", "content-length", "transfer-encoding"})
USER_AGENT = "agentigence/0.1 (+https://github.com/aquatichan/agentigence)"


class Refused(ValueError):
    """The request is not allowed (bad URL, private address, malformed). Nothing is sent."""


NAT64 = ipaddress.ip_network("64:ff9b::/96")
NUMERIC_LABEL = re.compile(r"^(0x[0-9a-f]*|[0-9]+)$", re.IGNORECASE)
Resolver = Callable[[str], list[str]]


def _system_resolve(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise Refused(f"host does not resolve: {type(exc).__name__}") from None
    return [str(info[4][0]) for info in infos]


def _embedded_v4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """The IPv4 address an IPv6 address carries (mapped, 6to4, NAT64, IPv4-compatible), if any."""
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip in NAT64 or int(ip) >> 32 == 0:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def _is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        v4 = _embedded_v4(ip)
        if v4 is not None:
            return v4.is_global
    return ip.is_global


def _check_public_url(url: str, resolve: Resolver = _system_resolve) -> str:
    """Refuse anything but a public http(s) URL. Every address the host resolves to must be global.

    Numeric host forms (``2130706433``, ``0x7f000001``, ``127.1``) are refused outright, and literal or resolved
    IPv6 addresses that carry an IPv4 address are judged by it (review B1). DNS rebinding between this check and
    the connection remains a v0.1 gap (ADR-028 §1).
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Refused("only http(s) URLs with a host can be fetched")
    if parts.username is not None or parts.password is not None:
        raise Refused("URLs with user information are refused")
    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".localdomain")):
        raise Refused("local host names are refused")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is None and NUMERIC_LABEL.match(host.rsplit(".", 1)[-1]):  # inet_aton forms; no real TLD is numeric
        raise Refused("numeric host forms other than a dotted quad are refused")
    addrs = [host] if literal is not None else resolve(host)
    if not addrs or not all(_is_public(a) for a in addrs):
        raise Refused("private, loopback, link-local and reserved addresses are refused")
    return url


def _strip_userinfo(url: str) -> str:
    parts = urlsplit(url)
    netloc = parts.netloc.rpartition("@")[2]
    return parts._replace(netloc=netloc).geturl()


def _limit(obj: dict[str, Any], default: int, maximum: int) -> int:
    n = obj.get("limit", default)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= maximum:
        raise Refused(f"limit must be an integer in 1..{maximum}")
    return n


def _only(obj: dict[str, Any], *shapes: frozenset[str]) -> None:
    """The request's keys must fit one of the allowed shapes, so a receipt always states what was sent (review m5)."""
    keys = set(obj)
    if not any(keys <= shape for shape in shapes):
        raise Refused(f"unsupported request fields: {sorted(keys)}")


def _doi_path(value: Any) -> str:
    """A DOI for a URL path: must be a DOI, with no dot segments, quoted except for ``/`` (review M1)."""
    doi = _doi(str(value)) if isinstance(value, str) else None
    if doi is None or any(seg in (".", "..") for seg in doi.split("/")):
        raise Refused("doi must be a DOI (10.<registrant>/<suffix>) without dot segments")
    return quote(doi, safe="/")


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
    min_interval = 0.0  # seconds between this receiver's requests, shared by every instance of the class
    fee_provider = ""
    effects: frozenset[str] = frozenset({"public_search"})  # the broker refuses any other grant effect (review M2)
    # A GET with no side effects: a 5xx from it, when it is free, is a definite answer (ADR-029 §11).
    side_effect_free = False
    deadline_seconds = 60.0  # total wall time per invoke, across redirects and the body read (ADR-029 §11)
    _pacing: ClassVar[dict[str, float]] = {}
    _pacing_lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        *,
        prices: PriceTable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        resolve: Resolver = _system_resolve,
        _test_transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.prices = prices or load_prices()
        self._sleep, self._clock, self._resolve = sleep, clock, resolve
        self._client = httpx2.Client(
            transport=_test_transport or httpx2.HTTPTransport(retries=0),
            timeout=httpx2.Timeout(60.0, connect=10.0),
            follow_redirects=False,
            headers={"user-agent": USER_AGENT},
        )
        self._sent = _common.harden(self._client)
        _common.quiet_sdk_loggers()

    def close(self) -> None:
        """Close the HTTP client and its pooled connections."""
        self._client.close()

    def __enter__(self) -> HttpReceiver:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def __del__(self) -> None:
        client = getattr(self, "_client", None)
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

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
        """Keep the provider's interval across every instance of this receiver class in the process."""
        with self._pacing_lock:
            last = self._pacing.get(self.name)
            if last is not None and self.min_interval > 0:
                wait = self.min_interval - (self._clock() - last)
                if wait > 0:
                    self._sleep(wait)
            self._pacing[self.name] = self._clock()

    def _start_deadline(self) -> None:
        # Per thread, like the hop count: two concurrent invokes on one receiver keep their own deadlines (minor 11).
        # The deadline is checked between body chunks; a single stalled read is bounded by the client's read timeout.
        self._sent.deadline = self._clock() + self.deadline_seconds

    def _check_deadline(self) -> None:
        deadline = getattr(self._sent, "deadline", None)
        if deadline is not None and self._clock() > deadline:
            raise httpx2.ReadTimeout(f"{self.name}: total deadline of {self.deadline_seconds:.0f}s passed")

    def _get(self, url: str, headers: dict[str, str], body: bytes | None = None) -> httpx2.Response:
        method = "GET" if body is None else "POST"
        self._check_deadline()
        with self._client.stream(method, url, headers=headers, content=body) as resp:
            chunks: list[bytes] = []
            size = 0
            for chunk in resp.iter_bytes():
                self._check_deadline()
                size += len(chunk)
                if size > MAX_BODY_BYTES:
                    return httpx2.Response(413, headers={"x-agentigence-truncated": "1"}, request=resp.request)
                chunks.append(chunk)
            # iter_bytes already undid any content-encoding; the rebuilt response must not try again (live gzip bug)
            kept = [(k, v) for k, v in resp.headers.items() if k.lower() not in DECODED_HEADERS]
            return httpx2.Response(resp.status_code, headers=kept, content=b"".join(chunks), request=resp.request)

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
        self._start_deadline()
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
    effects = frozenset({"read_source"})
    side_effect_free = True

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        url = obj.get("url")
        if not isinstance(url, str) or set(obj) - {"url"}:
            raise Refused('request must be {"url": "<http(s) URL>"}')
        return "fetch", _check_public_url(url, self._resolve), {}

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            _item, url, _h = self.build(obj)
        except ValueError as exc:
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        _common.quiet_sdk_loggers()
        self._pace()
        self._sent.hops = 0
        self._start_deadline()
        chain: list[dict[str, Any]] = []
        try:
            http = self._get(url, {})
            while 300 <= http.status_code < 400 and "location" in http.headers:
                if len(chain) >= MAX_REDIRECTS:
                    break
                nxt = urljoin(url, http.headers["location"])
                chain.append({"from": _strip_userinfo(url), "status": http.status_code})
                try:
                    url = _check_public_url(nxt, self._resolve)
                except Refused:
                    chain.append({"refused": "redirect target is not a public http(s) URL"})
                    break
                http = self._get(url, {})
        except Exception as exc:
            raise _common.classify(self.name, exc, self._sent.hops) from None
        usage: dict[str, Any] = {
            "price_table_digest": self.prices.digest,
            "fee_item": "fetch",
            "final_url": _strip_userinfo(url),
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
        _only(obj, frozenset({"doi"}), frozenset({"filter", "limit"}), frozenset({"query", "limit"}))
        if "doi" in obj:
            return "singleton", f"{self.base}/works/doi:{_doi_path(obj['doi'])}"
        n = _limit(obj, 25, 200)
        if "filter" in obj:
            f = obj["filter"]
            if not isinstance(f, str) or not f:
                raise Refused("filter must be a non-empty string")
            return "list", f"{self.base}/works?filter={quote(f, safe=':,|')}&per-page={n}"
        return "search", f"{self.base}/works?search={quote(_query(obj))}&per-page={n}"


class CrossrefWorks(HttpReceiver):
    name = "crossref.works"
    side_effect_free = True
    fee_provider = "crossref"
    base = "https://api.crossref.org"

    @property
    def min_interval(self) -> float:  # type: ignore[override]
        return 0.34 if os.environ.get("IH_CROSSREF_MAILTO") else 1.0  # polite pool 3/s lists, public pool 1/s

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        mailto = os.environ.get("IH_CROSSREF_MAILTO")
        suffix = f"mailto={quote(mailto)}" if mailto else ""
        _only(obj, frozenset({"doi"}), frozenset({"query", "limit"}))
        if "doi" in obj:
            url = f"{self.base}/works/{_doi_path(obj['doi'])}"
            return "singleton", url + (f"?{suffix}" if suffix else ""), {}
        n = _limit(obj, 20, 100)
        url = f"{self.base}/works?query={quote(_query(obj))}&rows={n}"
        return "list", url + (f"&{suffix}" if suffix else ""), {}


class ArxivQuery(HttpReceiver):
    name = "arxiv.query"
    side_effect_free = True
    fee_provider = "arxiv"
    min_interval = 3.0  # arXiv API terms: one request every three seconds
    base = "https://export.arxiv.org/api/query"

    def build(self, obj: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        _only(obj, frozenset({"id_list"}), frozenset({"query", "limit"}))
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
        _only(obj, frozenset({"query", "limit"}))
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
        raw = obj.get("include_raw_content", False)
        if not (raw is False or raw == "text"):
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
