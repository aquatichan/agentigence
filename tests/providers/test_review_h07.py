"""Regression tests for the H07 review findings (docs/reviews/2026-12-07-H07-review.md)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest

from intelligence_harness.control.runner import run_local
from intelligence_harness.providers import anthropic as anth_adapter
from intelligence_harness.providers import openai as oai_adapter
from intelligence_harness.providers.base import NO_DEDUP, NotSent, Response, Uncertain
from intelligence_harness.providers.mock import MockReceiver
from intelligence_harness.providers.routing import load_routing

from .support import (
    Script,
    anthropic_adapter,
    anthropic_request,
    fixture,
    openai_adapter,
    openai_request,
    raw,
    reply,
)
from .test_logs_and_broker import OneCall, _setup

anthropic = pytest.importorskip("anthropic")
openai = pytest.importorskip("openai")


def _states(c: Any) -> list[tuple[str, int, int | None]]:
    return [
        (r["state"], r["reservation_usd_micros"], r["settled_usd_micros"])
        for r in c.conn.execute("SELECT * FROM attempts ORDER BY rowid")
    ]


# ------------------------------------------------------------------ B1: the receiver's price binds admission


def test_b1_reservation_below_the_receivers_exposure_is_refused_before_send(tmp_path: Path) -> None:
    script = Script([reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)
    req = anthropic_request()
    c, b, r = _setup(tmp_path, adapter)
    run_local(c, r, OneCall(adapter.name, req, 1), broker=b)
    assert _states(c) == [("REFUSED", 1, None)]
    assert script.count == 0
    reason = c.conn.execute("SELECT reason FROM events WHERE type = 'effect.refused'").fetchone()["reason"]
    assert "below the receiver's maximum exposure" in reason


def test_b1_unpriceable_request_is_refused_at_admission(tmp_path: Path) -> None:
    script = Script([reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)
    c, b, r = _setup(tmp_path, adapter)
    run_local(c, r, OneCall(adapter.name, anthropic_request(model="claude-nope"), 500_000), broker=b)
    assert [s[0] for s in _states(c)] == ["REFUSED"]
    assert script.count == 0


class UnderPricedMock(MockReceiver):
    """Prices below what it bills: the broker must record the overrun, not hide it."""

    def price(self, request: bytes) -> int:
        return 5_000


def test_b1_settlement_above_the_reservation_is_recorded_and_flagged(tmp_path: Path) -> None:
    from tests.broker.support import CallingWorker
    from tests.broker.support import setup as broker_setup

    c, b, _rec, r = broker_setup(tmp_path, UnderPricedMock())  # reserves 20_000, bills 10_000: no overrun
    assert run_local(c, r, CallingWorker(calls=1), broker=b) == "COMPLETED"
    assert c.conn.execute("SELECT COUNT(*) FROM events WHERE type = 'effect.over_reservation'").fetchone()[0] == 0
    rec2 = UnderPricedMock(name="mock.receiver", cost_usd_micros=30_000)
    c2, b2, _rec, r2 = broker_setup(tmp_path / "two", rec2)
    run_local(c2, r2, CallingWorker(calls=1), broker=b2)
    assert _states(c2)[0][2] == 30_000  # charged as billed, never capped
    assert c2.conn.execute("SELECT COUNT(*) FROM events WHERE type = 'effect.over_reservation'").fetchone()[0] == 1


class SelfDeclaredFree(MockReceiver):
    cost_free = True


def test_m4_minor_cost_free_is_decided_by_class_not_by_claim(tmp_path: Path) -> None:
    rec = SelfDeclaredFree(dedup=NO_DEDUP)
    c, b, r = _setup(tmp_path, rec)
    run_local(c, r, OneCall(rec.name, b"x", 0), broker=b)
    assert [s[0] for s in _states(c)] == ["REFUSED"]


# ------------------------------------------------------------------ M1: nothing the SDK rejects reaches the SDK


def _params(fn: Any) -> set[str]:
    return {p for p in inspect.signature(fn).parameters if p not in ("self", "extra_headers", "extra_query")}


def test_m1_allowed_fields_are_parameters_the_installed_sdks_accept() -> None:
    a = anthropic.Anthropic(api_key="k").messages.create
    o = openai.OpenAI(api_key="k").responses.create
    assert _params(a) >= anth_adapter.ALLOWED_KEYS
    assert _params(o) >= oai_adapter.ALLOWED_KEYS


@pytest.mark.parametrize(
    "body",
    [
        b'{"model": "claude-opus-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "x"}],'
        b' "metadata": {"user_id": NaN}}',
        json.dumps(
            {
                "model": "claude-opus-5-5",
                "max_tokens": 10,
                "messages": [{"role": "user", "content": "x"}],
                "metadata": {"user_id": "x"},
                "tools": [{"name": "t", "input_schema": json.loads("[" * 200 + "]" * 200)}],
            }
        ).encode(),
        json.dumps(
            {
                "model": "claude-opus-5-5",
                "max_tokens": 10,
                "temperature": 0,
                "messages": [{"role": "user", "content": "x"}],
            }
        ).encode(),
    ],
    ids=["nan", "deep-nesting", "temperature"],
)
def test_m1_unsendable_requests_are_not_sent_and_never_reach_the_transport(body: bytes) -> None:
    script = Script([reply("anthropic_message.json")])
    with pytest.raises(NotSent):
        anthropic_adapter(script).invoke("e", body)
    assert script.count == 0


def test_m1_an_sdk_error_before_any_hop_is_not_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    script = Script([reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)

    def boom(**_kw: Any) -> Any:
        raise TypeError("unexpected keyword")

    monkeypatch.setattr(adapter._client.messages.with_raw_response, "create", boom)
    with pytest.raises(NotSent):
        adapter.invoke("e", anthropic_request())


def test_m1_an_unexpected_error_after_a_hop_is_uncertain(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(req: httpx2.Request) -> httpx2.Response:
        raise RuntimeError("decoder blew up after send")

    adapter = anthropic_adapter(Script([explode]))
    with pytest.raises(Uncertain):
        adapter.invoke("e", anthropic_request())


def test_m1_uncaught_error_in_broker_is_not_charged_when_not_sent(tmp_path: Path) -> None:
    script = Script([reply("anthropic_message.json")])
    adapter = anthropic_adapter(script)
    req = anthropic_request(stop_sequences=["a"])
    c, b, r = _setup(tmp_path, adapter)
    assert run_local(c, r, OneCall(adapter.name, req, adapter.price(req)), broker=b) == "COMPLETED"
    assert [s[0] for s in _states(c)] == ["SETTLED"]


# ------------------------------------------------------------------ M2: no second send by any route


class TwiceMiddleware:
    def __call__(self, request: Any, call_next: Any) -> Any:
        call_next(request)
        return call_next(request)


def test_m2_middleware_is_refused_in_options_and_on_injected_clients() -> None:
    with pytest.raises(ValueError, match="not allowed"):
        anth_adapter.AnthropicMessagesAdapter(api_key="k", middleware=[TwiceMiddleware()])
    with pytest.raises(ValueError, match="not allowed"):
        anth_adapter.AnthropicMessagesAdapter(api_key="k", default_headers={"anthropic-beta": "x"})
    client = anthropic.Anthropic(api_key="k", max_retries=0, middleware=[TwiceMiddleware()])
    with pytest.raises(ValueError, match="middleware"):
        anth_adapter.AnthropicMessagesAdapter(client)


def test_m2_a_client_changed_after_construction_is_refused_before_send() -> None:
    script = Script([raw(500, b"{}", **{"retry-after-ms": "1"})])
    adapter = anthropic_adapter(script)
    adapter._client.max_retries = 2
    with pytest.raises(NotSent, match="refused before send"):
        adapter.invoke("e", anthropic_request())
    assert script.count == 0
    oa = openai_adapter(Script([reply("openai_response.json")]))
    oa._client.max_retries = 1
    with pytest.raises(NotSent):
        oa.invoke("e", openai_request())


# ------------------------------------------------------------------ M3-M5: the bound covers what is billed


def test_m3_output_config_schema_counts_toward_the_input_bound() -> None:
    req = json.loads(anthropic_request())
    _m, without, _x, _c = anth_adapter.validate(dict(req))
    schema = {
        "type": "object",
        "properties": {f"f{i}": {"type": "string", "description": "d" * 100} for i in range(50)},
    }
    _m, with_schema, _x, _c = anth_adapter.validate(
        req | {"output_config": {"format": {"type": "json_schema", "schema": schema}}}
    )
    assert with_schema - without >= len(json.dumps(schema).encode()) // 2 + anth_adapter.SCHEMA_OVERHEAD


@pytest.mark.parametrize("block", ["thinking", "redacted_thinking"])
def test_m4_replayed_thinking_blocks_are_refused(block: str) -> None:
    req = json.loads(anthropic_request())
    req["messages"] += [
        {"role": "assistant", "content": [{"type": block, "thinking": "", "signature": "sig"}]},
        {"role": "user", "content": "go on"},
    ]
    script = Script([reply("anthropic_message.json")])
    with pytest.raises(NotSent):
        anthropic_adapter(script).invoke("e", json.dumps(req).encode())
    assert script.count == 0


@pytest.mark.parametrize(
    "item",
    [
        {"type": "reasoning", "encrypted_content": "x", "summary": []},
        {"type": "function_call_output", "call_id": "c", "output": [{"type": "input_image", "image_url": "x"}]},
        {"type": "function_call_output", "call_id": "c", "output": [{"type": "input_file", "file_url": "x"}]},
    ],
)
def test_m4_m5_openai_items_without_a_byte_bound_are_refused(item: dict[str, Any]) -> None:
    req = json.loads(openai_request())
    req["input"].append(item)
    script = Script([reply("openai_response.json")])
    with pytest.raises(NotSent):
        openai_adapter(script).invoke("e", json.dumps(req).encode())
    assert script.count == 0


def test_m5_text_function_outputs_are_accepted() -> None:
    req = json.loads(openai_request())
    req["input"].append(
        {"type": "function_call_output", "call_id": "c", "output": [{"type": "input_text", "text": "ok"}]}
    )
    assert openai_adapter(Script([reply("openai_response.json")])).price(json.dumps(req).encode()) > 0


def test_m8_minor_openai_service_tier_must_be_stated() -> None:
    req = json.loads(openai_request())
    del req["service_tier"]
    with pytest.raises(ValueError):
        openai_adapter(Script([reply("openai_response.json")])).price(json.dumps(req).encode())


# ------------------------------------------------------------------ M6: redirects are not followed


@pytest.mark.parametrize("kind", ["anthropic", "openai"])
def test_m6_redirects_are_responses_not_second_sends(kind: str) -> None:
    script = Script([raw(307, b"", location="https://elsewhere.test/v1/x"), reply("anthropic_message.json")])
    if kind == "anthropic":
        adapter: Any = anthropic_adapter(script)
        req = anthropic_request()
    else:
        adapter = openai_adapter(script)
        req = openai_request()
    resp = adapter.invoke("e", req)
    assert isinstance(resp, Response) and resp.status == 307 and resp.cost_usd_micros == 0
    assert script.count == 1
    assert adapter._client._client.follow_redirects is False


def test_m6_default_built_clients_do_not_follow_redirects() -> None:
    assert anth_adapter.AnthropicMessagesAdapter(api_key="k")._client._client.follow_redirects is False
    assert oai_adapter.OpenAIResponsesAdapter(api_key="k")._client._client.follow_redirects is False


def test_m6_connect_error_on_a_second_hop_is_uncertain() -> None:
    from intelligence_harness.providers._common import classify

    exc = httpx2.ConnectError("x")
    assert isinstance(classify("t", exc, hops=1), NotSent)
    assert isinstance(classify("t", exc, hops=2), Uncertain)
    assert isinstance(classify("t", RuntimeError("x"), hops=0), NotSent)


# ------------------------------------------------------------------ minors


@pytest.mark.parametrize(
    ("usage_extra", "flag"),
    [({"inference_geo": "us"}, "nonstandard_pricing"), ({"speed": "fast"}, "nonstandard_pricing")],
)
def test_m2_minor_nonstandard_pricing_is_flagged_and_charged_at_least_the_bound(
    usage_extra: dict[str, Any], flag: str
) -> None:
    body = fixture("anthropic_message.json")["body"]
    body["usage"] |= usage_extra
    adapter = anthropic_adapter(Script([raw(200, json.dumps(body).encode())]))
    req = anthropic_request()
    resp = adapter.invoke("e", req)
    assert flag in resp.usage["flags"]
    assert resp.cost_usd_micros >= adapter.price(req)


def test_m2_minor_missing_usage_is_charged_the_reservation() -> None:
    body = fixture("anthropic_message.json")["body"]
    del body["usage"]
    adapter = anthropic_adapter(Script([raw(200, json.dumps(body).encode())]))
    req = anthropic_request()
    resp = adapter.invoke("e", req)
    assert "missing_usage" in resp.usage["flags"] and resp.cost_usd_micros == adapter.price(req)


@pytest.mark.parametrize(
    ("provider", "model", "pinned"),
    [
        ("ollama", "llama3-20260101", False),
        ("openai", "gpt-x-2026-11-01", True),
        ("openai", "gpt-x-20261101", False),
        ("anthropic", "claude-x-2026-11-01", False),
    ],
)
def test_m6_minor_dated_forms_are_per_provider(tmp_path: Path, provider: str, model: str, pinned: bool) -> None:
    path = tmp_path / "r.yaml"
    path.write_text(
        f'schema_version: "0.1"\ntiers:\n  t: {{provider: {provider}, model: "{model}"}}\n'
        "policies:\n  default: {tier: t}\n",
        encoding="utf-8",
    )
    assert (load_routing(path).unpinned() == []) is pinned


def test_m5_minor_doctor_reports_malformed_config_instead_of_crashing(tmp_path: Path) -> None:
    from intelligence_harness.cli.doctor import check_prices, check_routing

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "prices.yaml").write_text(
        'schema_version: "0.1"\nas_of: "Dec 2026"\nsource: x\nmodels: {}\n'
    )
    (tmp_path / "config" / "routing.yaml").write_text('schema_version: "0.1"\ntiers:\n  fast: claude-haiku-5-5\n')
    assert check_prices(tmp_path).status == "fail"
    assert check_routing(tmp_path).status == "fail"


def test_ollama_redirects_are_not_followed() -> None:
    from intelligence_harness.providers.ollama import OllamaAdapter

    script = Script([raw(307, b"", location="https://ollama.com/api/chat")])
    resp = OllamaAdapter(_test_transport=script.transport()).invoke(
        "e", json.dumps({"model": "m", "stream": False, "messages": [{"role": "user", "content": "x"}]}).encode()
    )
    assert resp.status == 307 and script.count == 1


def test_live_run_adapters_close_their_connections() -> None:
    """Luck's live run 2026-12-07 left the Anthropic connection unclosed; adapters are now closeable."""
    from intelligence_harness.providers.ollama import OllamaAdapter

    from .support import Script, anthropic_adapter, reply

    with anthropic_adapter(Script([reply("anthropic_message.json")])) as a:
        pass
    assert a._client.is_closed()
    with OllamaAdapter() as o:
        pass
    assert o._client.is_closed
