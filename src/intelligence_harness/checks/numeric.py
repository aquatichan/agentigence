"""Number, unit and edition checks (T-EV-3). Deterministic; an explicit unit table, no pint.

Every quantity the claim states must appear in the cited spans with the same
dimension and an equal value after unit conversion. A claim may round: a value
matches if it lies within half a unit of the claim's last stated digit (so "3.2
million" matches 3,215,000 but not 3,260,000). A quantity whose dimension is
absent from the spans, or whose value differs, is a FAIL. A claim that states no
quantity is NOT_APPLICABLE.

Units are an explicit table. Symbol units are case-sensitive ("MW" is not "mW"); word units are not.
A quantity the checker cannot read on the claim side (a range such as "30-50 km", scientific notation, or a
unit-like token not in the table, such as "GJ") makes the check ERROR, so it is never read as a bare count.
Unreadable quantities in the cited spans are ignored, which can only make a match harder.

Known limits (stated in the H06 report): numbers written as words and compound units (km/h) are not parsed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

CHECKER_ID = "agentigence/numeric-unit-edition"

_D = Decimal
# Symbol units: matched case-sensitively. (dimension, factor to the dimension's base unit)
SYMBOL_UNITS: dict[str, tuple[str, Decimal]] = {
    "%": ("ratio", _D("0.01")),
    "pp": ("percentage_points", _D(1)),
    "mm": ("length", _D("0.001")),
    "cm": ("length", _D("0.01")),
    "m": ("length", _D(1)),
    "km": ("length", _D(1000)),
    "mi": ("length", _D("1609.344")),
    "ft": ("length", _D("0.3048")),
    "mg": ("mass", _D("0.001")),
    "g": ("mass", _D(1)),
    "kg": ("mass", _D(1000)),
    "t": ("mass", _D(1000000)),
    "lb": ("mass", _D("453.59237")),
    "lbs": ("mass", _D("453.59237")),
    "ms": ("time", _D("0.001")),
    "s": ("time", _D(1)),
    "min": ("time", _D(60)),
    "h": ("time", _D(3600)),
    "W": ("power", _D(1)),
    "kW": ("power", _D(10) ** 3),
    "MW": ("power", _D(10) ** 6),
    "GW": ("power", _D(10) ** 9),
    "TW": ("power", _D(10) ** 12),
    "Wh": ("energy", _D(3600)),
    "kWh": ("energy", _D(3600) * 10**3),
    "MWh": ("energy", _D(3600) * 10**6),
    "GWh": ("energy", _D(3600) * 10**9),
    "TWh": ("energy", _D(3600) * 10**12),
}
# Word units: matched case-insensitively, whole words.
WORD_UNITS: dict[str, tuple[str, Decimal]] = {
    "percent": ("ratio", _D("0.01")),
    "per cent": ("ratio", _D("0.01")),
    "percentage points": ("percentage_points", _D(1)),
    "mile": ("length", _D("1609.344")),
    "miles": ("length", _D("1609.344")),
    "metre": ("length", _D(1)),
    "metres": ("length", _D(1)),
    "kilometre": ("length", _D(1000)),
    "kilometres": ("length", _D(1000)),
    "tonne": ("mass", _D(1000000)),
    "tonnes": ("mass", _D(1000000)),
    "hour": ("time", _D(3600)),
    "hours": ("time", _D(3600)),
    "day": ("time", _D(86400)),
    "days": ("time", _D(86400)),
    "usd": ("currency:USD", _D(1)),
    "eur": ("currency:EUR", _D(1)),
    "gbp": ("currency:GBP", _D(1)),
}
CURRENCY_SYMBOLS = {"$": "currency:USD", "€": "currency:EUR", "£": "currency:GBP"}
MULTIPLIERS = {"thousand": _D(1000), "million": _D(10) ** 6, "billion": _D(10) ** 9, "trillion": _D(10) ** 12}
CURRENCY_SUFFIXES = {
    "k": _D(1000),
    "K": _D(1000),
    "m": _D(10) ** 6,
    "M": _D(10) ** 6,
    "mn": _D(10) ** 6,
    "bn": _D(10) ** 9,
    "B": _D(10) ** 9,
    "tn": _D(10) ** 12,
}
STOPWORDS = frozenset(
    {"a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "had", "has", "in", "is", "it", "its", "of"}
    | {"on", "or", "our", "per", "so", "the", "to", "was", "we", "were", "who"}
)

MINUS = "\u2212"  # U+2212, as typeset in many PDFs
NUMBER = re.compile(
    rf"(?<![\w.,\-{MINUS}])(?P<cur>[$€£])?\s?"
    rf"(?P<num>[-{MINUS}]?\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?(?![\d,])|[-{MINUS}]?\d+(?:\.\d+)?)"
)
_EXP_OR_RANGE = re.compile(r"(?:[eE][+-]?\d|\s?[-\u2013\u2014]\s?\d|\s?to\s\d)")
_TOKEN = re.compile(r"(?P<sp>\s?)(?P<tok>%|[A-Za-z\u00b5]+(?:\s(?:cent|points))?)")


@dataclass(frozen=True)
class Quantity:
    dimension: str
    value: Decimal  # in base units
    half_ulp: Decimal  # rounding allowance from the stated precision, in base units
    text: str


def _parse_number(raw: str) -> tuple[Decimal, Decimal]:
    clean = raw.replace(",", "").replace(MINUS, "-")
    value = Decimal(clean)
    exponent = value.as_tuple().exponent
    assert isinstance(exponent, int)
    return value, Decimal(5) * Decimal(10) ** (exponent - 1)


def _unit_like(tok: str) -> bool:
    """A token that looks like a unit we do not know: short with inner capitals, or short and not a word."""
    return (len(tok) <= 4 and any(c.isupper() for c in tok[1:])) or (
        len(tok) <= 3 and tok.islower() and tok not in STOPWORDS
    )


def extract(text: str) -> tuple[list[Quantity], list[str]]:
    """Return (quantities read, quantities that could not be read)."""
    found: list[Quantity] = []
    unreadable: list[str] = []
    for m in NUMBER.finditer(text):
        raw = m.group("num")
        rest = text[m.end() :]
        if _EXP_OR_RANGE.match(rest):
            unreadable.append(text[m.start() : m.end() + 6].strip())
            continue
        try:
            value, half = _parse_number(raw)
        except InvalidOperation:
            continue
        cur = m.group("cur")
        dimension, factor = (CURRENCY_SYMBOLS[cur], Decimal(1)) if cur else ("count", Decimal(1))
        end = m.end()
        tm = _TOKEN.match(rest)
        tok = tm.group("tok") if tm else ""
        if tm and tok.casefold() in MULTIPLIERS:
            mult = MULTIPLIERS[tok.casefold()]
            value, half = value * mult, half * mult
            end += tm.end()
            rest = text[end:]
            tm = _TOKEN.match(rest)
            tok = tm.group("tok") if tm else ""
        elif tm and cur and tok in CURRENCY_SUFFIXES:
            mult = CURRENCY_SUFFIXES[tok]
            value, half = value * mult, half * mult
            end += tm.end()
            tm = None
            tok = ""
        if tm and tok:
            word = tok.casefold()
            if tok in SYMBOL_UNITS and not cur:
                dimension, factor = SYMBOL_UNITS[tok]
                end += tm.end()
            elif word in WORD_UNITS:
                dim, factor = WORD_UNITS[word]
                dimension = dim if not cur or dim.startswith("currency:") else dimension
                end += tm.end()
            elif " " in tok and tok.split()[0].casefold() in WORD_UNITS:
                pass  # "per cent" handled above; a stray two-word token is not a unit
            elif _unit_like(tok.split()[0]):
                unreadable.append(text[m.start() : end + tm.end()].strip())
                continue
        found.append(Quantity(dimension, value * factor, half * factor, text[m.start() : end].strip()))
    return found, unreadable


@dataclass(frozen=True)
class NumericResult:
    verdict: str  # PASS | FAIL | ERROR | NOT_APPLICABLE
    reason: str
    mismatches: tuple[str, ...] = ()


def check_numbers(claim_text: str, spans: list[str]) -> NumericResult:
    claimed, unreadable = extract(claim_text)
    if unreadable:
        return NumericResult("ERROR", "the claim states quantities the checker cannot read", tuple(unreadable))
    if not claimed:
        return NumericResult("NOT_APPLICABLE", "the claim states no quantity")
    found = [q for span in spans for q in extract(span)[0]]
    missing: list[str] = []
    for q in claimed:
        same_dim = [f for f in found if f.dimension == q.dimension]
        if not any(abs(f.value - q.value) <= q.half_ulp for f in same_dim):
            seen = ", ".join(f.text for f in same_dim) or "none"
            missing.append(f"{q.text} ({q.dimension}); cited spans have: {seen}")
    if missing:
        return NumericResult("FAIL", "quantity not found in the cited spans", tuple(missing))
    return NumericResult("PASS", f"{len(claimed)} quantities match the cited spans")


def check_edition(expected: str | None, recorded: str | None) -> NumericResult:
    """Exact string match against the edition recorded on the source (H06 §5)."""
    if expected is None:
        return NumericResult("NOT_APPLICABLE", "no edition was requested for this source")
    if recorded == expected:
        return NumericResult("PASS", f"edition {expected!r} matches")
    return NumericResult("FAIL", f"requested edition {expected!r}, recorded {recorded!r}")
