"""Text helpers for the brief: find a model's quote in pinned bytes, cut context, wrap data (ADR-029 §3, §5).

The model quotes; the host locates. A quote is looked for exactly, then with every whitespace run collapsed to
one space. The locator always covers bytes that exist in the snapshot, so its ``quote_digest`` is the digest of
those bytes, never of the model's text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DATA_OPEN = "<<data>>"
DATA_CLOSE = "<</data>>"
# Whitespace in UTF-8 bytes: ASCII \s, NBSP, the U+2000..U+200A spaces, narrow NBSP, ideographic space.
_SPACE = rb"(?:\s|\xc2\xa0|\xe2\x80[\x80-\x8a\xaf]|\xe3\x80\x80)+"
_DELIM = re.compile(r"<<\s*(/?)\s*data\s*>>", re.IGNORECASE)


@dataclass(frozen=True)
class Span:
    start: int
    end: int


class AmbiguousQuote(ValueError):
    """The quote occurs more than once in the pinned bytes, so it does not say which passage is meant."""


def find_quote(data: bytes, quote: str) -> Span | None:
    """The one span of ``data`` that matches ``quote`` exactly or up to whitespace (Unicode spaces included).

    None if absent, empty or shorter than 8 bytes. Raises ``AmbiguousQuote`` when it matches in more than one place:
    binding to the first occurrence could cite a different edition or row than the model read (review minor 1).
    """
    needle = quote.strip().encode("utf-8")
    if len(needle) < 8:  # a very short quote locates nothing in particular
        return None
    at = data.find(needle)
    if at >= 0:
        if data.find(needle, at + 1) >= 0:
            raise AmbiguousQuote(quote)
        return Span(at, at + len(needle))
    words = [w.encode("utf-8") for w in quote.split()]
    if not words:
        return None
    pattern = re.compile(_SPACE.join(re.escape(w) for w in words))
    match = pattern.search(data)
    if match is None:
        return None
    if pattern.search(data, match.start() + 1) is not None:
        raise AmbiguousQuote(quote)
    return Span(match.start(), match.end())


def context(data: bytes, span: Span, radius: int = 600) -> tuple[str, str, str]:
    """Text before, the span, and text after, each cut at line boundaries within ``radius`` bytes."""
    lo = max(0, span.start - radius)
    if lo > 0:  # start at the first whole line inside the window
        nl = data.find(b"\n", lo, span.start)
        lo = nl + 1 if nl >= 0 else lo
    hi = min(len(data), span.end + radius)
    if hi < len(data):  # end at the last whole line inside the window
        nl = data.rfind(b"\n", span.end, hi)
        hi = nl if nl >= 0 else hi

    def dec(b: bytes) -> str:
        return b.decode("utf-8", "replace")

    return dec(data[lo : span.start]), dec(data[span.start : span.end]), dec(data[span.end : hi])


def neutralise(text: str) -> str:
    """Data may not close (or open) its own block: delimiter-like strings inside it, in any case and spacing, are
    escaped (review minor 2)."""
    return _DELIM.sub(lambda m: "<< /data_>>" if m.group(1) else "<< data_>>", text)


def wrap(text: str) -> str:
    return f"{DATA_OPEN}{neutralise(text)}{DATA_CLOSE}"


def normalise_ws(text: str) -> str:
    return " ".join(text.split())


def verbatim_in(haystack: str, needle: str) -> tuple[int, int] | None:
    """Character offsets of ``needle`` in ``haystack``, exact or up to whitespace (the intake's verbatim rule)."""
    needle = needle.strip()
    if not needle:
        return None
    at = haystack.find(needle)
    if at >= 0:
        return at, at + len(needle)
    words = needle.split()
    match = re.search(r"\s+".join(re.escape(w) for w in words), haystack)
    return (match.start(), match.end()) if match else None
