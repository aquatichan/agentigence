"""ADR-025 §6 scope order, per dimension, missing values, and the combination rule. T-INV-6."""

from __future__ import annotations

import pytest

from intelligence_harness.ledger.records import Scope
from intelligence_harness.ledger.scope import Order, combine, compare, parse_window

from ..ledger.support import SCOPE, Env

O = Order  # noqa: E741 - short alias keeps the table readable


def s(level: str = "domain", subject: str = "EU", tw: str | None = None, pop: str | None = None) -> Scope:
    return Scope(level=level, subject=subject, time_window=tw, population=pop)


@pytest.mark.parametrize(
    ("claimed", "evidence", "expected"),
    [
        (s(), s(), O.EQUAL),
        (s(level="local"), s(level="domain"), O.NARROWER),
        (s(level="global"), s(level="domain"), O.WIDER),
        (s(level="planetary"), s(), O.UNKNOWN),
        (s(subject="  eu "), s(subject="EU"), O.EQUAL),
        (s(subject="\uff25\uff55"), s(subject="eu"), O.EQUAL),  # fullwidth "Eu": NFKC + casefold
        (s(subject="Germany"), s(subject="EU"), O.INCOMPARABLE),
        (s(tw="2023"), s(tw="2023-01-01/2023-12-31"), O.EQUAL),
        (s(tw="2023-03"), s(tw="2023"), O.NARROWER),
        (s(tw="2020/2024"), s(tw="2023"), O.WIDER),
        (s(tw="2022-06/2023-06"), s(tw="2023"), O.OVERLAPPING),
        (s(tw="2019"), s(tw="2023"), O.INCOMPARABLE),
        (s(tw="2023/.."), s(tw="2023/2024"), O.WIDER),
        (s(tw="last year"), s(tw="2023"), O.UNKNOWN),
        (s(tw=None), s(tw="2023"), O.WIDER),  # unqualified claim, bounded evidence
        (s(tw="2023"), s(tw=None), O.UNKNOWN),  # evidence does not say what it covers
        (s(pop="households"), s(pop="Households"), O.EQUAL),
        (s(pop=None), s(pop="households"), O.WIDER),
        (s(pop="households"), s(pop=None), O.UNKNOWN),
        (s(pop="firms"), s(pop="households"), O.INCOMPARABLE),
    ],
)
def test_dimension_table(claimed: Scope, evidence: Scope, expected: Order) -> None:
    assert compare(claimed, evidence) is expected


def test_registry_links_make_subjects_comparable() -> None:
    reg = {"Germany": "EU", "EU": "Europe"}
    assert compare(s(subject="Germany"), s(subject="Europe"), reg) is O.NARROWER
    assert compare(s(subject="Europe"), s(subject="Germany"), reg) is O.WIDER
    assert compare(s(subject="France"), s(subject="EU"), reg) is O.INCOMPARABLE


def test_registry_cycle_terminates() -> None:
    assert compare(s(subject="a"), s(subject="c"), {"a": "b", "b": "a"}) is O.INCOMPARABLE


def test_wider_in_one_dimension_wins_over_narrower_in_another() -> None:
    assert compare(s(level="local", tw="2020/2024"), s(level="domain", tw="2023")) is O.WIDER


@pytest.mark.parametrize(
    ("orders", "expected"),
    [
        ([O.EQUAL, O.EQUAL], O.EQUAL),
        ([O.NARROWER, O.EQUAL], O.NARROWER),
        ([O.UNKNOWN, O.NARROWER], O.UNKNOWN),
        ([O.OVERLAPPING, O.UNKNOWN], O.OVERLAPPING),
        ([O.WIDER, O.OVERLAPPING], O.WIDER),
        ([O.INCOMPARABLE, O.WIDER], O.INCOMPARABLE),
    ],
)
def test_combination_precedence(orders: list[Order], expected: Order) -> None:
    assert combine(orders) is expected


@pytest.mark.parametrize("bad", ["2023-13", "2023-02-30", "2024/2023", "..", "a/b/c", ""])
def test_unparsable_windows(bad: str) -> None:
    assert parse_window(bad) is None


def test_t_inv_6_wider_claim_gets_scope_inflation_and_is_not_supported(env: Env) -> None:
    from ..ledger.support import TEXT

    src = env.ingest()
    loc = env.locator(src, TEXT, b"Household electricity prices in the EU rose 12% in 2023.")
    wide = Scope(level="global", subject="EU electricity", time_window="2023", population="households")
    claim = env.claim("Household electricity prices rose 12% in 2023.", [loc], claimed=wide, evidence=SCOPE)
    env.semantic(claim)
    out = env.checked(claim)
    assert out.support_status == "partially_supported"
    kinds = {(o.kind, o.status) for o in env.ledger.snapshot(env.run_id).objections_for(claim.claim_id)}
    assert ("scope_inflation", "open") in kinds

    narrowed = env.ledger.narrow_claim(claim.claim_id, SCOPE, approver="human:owner")
    env.semantic(narrowed)
    out = env.checked(narrowed)
    assert out.support_status == "supported"
    kinds = {(o.kind, o.status) for o in env.ledger.snapshot(env.run_id).objections_for(claim.claim_id)}
    assert ("scope_inflation", "resolved_narrowed") in kinds
    assert ("scope_inflation", "open") not in kinds


def test_unknown_scope_is_disclosed_not_open(env: Env) -> None:
    from ..ledger.support import TEXT

    src = env.ingest()
    loc = env.locator(src, TEXT, b"Household electricity prices in the EU rose 12% in 2023.")
    no_pop = Scope(level="domain", subject="EU electricity", time_window="2023")
    claim = env.claim("Prices rose 12% in 2023.", [loc], claimed=SCOPE, evidence=no_pop)
    env.semantic(claim)
    assert env.checked(claim).support_status == "supported"
    objs = env.ledger.snapshot(env.run_id).objections_for(claim.claim_id)
    assert [(o.kind, o.status) for o in objs] == [("scope_unverified", "unresolved_disclosed")]


def test_only_a_human_narrows_or_links(env: Env) -> None:
    from intelligence_harness.ledger.store import LedgerError

    claim = env.claim("x", [])
    with pytest.raises(LedgerError):
        env.ledger.narrow_claim(claim.claim_id, SCOPE, approver="worker:task_1")
    with pytest.raises(LedgerError):
        env.ledger.link_scope(env.run_id, "Germany", "EU", approver="controller")
