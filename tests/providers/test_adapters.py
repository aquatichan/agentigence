"""Adapter contract tests (H07): retries off, failure classification, request ids, returned model, pricing.

Every adapter is driven through its real SDK client with a mock HTTP transport. The H07 failure condition is
"any SDK-level retry observed in a fault test": each fault test asserts the transport saw exactly one request,
and a positive control shows the same transport sees three when the SDK's default retries are left on.
"""

from __future__ import annotations

import contextlib
import json
from typing import Any

import httpx2
import pytest

from intelligence_harness.providers.base import NotSent, Response, Uncertain
from intelligence_harness.providers.ollama import OllamaAdapter
from intelligence_harness.providers.pricing import load_prices

from .support import (
    Script,
    anthropic_adapter,
    anthropic_request,
    fail,
    fixture,
    ollama_request,
    openai_adapter,
    openai_request,
    priced,
    raw,
    reply,
)

openai = pytest.importorskip("openai")
anthropic = pytest.importorskip("anthropic")

ADAPTERS = {
    "anthropic": (anthropic_adapter, anthropic_request, "anthropic_message.json", "request-id"),
    "openai": (openai_adapter, openai_request, "openai_response.json", "x-request-id"),
}

# ------------------------------------------------------------------ T-BUD-4: max_retries == 0 at construction


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_t_bud_4_adapters_are_built_with_retries_off(kind: str) -> None:
    make, *_ = ADAPTERS[kind]
    adapter = make(Script([reply(ADAPTERS[kind][2])]))
    assert adapter.max_retries == 0
    assert adapter._client.max_retries == 0


def test_t_bud_4_default_construction_has_retries_off() -> None:
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter
    from intelligence_harness.providers.openai import OpenAIResponsesAdapter

    assert AnthropicMessagesAdapter(api_key="k").max_retries == 0
    assert OpenAIResponsesAdapter(api_key="k").max_retries == 0
    assert OllamaAdapter().max_retries == 0


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_t_bud_4_retrying_client_or_option_is_refused(kind: str) -> None:
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter
    from intelligence_harness.providers.openai import OpenAIResponsesAdapter

    cls: Any = AnthropicMessagesAdapter if kind == "anthropic" else OpenAIResponsesAdapter
    sdk_client = anthropic.Anthropic(api_key="k") if kind == "anthropic" else openai.OpenAI(api_key="k")
    assert sdk_client.max_retries == 2  # the SDK default the adapter must not inherit
    with pytest.raises(ValueError, match="max_retries"):
        cls(sdk_client)
    with pytest.raises(ValueError, match="max_retries"):
        cls(api_key="k", max_retries=1)
    assert cls(sdk_client.with_options(max_retries=0)).max_retries == 0


# ------------------------------------------------------------------ no SDK retry under any fault

FAULTS: dict[str, Any] = {
    "500": raw(500, b'{"type":"error","error":{"type":"api_error","message":"x"}}'),
    "529": raw(529, b'{"type":"error","error":{"type":"overloaded_error","message":"x"}}'),
    "429": raw(429, b'{"type":"error","error":{"type":"rate_limit_error","message":"x"}}', **{"retry-after": "0"}),
    "408": raw(408, b"{}"),
    "409": raw(409, b"{}"),
    "500+x-should-retry": raw(500, b"{}", **{"x-should-retry": "true"}),
    "connect_error": fail(httpx2.ConnectError),
    "connect_timeout": fail(httpx2.ConnectTimeout),
    "read_timeout": fail(httpx2.ReadTimeout),
    "write_timeout": fail(httpx2.WriteTimeout),
    "remote_protocol_error": fail(httpx2.RemoteProtocolError),
    "read_error": fail(httpx2.ReadError),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_no_sdk_level_retry_in_any_fault(kind: str, fault: str) -> None:
    make, request, *_ = ADAPTERS[kind]
    script = Script([FAULTS[fault], reply(ADAPTERS[kind][2])])  # a retry would reach the success step
    adapter = make(script)
    with contextlib.suppress(NotSent, Uncertain):
        adapter.invoke("effect-1", request())
    assert script.count == 1, f"{kind}: SDK retried on {fault} ({script.count} requests)"


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_positive_control_default_sdk_retries_are_visible_to_the_transport(kind: str) -> None:
    script = Script([raw(500, b"{}", **{"retry-after-ms": "1"})])
    http = httpx2.Client(transport=script.transport())
    if kind == "anthropic":
        client: Any = anthropic.Anthropic(api_key="k", base_url="https://api.anthropic.test", http_client=http)
        call: Any = lambda: client.messages.create(**json.loads(anthropic_request()))  # noqa: E731
    else:
        client = openai.OpenAI(api_key="k", base_url="https://api.openai.test/v1", http_client=http)
        call = lambda: client.responses.create(**json.loads(openai_request()))  # noqa: E731
    error = anthropic.APIStatusError if kind == "anthropic" else openai.APIStatusError
    with pytest.raises(error):
        call()
    assert script.count == 3  # 1 + 2 default retries: the fault tests above would see them


# ------------------------------------------------------------------ failure classification


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("connect_error", NotSent),
        ("connect_timeout", NotSent),
        ("read_timeout", Uncertain),
        ("write_timeout", Uncertain),
        ("remote_protocol_error", Uncertain),
        ("read_error", Uncertain),
    ],
)
@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_transport_failures_are_classified_pre_or_post_send(kind: str, fault: str, expected: type) -> None:
    make, request, *_ = ADAPTERS[kind]
    with pytest.raises(expected):
        make(Script([FAULTS[fault]])).invoke("effect-1", request())


def test_pool_timeout_is_pre_send() -> None:
    with pytest.raises(NotSent):
        anthropic_adapter(Script([fail(httpx2.PoolTimeout)])).invoke("e", anthropic_request())


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
@pytest.mark.parametrize("status", [400, 401, 404, 413, 429, 500, 529])
def test_http_errors_are_responses_with_request_id_and_no_charge(kind: str, status: int) -> None:
    make, request, _fx, header = ADAPTERS[kind]
    body = fixture("anthropic_error_400.json")["body"]
    script = Script([raw(status, json.dumps(body).encode(), **{header: "req_err_1"})])
    resp = make(script).invoke("effect-1", request())
    assert isinstance(resp, Response)
    assert resp.status == status
    assert resp.request_id == "req_err_1"
    assert resp.cost_usd_micros == 0
    assert resp.model is None


def test_anthropic_success_records_request_id_returned_model_usage_and_cost() -> None:
    adapter = anthropic_adapter(Script([reply("anthropic_message.json")]))
    req = anthropic_request()
    reservation = adapter.price(req)
    resp = adapter.invoke("effect-1", req)
    assert resp.status == 200
    assert resp.request_id == "req_011CTestFixture0001"
    assert resp.model == {
        "provider": "anthropic",
        "provider_family": "anthropic",
        "requested": "claude-opus-5-5",
        "returned": "claude-opus-5-5",
    }
    # 1200 in x $4 + 300 out x $20 per MTok = 4800 + 6000 micros
    assert resp.cost_usd_micros == 10_800
    assert resp.cost_usd_micros <= reservation
    assert resp.usage["price_table_digest"] == adapter.prices.digest
    assert resp.usage["reservation_usd_micros"] == reservation
    assert resp.usage["stop_reason"] == "end_turn"
    assert "flags" not in resp.usage
    assert resp.body == httpx2.Response(200, json=fixture("anthropic_message.json")["body"]).content


def test_anthropic_returned_model_that_differs_is_recorded_and_flagged() -> None:
    body = fixture("anthropic_message.json")["body"] | {"model": "claude-sonnet-5-5"}
    adapter = anthropic_adapter(Script([raw(200, json.dumps(body).encode(), **{"request-id": "r"})]))
    resp = adapter.invoke("e", anthropic_request())
    assert resp.model is not None and resp.model["returned"] == "claude-sonnet-5-5"
    assert resp.model["requested"] == "claude-opus-5-5"
    assert "returned_model_differs" in resp.usage["flags"]
    assert resp.cost_usd_micros == 1200 * 2 + 300 * 10  # priced at the model that answered


def test_unknown_returned_model_is_charged_the_reservation() -> None:
    body = fixture("anthropic_message.json")["body"] | {"model": "claude-unknown-9"}
    adapter = anthropic_adapter(Script([raw(200, json.dumps(body).encode())]))
    req = anthropic_request()
    resp = adapter.invoke("e", req)
    assert resp.cost_usd_micros == adapter.price(req)
    assert "unpriced_returned_model" in resp.usage["flags"]


def test_unparseable_success_body_is_charged_the_reservation() -> None:
    adapter = anthropic_adapter(Script([raw(200, b"not json", **{"content-type": "application/json"})]))
    req = anthropic_request()
    resp = adapter.invoke("e", req)
    assert resp.status == 200
    assert resp.cost_usd_micros == adapter.price(req)
    assert resp.usage["flags"] == ["unparsed_response"]


def test_cache_writes_are_priced_at_their_ttl_rate() -> None:
    body = fixture("anthropic_message.json")["body"]
    body["usage"] |= {
        "input_tokens": 100,
        "cache_creation_input_tokens": 3000,
        "cache_read_input_tokens": 5000,
        "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 2000},
    }
    req = anthropic_request(cache_control={"type": "ephemeral"})
    adapter = anthropic_adapter(Script([raw(200, json.dumps(body).encode())]))
    resp = adapter.invoke("e", req)
    # opus-5-5: in 4, 5m write 5, 1h write 8, read 0.20, out 20
    assert resp.cost_usd_micros == 100 * 4 + 1000 * 5 + 2000 * 8 + 5000 // 5 + 300 * 20


def test_openai_success_records_request_id_returned_model_and_cached_tokens() -> None:
    adapter = openai_adapter(Script([reply("openai_response.json")]))
    req = openai_request()
    resp = adapter.invoke("e", req)
    assert resp.request_id == "req_testfixture0001"
    assert resp.model is not None and resp.model["returned"] == "gpt-test-2026-11-01"
    # 800 uncached x $1 + 200 cached x $0.10 + 400 out x $8
    assert resp.cost_usd_micros == 800 + 20 + 3200
    assert resp.cost_usd_micros <= adapter.price(req)
    assert resp.usage["response_status"] == "completed"


# ------------------------------------------------------------------ refusals before send

REFUSED_ANTHROPIC = {
    "image": {"messages": [{"role": "user", "content": [{"type": "image", "source": {}}]}]},
    "document": {"messages": [{"role": "user", "content": [{"type": "document", "source": {}}]}]},
    "server tool": {"tools": [{"type": "web_search_20260318", "name": "web_search"}]},
    "inference_geo": {"inference_geo": "us"},
    "fast mode": {"speed": "fast"},
    "stream": {"stream": True},
    "too many tokens": {"max_tokens": 64_000},
    "unpriced model": {"model": "claude-3-5-sonnet-latest"},
}


@pytest.mark.parametrize("case", sorted(REFUSED_ANTHROPIC))
def test_anthropic_requests_without_a_cost_bound_are_refused_before_send(case: str) -> None:
    script = Script([reply("anthropic_message.json")])
    body = json.loads(anthropic_request()) | REFUSED_ANTHROPIC[case]
    with pytest.raises(NotSent, match="refused before send"):
        anthropic_adapter(script).invoke("e", json.dumps(body).encode())
    assert script.count == 0


REFUSED_OPENAI = {
    "stored": {"store": True},
    "store unstated": {"store": None},
    "previous_response_id": {"previous_response_id": "resp_1"},
    "hosted tool": {"tools": [{"type": "web_search"}]},
    "image": {"input": [{"role": "user", "content": [{"type": "input_image", "image_url": "x"}]}]},
    "no price": {"model": "gpt-unpriced"},
}


@pytest.mark.parametrize("case", sorted(REFUSED_OPENAI))
def test_openai_requests_without_a_cost_bound_are_refused_before_send(case: str) -> None:
    script = Script([reply("openai_response.json")])
    body = json.loads(openai_request()) | REFUSED_OPENAI[case]
    body = {k: v for k, v in body.items() if v is not None}
    with pytest.raises(NotSent, match="refused before send"):
        openai_adapter(script).invoke("e", json.dumps(body).encode())
    assert script.count == 0


def test_shipped_price_table_refuses_every_openai_model() -> None:
    adapter = openai_adapter(Script([reply("openai_response.json")]), prices=load_prices())
    with pytest.raises(LookupError):
        adapter.price(openai_request())


# ------------------------------------------------------------------ Ollama


def ollama(script: Script) -> OllamaAdapter:
    return OllamaAdapter(_test_transport=script.transport())


def test_ollama_success_is_free_and_records_the_returned_model() -> None:
    script = Script([reply("ollama_chat.json")])
    adapter = ollama(script)
    assert adapter.cost_free and adapter.price(ollama_request()) == 0
    resp = adapter.invoke("e", ollama_request())
    assert (resp.status, resp.cost_usd_micros) == (200, 0)
    assert resp.model == {
        "provider": "ollama",
        "provider_family": None,
        "requested": "llama3.2",
        "returned": "llama3.2",
    }
    assert resp.usage["input_tokens"] == 26
    assert script.count == 1


@pytest.mark.parametrize(
    "url", ["http://example.com:11434", "https://ollama.com", "http://10.0.0.5:11434", "ftp://127.0.0.1"]
)
def test_ollama_refuses_non_loopback_servers(url: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        OllamaAdapter(url)


@pytest.mark.parametrize("extra", [{"stream": True}, {"model": "gpt-oss:120b-cloud"}, {"images": ["x"]}])
def test_ollama_refuses_streaming_cloud_models_and_unknown_fields(extra: dict[str, Any]) -> None:
    body = json.loads(ollama_request()) | extra
    script = Script([reply("ollama_chat.json")])
    with pytest.raises(NotSent):
        ollama(script).invoke("e", json.dumps(body).encode())
    assert script.count == 0


@pytest.mark.parametrize(
    ("fault", "expected"),
    [("connect_error", NotSent), ("read_timeout", Uncertain), ("remote_protocol_error", Uncertain)],
)
def test_ollama_failures_are_classified_and_not_retried(fault: str, expected: type) -> None:
    script = Script([FAULTS[fault], reply("ollama_chat.json")])
    with pytest.raises(expected):
        ollama(script).invoke("e", ollama_request())
    assert script.count == 1


def test_priced_helper_keeps_anthropic_prices() -> None:
    assert priced().has("anthropic", "claude-opus-5-5")
