"""Live provider checks. Skipped unless IH_LIVE=1. Credentials come from `ant auth login` or ANTHROPIC_API_KEY.

Spend is capped at $1 for the whole module: every call's reservation (its maximum exposure) is added to a running
total before the call, and a call that would take the total past the cap is not made.
"""

from __future__ import annotations

import json

import pytest

from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter

CAP_USD_MICROS = 1_000_000
_spent = {"reserved": 0}


def _reserve(amount: int) -> None:
    if _spent["reserved"] + amount > CAP_USD_MICROS:
        pytest.fail(f"live spend cap: reserving {amount} micros would pass $1")
    _spent["reserved"] += amount


@pytest.mark.live
def test_live_anthropic_call_records_request_id_model_and_bounded_cost() -> None:
    with AnthropicMessagesAdapter() as adapter:
        _live_call(adapter)


def _live_call(adapter: AnthropicMessagesAdapter) -> None:
    request = json.dumps(
        {
            "model": "claude-haiku-5-5",
            "max_tokens": 64,
            "messages": [{"role": "user", "content": "Reply with the single word: ready"}],
        }
    ).encode()
    reservation = adapter.price(request)
    _reserve(reservation)
    resp = adapter.invoke("live-1", request)
    assert resp.status == 200
    assert resp.request_id and resp.request_id.startswith("req_")
    assert resp.model is not None and resp.model["returned"] == "claude-haiku-5-5"
    assert 0 < resp.cost_usd_micros <= reservation
    assert resp.usage["price_table_digest"] == adapter.prices.digest
