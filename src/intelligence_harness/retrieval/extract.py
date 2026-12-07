"""Pinned text extraction (ADR-028 §3).

``extract(data, media_type)`` turns stored source bytes into UTF-8 text, deterministically. The extractor's digest
(:func:`extractor_digest`) covers its manifest, this module's bytes and the versions of the libraries it calls, so
a library upgrade changes the digest of every locator that depends on it.

- ``text/plain``, ``text/markdown``: decoded (declared charset, else UTF-8 with replacement).
- ``text/html``, ``application/xhtml+xml``: a standard-library parser. ``script``, ``style``, ``noscript``,
  ``template`` and ``head`` content are dropped except the title; block elements end a line.
- ``application/pdf``: pypdf, page text in page order, pages separated by a form feed.

Every output has ``\\r\\n`` and ``\\r`` turned into ``\\n``, trailing spaces removed from each line, runs of
blank lines folded to one, and a single final newline.
"""

from __future__ import annotations

import codecs
import io
import json
import platform
import re
from html.parser import HTMLParser
from importlib import resources
from importlib.metadata import version

from intelligence_harness.checks import package_digest

EXTRACTOR_ID = "agentigence/extract-text"
LIBRARIES = ("pypdf",)

BLOCK = frozenset(
    {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section", "article"}
    | {"header", "footer", "pre", "blockquote", "dd", "dt", "dl", "figure", "figcaption", "main", "nav", "aside"}
    | {"hr", "td", "th", "title"}
)
SKIP = frozenset({"script", "style", "noscript", "template", "svg"})


UNSAFE_CODECS = frozenset({"unicode-escape", "raw-unicode-escape", "punycode", "idna", "utf-7"})


class UnsupportedMedia(ValueError):
    pass


class ExtractionFailed(ValueError):
    """The bytes could not be turned into text (a malformed PDF, for instance)."""


def manifest() -> dict[str, object]:
    root = resources.files("intelligence_harness.packages")
    data: dict[str, object] = json.loads(root.joinpath("extract-text", "agentigence.json").read_text(encoding="utf-8"))
    return data


def extractor_digest() -> str:
    """Manifest + module bytes (as for checkers) + library versions."""
    from intelligence_harness.core.canonical import digest

    libraries = {lib: version(lib) for lib in LIBRARIES}
    # html.parser and the codecs are stdlib: their behaviour can change between Python patch releases (review m9).
    libraries["python"] = platform.python_version()
    return digest({"package": package_digest(manifest()), "libraries": libraries})


def _charset(media_type: str) -> str | None:
    m = re.search(r"charset=([\w\-]+)", media_type, re.IGNORECASE)
    return m.group(1).lower() if m else None


def _decode(data: bytes, media_type: str) -> str:
    """Decode with the declared charset when it names a real text encoding, else UTF-8 (review: a server must not
    choose ``unicode_escape`` or ``punycode``)."""
    cs = _charset(media_type) or "utf-8"
    try:
        info = codecs.lookup(cs)
        ok = info._is_text_encoding and info.name not in UNSAFE_CODECS
    except LookupError:
        ok = False
    return data.decode(cs if ok else "utf-8", errors="replace")


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.in_head = 0
        self.in_title = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP:
            self.skip += 1
        elif tag == "head":
            self.in_head += 1
        elif tag == "title":
            self.in_title += 1
        if tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP and self.skip:
            self.skip -= 1
        elif tag == "head" and self.in_head:
            self.in_head -= 1
        elif tag == "title" and self.in_title:
            self.in_title -= 1
        if tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip or (self.in_head and not self.in_title):
            return
        self.parts.append(re.sub(r"\s+", " ", data))


def _normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip().lstrip(" ") if "\f" not in ln else ln.strip(" ") for ln in text.split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")
    return out + "\n" if out else ""


def extract(data: bytes, media_type: str) -> bytes:
    try:
        return _extract(data, media_type)
    except UnsupportedMedia:
        raise
    except Exception as exc:  # pypdf raises many types on malformed input; none may escape as a non-ValueError
        raise ExtractionFailed(f"{type(exc).__name__} while extracting {media_type}") from None


def _extract(data: bytes, media_type: str) -> bytes:
    mt = media_type.split(";")[0].strip().lower()
    if mt in ("text/plain", "text/markdown", "text/x-markdown"):
        text = _decode(data, media_type)
    elif mt in ("text/html", "application/xhtml+xml"):
        parser = _Text()
        parser.feed(_decode(data, media_type))
        parser.close()
        text = "".join(parser.parts)
    elif mt == "application/pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\f\n".join((page.extract_text() or "") for page in reader.pages)
    else:
        raise UnsupportedMedia(f"no extractor for media type {mt!r}")
    return _normalise(text).encode("utf-8")
