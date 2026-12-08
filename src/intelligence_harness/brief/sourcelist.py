"""``source-list.v1``: the brief's ``sources`` input (docs/07 §1).

Local files travel inside the list, base64-encoded, so the input digest pins their bytes and a replay needs
nothing else. A URL or DOI is fetched by ``snapshot_sources`` through the broker::

    {"format": "source-list.v1",
     "sources": [{"key": "S1", "title": "...", "file": {"name": "a.txt", "media_type": "text/plain",
                                                       "content_b64": "..."}},
                 {"key": "S2", "title": "...", "url": "https://..."},
                 {"key": "S3", "title": "...", "doi": "10.1000/xyz", "edition": "2024"}]}

Optional per entry: ``kind`` (default ``document``), ``quality`` (default ``unknown``), ``source_family``
(default ``cited``), ``edition``, ``requested_edition``.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FORMAT = "source-list.v1"
KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")
_OPTIONAL = ("kind", "quality", "source_family", "edition", "requested_edition")
MAX_FILE_BYTES = 25 * 1024 * 1024


RETENTIONS = frozenset({"keep", "never_export"})  # ADR-030 §3


class SourceListError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    key: str
    title: str
    kind: str
    quality: str
    source_family: str
    edition: str | None
    requested_edition: str | None
    url: str | None = None
    file_name: str | None = None
    media_type: str | None = None
    data: bytes | None = None
    retention: str = "keep"  # "never_export": the bytes, and anything derived from them, never leave in a bundle

    @property
    def identifier(self) -> str:
        if self.url is not None:
            return self.url
        return f"file:{self.file_name}"

    def meta(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "kind": self.kind,
            "title": self.title,
            "identifier": self.identifier,
            "source_family": self.source_family,
            "quality": self.quality,
        }
        if self.edition is not None:
            out["edition"] = self.edition
        if self.requested_edition is not None:
            out["requested_edition"] = self.requested_edition
        return out


def parse(data: bytes) -> list[Entry]:
    try:
        doc = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SourceListError(f"source list is not JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("sources"), list):
        raise SourceListError(f"not a {FORMAT} document")
    out: list[Entry] = []
    seen: set[str] = set()
    for i, raw in enumerate(doc["sources"]):
        where = f"sources[{i}]"
        if not isinstance(raw, dict):
            raise SourceListError(f"{where} is not an object")
        allowed = {"key", "title", "file", "url", "doi", "retention", *_OPTIONAL}
        if set(raw) - allowed:
            raise SourceListError(f"{where}: unknown fields {sorted(set(raw) - allowed)}")
        key = raw.get("key")
        if not isinstance(key, str) or not KEY.match(key) or key in seen:
            raise SourceListError(f"{where}: key must be unique and match {KEY.pattern}")
        seen.add(key)
        title = raw.get("title")
        if not isinstance(title, str) or not title.strip():
            raise SourceListError(f"{where}: title is required")
        located = [k for k in ("file", "url", "doi") if k in raw]
        if len(located) != 1:
            raise SourceListError(f"{where}: exactly one of file, url, doi")
        retention = raw.get("retention", "keep")
        if retention not in RETENTIONS:
            raise SourceListError(f"{where}: retention must be one of {sorted(RETENTIONS)}")
        opts = {k: raw.get(k) for k in _OPTIONAL}
        for k, v in opts.items():
            if v is not None and not isinstance(v, str):
                raise SourceListError(f"{where}: {k} must be a string")
        common: dict[str, Any] = {
            "key": key,
            "title": title.strip(),
            "kind": opts["kind"] or "document",
            "quality": opts["quality"] or "unknown",
            "source_family": opts["source_family"] or "cited",
            "edition": opts["edition"],
            "requested_edition": opts["requested_edition"],
            "retention": retention,
        }
        if "file" in raw:
            f = raw["file"]
            if not isinstance(f, dict) or set(f) != {"name", "media_type", "content_b64"}:
                raise SourceListError(f"{where}.file needs exactly name, media_type, content_b64")
            try:
                blob = base64.b64decode(str(f["content_b64"]), validate=True)
            except (binascii.Error, ValueError) as exc:
                raise SourceListError(f"{where}.file.content_b64 is not base64") from exc
            if len(blob) > MAX_FILE_BYTES:
                raise SourceListError(f"{where}.file is larger than {MAX_FILE_BYTES} bytes")
            name = str(f["name"])
            if "/" in name or "\\" in name or not name.strip():
                raise SourceListError(f"{where}.file.name must be a bare file name")
            out.append(Entry(**common, file_name=name, media_type=str(f["media_type"]), data=blob))
        elif "url" in raw:
            url = str(raw["url"])
            if not url.startswith(("http://", "https://")):
                raise SourceListError(f"{where}.url must be http or https")
            out.append(Entry(**common, url=url))
        else:
            doi = str(raw["doi"]).strip()
            if not re.match(r"^10\.\d{4,9}/\S+$", doi):
                raise SourceListError(f"{where}.doi is not a DOI")
            out.append(Entry(**common, url=f"https://doi.org/{doi}"))
    if not out:
        raise SourceListError("the source list is empty")
    editions: dict[str, tuple[str, str | None]] = {}
    for e in out:  # one document cannot be two editions (the ledger registers it once, review M3)
        ident = e.url or ("sha256:" + hashlib.sha256(e.data or b"").hexdigest())
        if ident in editions and editions[ident][1] != e.edition:
            raise SourceListError(
                f"{editions[ident][0]} and {e.key} are the same document with different editions"
                f" ({editions[ident][1]!r}, {e.edition!r})"
            )
        editions.setdefault(ident, (e.key, e.edition))
    return out


def build(entries: list[dict[str, Any]], base: Path) -> bytes:
    """Make a source list from a spec whose ``path`` entries name local files (``ih run``).

    A path must be relative and stay inside ``base`` (the spec's folder), so a spec cannot pull in an arbitrary
    file from the machine and send it to a model (review minor 14)."""
    sources: list[dict[str, Any]] = []
    root = base.resolve()
    for e in entries:
        e = dict(e)
        path = e.pop("path", None)
        if path is not None:
            if Path(str(path)).is_absolute():
                raise SourceListError(f"source path {path!r} must be relative to the sources file")
            p = (base / str(path)).resolve()
            if not p.is_relative_to(root):
                raise SourceListError(f"source path {path!r} leaves the folder of the sources file")
            media = e.pop("media_type", None) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            e["file"] = {
                "name": p.name,
                "media_type": media,
                "content_b64": base64.b64encode(p.read_bytes()).decode("ascii"),
            }
        sources.append(e)
    data = json.dumps({"format": FORMAT, "sources": sources}, indent=1, sort_keys=True).encode("utf-8")
    parse(data)
    return data
