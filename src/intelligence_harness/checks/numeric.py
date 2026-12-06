"""Number, unit and edition checks (T-EV-3). Deterministic; an explicit unit table, no pint.

Every quantity the claim states must appear in the cited spans with the same
dimension and an equal value after unit conversion. A claim may round: a value
matches if it lies within half a unit of the claim's last stated digit (so "3.2
million" matches 3,215,000 but not 3,260,000). A quantity whose dimension is
absent from the spans, or whose value differs, is a FAIL. A claim that states no
quantity is NOT_APPLICABLE.

Known limits (stated in the H06 report): numbers written as words, ranges
("3-5 km"), scientific notation and compound units (km/h) are not parsed; a
claim that uses them is checked only on the quantities that are parsed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

CHECKER_ID = "agentigence/numeric-unit-edition"

# unit token (casefolded) -> (dimension, factor to the dimension's base unit)
UNITS: dict[str, tuple[str, Decimal]] = {
    "%": ("ratio", Decimal("0.01")),
    "percent": ("ratio", Decimal("0.01")),
    "per cent": ("ratio", Decimal("0.01")),
    "pp": ("percentage_points", Decimal(1)),
    "percentage points": ("percentage_points", Decimal(1)),
    "mm": ("length", Decimal("0.001")),
    "cm": ("length", Decimal("0.01")),
    "m": ("length", Decimal(1)),
    "km": ("length", Decimal(1000)),
    "mi": ("length", Decimal("1609.344")),
    "mile": ("length", Decimal("1609.344")),
    "miles": ("length", Decimal("1609.344")),
    "ft": ("length", Decimal("0.3048")),
    "mg": ("mass", Decimal("0.001")),
    "g": ("mass", Decimal(1)),
    "kg": ("mass", Decimal(1000)),
    "t": ("mass", Decimal(1000000)),
    "tonne": ("mass", Decimal(1000000)),
    "tonnes": ("mass", Decimal(1000000)),
    "lb": ("mass", Decimal("453.59237")),
    "lbs": ("mass", Decimal("453.59237")),
    "ms": ("time", Decimal("0.001")),
    "s": ("time", Decimal(1)),
    "min": ("time", Decimal(60)),
    "h": ("time", Decimal(3600)),
    "hour": ("time", Decimal(3600)),
    "hours": ("time", Decimal(3600)),
    "day": ("time", Decimal(86400)),
    "days": ("time", Decimal(86400)),
    "w": ("power", Decimal(1)),
    "kw": ("power", Decimal(1000)),
    "mw": ("power", Decimal(1000000)),
    "gw": ("power", Decimal(1000000000)),
    "kwh": ("energy", Decimal(3600000)),
    "mwh": ("energy", Decimal(3600000000)),
    "usd": ("currency:USD", Decimal(1)),
    "eur": ("currency:EUR", Decimal(1)),
    "gbp": ("currency:GBP", Decimal(1)),
}
CURRENCY_SYMBOLS = {"$": "currency:USD", "€": "currency:EUR", "£": "currency:GBP"}
MULTIPLIERS = {
    "thousand": Decimal(1000),
    "million": Decimal(10) ** 6,
    "billion": Decimal(10) ** 9,
    "trillion": Decimal(10) ** 12,
}

_UNIT_ALT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_MULT_ALT = "|".join(MULTIPLIERS)
MINUS = "\u2212"  # U+2212, as typeset in many PDFs
QUANTITY = re.compile(
    rf"(?<![\w.,\-{MINUS}])(?P<cur>[$€£])?\s?(?P<num>[-{MINUS}]?\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|[-{MINUS}]?\d+(?:\.\d+)?)"
    rf"(?:\s?(?P<mult>{_MULT_ALT})\b)?"
    rf"(?:\s?(?P<unit>{_UNIT_ALT})(?![A-Za-z]))?",
    re.IGNORECASE,
)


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


def extract(text: str) -> list[Quantity]:
    out: list[Quantity] = []
    for m in QUANTITY.finditer(text):
        try:
            value, half = _parse_number(m.group("num"))
        except InvalidOperation:
            continue
        factor = Decimal(1)
        dimension = "count"
        if m.group("mult"):
            mult = MULTIPLIERS[m.group("mult").casefold()]
            value, half = value * mult, half * mult
        if m.group("unit"):
            dimension, factor = UNITS[m.group("unit").casefold()]
        if m.group("cur"):
            dimension = CURRENCY_SYMBOLS[m.group("cur")]
        out.append(Quantity(dimension, value * factor, half * factor, m.group(0).strip()))
    return out


@dataclass(frozen=True)
class NumericResult:
    verdict: str  # PASS | FAIL | NOT_APPLICABLE
    reason: str
    mismatches: tuple[str, ...] = ()


def check_numbers(claim_text: str, spans: list[str]) -> NumericResult:
    claimed = extract(claim_text)
    if not claimed:
        return NumericResult("NOT_APPLICABLE", "the claim states no quantity")
    found = [q for span in spans for q in extract(span)]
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
