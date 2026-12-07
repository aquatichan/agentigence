"""H07b items carried into H08 (ADR-029 §11): 5xx on a free read, and the fetch's total deadline."""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest

from intelligence_harness.providers.base import Uncertain
from intelligence_harness.retrieval import receivers as rv

from .support import brokered, no_sleep, public, req, transport


def test_5xx_on_free_fetch_settles_as_an_answer(tmp_path: Path) -> None:
    """A GET with no side effects that costs nothing and answers 503 did no work: the attempt settles, the
    task goes on, and nobody is asked to decide an ambiguous charge."""
    t, seen = transport(lambda _r: httpx2.Response(503, content=b"busy"))
    f = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public)
    b = brokered(tmp_path, [f], {f.name: "read_source"})
    (res,) = b.run([req(f, {"url": "https://example.org/a"}, "read_source")])
    assert res.status == 503 and len(seen) == 1
    states = [r["state"] for r in b.ctrl.conn.execute("SELECT state FROM attempts")]
    assert states == ["SETTLED"]


def test_5xx_on_a_side_effecting_receiver_stays_uncertain() -> None:
    """The rule is opt-in per receiver class: the base HTTP receiver does not declare itself side-effect free."""
    assert rv.HttpReceiver.side_effect_free is False
    assert rv.FetchReceiver.side_effect_free is True


def test_fetch_total_deadline_cuts_a_slow_body() -> None:
    """A body that trickles in under the per-read timeout still stops at the total deadline."""
    now = [0.0]

    def clock() -> float:
        now[0] += 7.0  # each look at the clock is seven seconds later
        return now[0]

    def handler(_r: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=iter([b"x" * 10] * 100), headers={"content-type": "text/plain"})

    t, _seen = transport(handler)
    f = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public, clock=clock)
    with pytest.raises(Uncertain, match="ReadTimeout"):
        f.invoke("e", json.dumps({"url": "https://example.org/slow"}).encode())


def test_free_read_that_times_out_settles_at_zero(tmp_path: Path) -> None:
    """In the broker, the same timeout on a free read settles at 0 with status 0 instead of halting the task."""
    now = [0.0]

    def clock() -> float:
        now[0] += 7.0
        return now[0]

    def handler(_r: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=iter([b"x" * 10] * 100), headers={"content-type": "text/plain"})

    t, _seen = transport(handler)
    f = rv.FetchReceiver(_test_transport=t, sleep=no_sleep, resolve=public, clock=clock)
    b = brokered(tmp_path, [f], {f.name: "read_source"})
    (res,) = b.run([req(f, {"url": "https://example.org/slow"}, "read_source")])
    assert res.status == 0 and res.cost_usd_micros == 0
    row = b.ctrl.conn.execute("SELECT state, settled_usd_micros FROM attempts").fetchone()
    assert (row["state"], row["settled_usd_micros"]) == ("SETTLED", 0)
