"""Parse stored search responses into result rows (ADR-028 §1, §4). Parsing never makes a source."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

from .identity import canonical_id

ATOM = "{http://www.w3.org/2005/Atom}"


@dataclass(frozen=True)
class Result:
    title: str
    url: str | None
    identifier: str
    canonical_id: str

    def to_json(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _row(title: Any, url: str | None, identifier: str | None) -> Result | None:
    ident = identifier or url
    if not ident:
        return None
    try:
        cid = canonical_id(ident)
    except ValueError:
        return None
    return Result(title=str(title or "").strip(), url=url, identifier=ident, canonical_id=cid)


def openalex(body: bytes) -> tuple[list[Result], str | None]:
    data = json.loads(body)
    works = data.get("results") if "results" in data else [data]
    out = []
    for w in works or []:
        loc = w.get("primary_location") or {}
        url = loc.get("landing_page_url") or w.get("id")
        r = _row(w.get("display_name") or w.get("title"), url, w.get("doi") or w.get("id"))
        if r:
            out.append(r)
    return out, None


def crossref(body: bytes) -> tuple[list[Result], str | None]:
    msg = json.loads(body).get("message") or {}
    items = msg.get("items") if "items" in msg else [msg]
    out = []
    for it in items or []:
        titles = it.get("title") or [""]
        doi = it.get("DOI")
        r = _row(titles[0] if titles else "", it.get("URL"), f"doi:{doi}" if doi else None)
        if r:
            out.append(r)
    return out, None


def arxiv(body: bytes) -> tuple[list[Result], str | None]:
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("arXiv feed carries a DTD or entity; refused")
    root = ET.fromstring(body)  # noqa: S314 - DTDs refused above
    out = []
    for entry in root.findall(f"{ATOM}entry"):
        ident = (entry.findtext(f"{ATOM}id") or "").strip()
        r = _row(entry.findtext(f"{ATOM}title"), ident or None, ident or None)
        if r:
            out.append(r)
    return out, (root.findtext(f"{ATOM}updated") or None)


def brave(body: bytes) -> tuple[list[Result], str | None]:
    results = (json.loads(body).get("web") or {}).get("results") or []
    out = [r for r in (_row(x.get("title"), x.get("url"), x.get("url")) for x in results) if r]
    return out, None


def tavily(body: bytes) -> tuple[list[Result], str | None]:
    results = json.loads(body).get("results") or []
    out = [r for r in (_row(x.get("title"), x.get("url"), x.get("url")) for x in results) if r]
    return out, None


PARSERS = {
    "tavily.search": tavily,
    "openalex.works": openalex,
    "crossref.works": crossref,
    "arxiv.query": arxiv,
    "brave.web_search": brave,
}


def parse(receiver: str, body: bytes) -> tuple[list[Result], str | None]:
    """(results in provider order, corpus version if the provider reports one)."""
    return PARSERS[receiver](body)
