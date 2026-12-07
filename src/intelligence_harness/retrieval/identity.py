"""Canonical source identity (ADR-028 §2, T-DR-7).

One identity per work, so that two lanes retrieving the same paper through different URLs or identifiers
collapse to one source record:

- ``doi:<lowercased DOI>`` from ``doi:``, ``https://doi.org/...``, ``dx.doi.org`` or a bare ``10.x/...``;
- ``arxiv:<id>`` without the version, from ``arXiv:``, arxiv.org ``/abs/`` or ``/pdf/`` URLs, or the arXiv DOI;
- ``url:<normalized URL>`` for anything else that is a URL;
- ``sha256:<hex>`` when only the content digest is known.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

DOI = re.compile(r"^10\.\d{4,9}/\S+$")
ARXIV_NEW = re.compile(r"^(\d{2}(?:0[1-9]|1[0-2])\.\d{4,5})(v\d+)?$")  # YYMM.NNNNN: the month must be real
ARXIV_OLD = re.compile(r"^([a-z\-]+(?:\.[a-z]{2})?/\d{7})(v\d+)?$", re.IGNORECASE)
ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(.+)$", re.IGNORECASE)
TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_eid|mc_cid)$", re.IGNORECASE)


def _arxiv(raw: str) -> tuple[str, str | None] | None:
    raw = raw.strip()
    if raw.lower().endswith(".pdf"):
        raw = raw[:-4]
    m = ARXIV_NEW.match(raw)
    if m:
        return m.group(1), m.group(2)
    m = ARXIV_OLD.match(raw)
    if m:
        archive, _, number = m.group(1).partition("/")
        head, dot, sub = archive.partition(".")
        return f"{head.lower()}{dot}{sub.upper()}/{number}", m.group(2)
    return None


def _doi(raw: str) -> str | None:
    value = unquote(raw.strip())
    if DOI.match(value):
        return value.lower().rstrip(".")
    return None


def arxiv_version(identifier: str) -> str | None:
    """The version suffix (``v2``) of an arXiv identifier or URL, if it has one: it is the edition."""
    ident = identifier.strip()
    low = ident.lower()
    if low.startswith("arxiv:"):
        ident = ident[6:]
    elif low.startswith(("http://", "https://")):
        m = re.match(r"^https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf)/(.+)$", ident, re.IGNORECASE)
        if not m:
            return None
        ident = m.group(1)
    found = _arxiv(ident)
    return found[1] if found else None


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not an http(s) URL: {url!r}")
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    netloc = host if port in (None, 80, 443) else f"{host}:{port}"
    path = _dot_segments(quote(unquote(parts.path or "/"), safe=PATH_SAFE)) or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query = urlencode(
        sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k))
    )
    return urlunsplit(("https", netloc, path, query, ""))


PATH_SAFE = "/:@!$&'()*+,;=-._~"


def _dot_segments(path: str) -> str:
    """RFC 3986 §5.2.4 remove_dot_segments, for absolute paths."""
    out: list[str] = []
    for seg in path.split("/")[1:]:
        if seg == "..":
            if out:
                out.pop()
        elif seg != ".":
            out.append(seg)
    trailing = path.endswith(("/.", "/..")) and out and out[-1] != ""
    return "/" + "/".join(out) + ("/" if trailing else "")


def canonical_id(identifier: str | None, *, content_digest: str | None = None) -> str:
    """The canonical identity of a work. Raises ValueError when nothing identifies it."""
    if identifier:
        ident = identifier.strip()
        low = ident.lower()
        if low.startswith("doi:"):
            doi = _doi(ident[4:])
            if doi:
                return _from_doi(doi)
        if low.startswith("arxiv:"):
            found = _arxiv(ident[6:])
            if found:
                return f"arxiv:{found[0]}"
        doi = _doi(ident)
        if doi:
            return _from_doi(doi)
        found = _arxiv(ident)
        if found:
            return f"arxiv:{found[0]}"
        if low.startswith(("http://", "https://")):
            parts = urlsplit(ident)
            host = (parts.hostname or "").lower()
            if host in ("doi.org", "dx.doi.org", "www.doi.org"):
                doi = _doi(parts.path.lstrip("/"))
                if doi:
                    return _from_doi(doi)
            if host in ("arxiv.org", "www.arxiv.org", "export.arxiv.org"):
                m = re.match(r"^/(?:abs|pdf)/(.+)$", parts.path)
                if m:
                    found = _arxiv(m.group(1))
                    if found:
                        return f"arxiv:{found[0]}"
            return "url:" + normalize_url(ident)
    if content_digest:
        return content_digest if content_digest.startswith("sha256:") else f"sha256:{content_digest}"
    raise ValueError("no identifier and no content digest")


def _from_doi(doi: str) -> str:
    m = ARXIV_DOI.match(doi)
    if m:
        found = _arxiv(m.group(1))
        if found:
            return f"arxiv:{found[0]}"
    return f"doi:{doi}"
