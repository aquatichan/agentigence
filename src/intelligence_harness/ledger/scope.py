"""Computable scope order (ADR-025 §6, invariant I12, T-INV-6).

``compare(claimed, evidence)`` says how the scope a claim asserts relates to the
scope its evidence covers. No model takes part: subjects and populations are
compared by normalised string equality or by explicit links in the run's scope
registry (child -> parent).
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from collections.abc import Callable, Mapping
from datetime import date
from enum import StrEnum

from .records import Scope


class Order(StrEnum):
    EQUAL = "EQUAL"
    NARROWER = "NARROWER"
    WIDER = "WIDER"
    OVERLAPPING = "OVERLAPPING"
    INCOMPARABLE = "INCOMPARABLE"
    UNKNOWN = "UNKNOWN"


LEVELS = ("hyperlocal", "local", "domain", "global")

_PRECEDENCE = (Order.INCOMPARABLE, Order.WIDER, Order.OVERLAPPING, Order.UNKNOWN, Order.NARROWER)


def normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def combine(orders: list[Order]) -> Order:
    for candidate in _PRECEDENCE:
        if candidate in orders:
            return candidate
    return Order.EQUAL


def _ancestors(term: str, registry: Mapping[str, str]) -> list[str]:
    chain: list[str] = []
    seen = {term}
    current = term
    while current in registry:
        current = registry[current]
        if current in seen:  # a cycle in the registry links nothing further
            break
        seen.add(current)
        chain.append(current)
    return chain


def _terms(claimed: str, evidence: str, registry: Mapping[str, str]) -> Order:
    c, e = normalise(claimed), normalise(evidence)
    if c == e:
        return Order.EQUAL
    if e in _ancestors(c, registry):
        return Order.NARROWER
    if c in _ancestors(e, registry):
        return Order.WIDER
    return Order.INCOMPARABLE


def _level(claimed: str, evidence: str) -> Order:
    claimed, evidence = normalise(claimed), normalise(evidence)
    if claimed not in LEVELS or evidence not in LEVELS:
        return Order.UNKNOWN
    a, b = LEVELS.index(claimed), LEVELS.index(evidence)
    return Order.EQUAL if a == b else Order.NARROWER if a < b else Order.WIDER


_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_MIN, _MAX = date.min, date.max


def _bound(text: str, *, start: bool) -> date | None:
    text = text.strip()
    if text == "..":
        return _MIN if start else _MAX
    m = _DATE.match(text)
    if not m:
        return None
    year, month, day = int(m.group(1)), m.group(2), m.group(3)
    try:
        if day is not None:
            return date(year, int(month or 1), int(day))
        if month is not None:
            mo = int(month)
            return date(year, mo, 1) if start else date(year, mo, calendar.monthrange(year, mo)[1])
        return date(year, 1, 1) if start else date(year, 12, 31)
    except ValueError:
        return None


def parse_window(text: str) -> tuple[date, date] | None:
    """ISO 8601 interval ``start/end``: year, year-month or date precision, ``..`` open.

    A bare value is its own span (2024 = 2024-01-01/2024-12-31).
    """
    parts = text.split("/")
    if len(parts) == 1:
        parts = [parts[0], parts[0]]
        if parts[0].strip() == "..":
            return None
    if len(parts) != 2:
        return None
    lo, hi = _bound(parts[0], start=True), _bound(parts[1], start=False)
    if lo is None or hi is None or lo > hi:
        return None
    return lo, hi


def _window(claimed: str, evidence: str) -> Order:
    c, e = parse_window(claimed), parse_window(evidence)
    if c is None or e is None:
        return Order.UNKNOWN
    if c == e:
        return Order.EQUAL
    if e[0] <= c[0] and c[1] <= e[1]:
        return Order.NARROWER
    if c[0] <= e[0] and e[1] <= c[1]:
        return Order.WIDER
    if c[1] < e[0] or e[1] < c[0]:
        return Order.INCOMPARABLE
    return Order.OVERLAPPING


def _optional(claimed: str | None, evidence: str | None, compare_present: Callable[[str, str], Order]) -> Order:
    if claimed is None and evidence is None:
        return Order.EQUAL
    if claimed is None:  # unqualified claim, bounded evidence
        return Order.WIDER
    if evidence is None:  # the evidence does not say what it covers
        return Order.UNKNOWN
    return compare_present(claimed, evidence)


def compare(claimed: Scope, evidence: Scope, registry: Mapping[str, str] | None = None) -> Order:
    reg = {normalise(k): normalise(v) for k, v in (registry or {}).items()}
    orders = [
        _level(claimed.level, evidence.level),
        _terms(claimed.subject, evidence.subject, reg),
        _optional(claimed.time_window, evidence.time_window, _window),
        _optional(claimed.population, evidence.population, lambda c, e: _terms(c, e, reg)),
    ]
    return combine(orders)
