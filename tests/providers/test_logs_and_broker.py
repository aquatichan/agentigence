"""T-LOG-1 for the adapters, and the adapters behind the real broker.

T-LOG-1: with every logger at DEBUG, run successful and failing calls whose prompt carries a secret and whose
response carries a marker, then grep the captured log records and the exception texts. A positive control
removes the adapter's filter and shows the SDK would otherwise log the prompt.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx2
import pytest

from intelligence_harness.broker.broker import Broker, EffectRequest
from intelligence_harness.control.runner import run_local
from intelligence_harness.providers import _common
from intelligence_harness.providers.base import NotSent, Uncertain
from intelligence_harness.providers.ollama import OllamaAdapter
from tests.broker.support import OPEN
from tests.control.support import make_run, node, result, workflow

from .support import (
    SECRET_PROMPT,
    SECRET_SOURCE,
    Script,
    anthropic_adapter,
    anthropic_request,
    fail,
    ollama_request,
    openai_adapter,
    openai_request,
    raw,
    reply,
)

pytest.importorskip("openai")
MARKERS = (SECRET_PROMPT, SECRET_SOURCE, "FIXTURE-RESPONSE-TEXT")


def _texts(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''}" for r in caplog.records)


@pytest.fixture
def debug_everything(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> pytest.LogCaptureFixture:
    monkeypatch.setenv("ANTHROPIC_LOG", "debug")
    monkeypatch.setenv("OPENAI_LOG", "debug")
    caplog.set_level(logging.DEBUG)
    for name in ("anthropic", "openai", "httpx2", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)
    return caplog


@pytest.mark.parametrize("kind", ["anthropic", "openai"])
def test_t_log_1_no_prompt_or_response_text_in_logs(kind: str, debug_everything: pytest.LogCaptureFixture) -> None:
    make, request, fx = (
        (anthropic_adapter, anthropic_request, "anthropic_message.json")
        if kind == "anthropic"
        else (openai_adapter, openai_request, "openai_response.json")
    )
    errors: list[str] = []
    for step in (reply(fx), raw(400, json.dumps({"error": {"message": SECRET_PROMPT}}).encode()), raw(500, b"{}")):
        make(Script([step])).invoke("e", request())
    for exc_type in (httpx2.ConnectError, httpx2.ReadTimeout):
        try:
            make(Script([fail(exc_type)])).invoke("e", request())
        except (NotSent, Uncertain) as exc:
            errors.append(str(exc))
    logged = _texts(debug_everything) + "\n".join(errors)
    for marker in MARKERS:
        assert marker not in logged


def test_t_log_1_positive_control_sdk_logs_the_prompt_without_the_filter(
    debug_everything: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = anthropic_adapter(Script([reply("anthropic_message.json")]))
    base = logging.getLogger("anthropic._base_client")
    monkeypatch.setattr(_common, "quiet_sdk_loggers", lambda: None)
    base.removeFilter(_common._FILTER)
    try:
        adapter.invoke("e", anthropic_request())
    finally:
        base.addFilter(_common._FILTER)
    assert SECRET_PROMPT in _texts(debug_everything)  # so the test above would see a leak


def test_t_log_1_transport_loggers_are_filtered_too() -> None:
    _common.quiet_sdk_loggers()
    for name in ("httpcore2", "httpx2", "anthropic._base_client", "openai._base_client"):
        assert _common._FILTER in logging.getLogger(name).filters


def test_t_log_1_ollama(debug_everything: pytest.LogCaptureFixture) -> None:
    OllamaAdapter(_test_transport=Script([reply("ollama_chat.json")]).transport()).invoke("e", ollama_request())
    assert SECRET_PROMPT not in _texts(debug_everything)


# ------------------------------------------------------------------ behind the broker


def _grants(audience: str, destination: str) -> Any:
    def grants(_node: Any) -> list[dict[str, Any]]:
        return [
            {
                "audience": audience,
                "effect": "model_call",
                "destinations": [destination],
                "cost_cap_usd_micros": 400_000,
                "uses": 5,
            }
        ]

    return grants


class OneCall:
    def __init__(self, receiver: str, request: bytes, price: int) -> None:
        self.receiver, self.request, self.price = receiver, request, price
        self.outcomes: list[Any] = []

    def execute(self, env: Any, artifacts: Any, effects: Any) -> dict[str, Any]:
        req = EffectRequest(
            receiver=self.receiver, effect="model_call", request=self.request, max_cost_usd_micros=self.price
        )
        self.outcomes.append(effects.call(req))
        return result(env)


def _setup(tmp_path: Path, receiver: Any) -> tuple[Any, Broker, str]:
    from intelligence_harness.control.controller import Controller

    c = Controller(tmp_path, grant_templates=_grants(receiver.name, receiver.destination))
    OPEN.append(c)
    b = Broker(c, [receiver], sleep=lambda _s: None)
    r = make_run(
        c,
        workflow([node("a", "obligation", ["input:doc"], cost=0.5)]),
        input_destinations={"doc": [receiver.destination]},
    )
    c.start(r)
    return c, b, r


def test_anthropic_call_through_the_broker_settles_with_request_id_model_and_price_digest(tmp_path: Path) -> None:
    adapter = anthropic_adapter(Script([reply("anthropic_message.json")]))
    req = anthropic_request()
    c, b, r = _setup(tmp_path, adapter)
    worker = OneCall(adapter.name, req, adapter.price(req))
    assert run_local(c, r, worker, broker=b) == "COMPLETED"
    row = c.conn.execute("SELECT * FROM attempts").fetchone()
    assert row["state"] == "SETTLED"
    assert row["settled_usd_micros"] == 10_800
    assert row["reservation_usd_micros"] == adapter.price(req)
    assert row["provider_request_id"] == "req_011CTestFixture0001"
    assert json.loads(row["model_json"])["returned"] == "claude-opus-5-5"
    assert json.loads(row["usage_json"])["price_table_digest"] == adapter.prices.digest


def test_read_timeout_through_the_broker_is_unresolvable_and_charged_once(tmp_path: Path) -> None:
    script = Script([fail(httpx2.ReadTimeout), reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)
    req = anthropic_request()
    c, b, r = _setup(tmp_path, adapter)
    assert run_local(c, r, OneCall(adapter.name, req, adapter.price(req)), broker=b) == "NEEDS_APPROVAL"
    rows = [(row["state"], row["reservation_usd_micros"]) for row in c.conn.execute("SELECT * FROM attempts")]
    assert rows == [("UNRESOLVABLE", adapter.price(req))]
    assert script.count == 1


def test_connect_error_through_the_broker_is_not_sent_and_retried_by_the_broker(tmp_path: Path) -> None:
    script = Script([fail(httpx2.ConnectError), reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)
    req = anthropic_request()
    c, b, r = _setup(tmp_path, adapter)
    assert run_local(c, r, OneCall(adapter.name, req, adapter.price(req)), broker=b) == "COMPLETED"
    states = [row["state"] for row in c.conn.execute("SELECT state FROM attempts ORDER BY rowid")]
    assert states == ["NOT_SENT", "SETTLED"]
    assert script.count == 2  # one per broker decision; none from the SDK


def test_ollama_zero_reservation_is_admitted_only_for_a_cost_free_receiver(tmp_path: Path) -> None:
    adapter = OllamaAdapter(_test_transport=Script([reply("ollama_chat.json")]).transport())
    c, b, r = _setup(tmp_path, adapter)
    assert run_local(c, r, OneCall(adapter.name, ollama_request(), 0), broker=b) == "COMPLETED"
    row = c.conn.execute("SELECT * FROM attempts").fetchone()
    assert (row["state"], row["settled_usd_micros"], row["reservation_usd_micros"]) == ("SETTLED", 0, 0)


def test_zero_reservation_is_still_refused_for_a_paid_receiver(tmp_path: Path) -> None:
    adapter = anthropic_adapter(Script([reply("anthropic_message.json")]))
    c, b, r = _setup(tmp_path, adapter)
    worker = OneCall(adapter.name, anthropic_request(), 0)
    run_local(c, r, worker, broker=b)
    row = c.conn.execute("SELECT * FROM attempts").fetchone()
    assert row["state"] == "REFUSED"
