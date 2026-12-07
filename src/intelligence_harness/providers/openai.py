"""OpenAIResponsesAdapter: the OpenAI Responses API as a broker receiver (docs/09 §1).

Same contract as the Anthropic adapter: ``max_retries=0`` asserted (the SDK's default of 2 would resend a POST
that may have been delivered; the SDK generates an idempotency key but does not send it to this endpoint, so the
server cannot deduplicate), no text in logs, maximum-exposure pricing, request id and returned model recorded,
pre-send vs post-send classification.

v0.1 accepts text input and function tools only, with ``store: false`` and ``service_tier: "default"``
stated in the request (no server-side copy, no priority pricing). It refuses server-side conversation state
(``previous_response_id``, ``conversation``): the input tokens of a call that continues stored state cannot be
bounded from the request bytes. The shipped price table has no OpenAI entries (no official price page could be
verified on 2026-12-07), so until one is added the adapter refuses every model: a call it cannot price is a call
it does not make.
"""

from __future__ import annotations

import json
from typing import Any

from intelligence_harness.providers import _common
from intelligence_harness.providers._common import UnpriceableRequest, request_object, utf8_len
from intelligence_harness.providers.base import NO_DEDUP, FirstPartyReceiver, NotSent, ReceiverDedup, Response
from intelligence_harness.providers.pricing import PriceTable, UnpricedModel, Usage, load_prices

PROVIDER = "openai"
MAX_OUTPUT_TOKENS = 21_000
ALLOWED_KEYS = frozenset(
    {
        "model",
        "input",
        "instructions",
        "max_output_tokens",
        "reasoning",
        "text",
        "tools",
        "tool_choice",
        "temperature",
        "top_p",
        "metadata",
        "store",
        "parallel_tool_calls",
        "service_tier",
    }
)
ALLOWED_CONTENT = frozenset({"input_text", "output_text"})
# Reasoning items are refused: encrypted reasoning bytes do not bound the tokens they are billed as (ADR-027 §3).
ALLOWED_ITEMS = frozenset({"message", "function_call", "function_call_output"})
CLIENT_KWARGS = frozenset({"api_key", "organization", "project", "base_url", "timeout", "http_client"})


def validate(obj: dict[str, Any]) -> tuple[str, int, int]:
    extra = set(obj) - ALLOWED_KEYS
    if extra:
        raise UnpriceableRequest(f"unsupported request fields: {sorted(extra)}")
    if obj.get("store") is not False:
        raise ValueError("store must be false (v0.1 keeps no provider-side copy)")
    if obj.get("service_tier") != "default":
        raise UnpriceableRequest('service_tier must be stated as "default" (other tiers have other prices)')
    model = obj.get("model")
    if not isinstance(model, str) or not model:
        raise ValueError("model is required")
    cap = obj.get("max_output_tokens")
    if not isinstance(cap, int) or isinstance(cap, bool) or not 0 < cap <= MAX_OUTPUT_TOKENS:
        raise ValueError(f"max_output_tokens must be an integer in 1..{MAX_OUTPUT_TOKENS}")
    items = 0
    inp = obj.get("input")
    if isinstance(inp, str):
        items = 1
    elif isinstance(inp, list) and inp:
        for i, item in enumerate(inp):
            if not isinstance(item, dict):
                raise ValueError(f"input[{i}] must be an object")
            kind = item.get("type", "message")
            if kind not in ALLOWED_ITEMS:
                raise UnpriceableRequest(f"input[{i}]: item type {kind!r} is not supported in v0.1")
            content = item.get("content")
            if kind == "function_call_output" and not isinstance(item.get("output"), str):
                parts = item.get("output")
                if not isinstance(parts, list) or any(
                    not isinstance(p, dict) or p.get("type") != "input_text" for p in parts
                ):
                    raise UnpriceableRequest(f"input[{i}]: function output must be text in v0.1")
                items += len(parts)
            if kind == "message" and isinstance(content, list):
                for part in content:
                    if not isinstance(part, dict) or part.get("type") not in ALLOWED_CONTENT:
                        raise UnpriceableRequest(f"input[{i}]: only text content is supported in v0.1")
                    items += 1
            items += 1
    else:
        raise ValueError("input must be a string or a non-empty list")
    for j, tool in enumerate(obj.get("tools") or []):
        if not isinstance(tool, dict) or tool.get("type") != "function":
            raise UnpriceableRequest(f"tools[{j}]: only function tools are supported; hosted tools carry fees")
        items += 1
    bound = (
        utf8_len(inp)
        + utf8_len(obj.get("instructions", ""))
        + utf8_len(obj.get("tools", []))
        + utf8_len(obj.get("text", {}))
        + _common.PER_REQUEST_OVERHEAD
        + _common.PER_ITEM_OVERHEAD * items
    )
    return model, bound, cap


def settle(
    prices: PriceTable, requested: str, reservation: int, body: bytes
) -> tuple[int, dict[str, Any], dict[str, Any] | None]:
    record: dict[str, Any] = {
        "price_table_digest": prices.digest,
        "price_table_as_of": prices.as_of,
        "reservation_usd_micros": reservation,
    }
    try:
        resp = json.loads(body)
        returned = str(resp["model"])
        u = resp.get("usage") or {}
        cached = int((u.get("input_tokens_details") or {}).get("cached_tokens") or 0)
        total_in = int(u.get("input_tokens") or 0)
        usage = Usage(
            input_tokens=max(total_in - cached, 0),
            cache_read_tokens=cached,
            output_tokens=int(u.get("output_tokens") or 0),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        record["flags"] = ["unparsed_response"]
        return reservation, record, None
    missing_usage = not isinstance(resp.get("usage"), dict)
    record.update(
        input_tokens=usage.input_tokens,
        cache_read_input_tokens=usage.cache_read_tokens,
        output_tokens=usage.output_tokens,
        response_status=resp.get("status"),
    )
    flags: list[str] = []
    if prices.has(PROVIDER, returned):
        cost = prices.actual(PROVIDER, returned, usage)
    else:
        flags.append("unpriced_returned_model")
        cost = reservation
    if missing_usage or resp.get("service_tier") not in (None, "default"):
        flags.append("missing_usage" if missing_usage else "nonstandard_pricing")
        cost = max(cost, reservation)
    if returned != requested:
        flags.append("returned_model_differs")
    if cost > reservation:
        flags.append("exceeded_reservation")
    if flags:
        record["flags"] = flags
    model = {"provider": PROVIDER, "provider_family": PROVIDER, "requested": requested, "returned": returned}
    return cost, record, model


class OpenAIResponsesAdapter(FirstPartyReceiver):
    name = "openai.responses"
    effects = frozenset({"model_call"})
    destination = "provider:openai"
    dedup: ReceiverDedup = NO_DEDUP
    cost_free = False

    def __init__(self, client: Any = None, *, prices: PriceTable | None = None, **client_kwargs: Any) -> None:
        import openai

        if client is None:
            refused = set(client_kwargs) - CLIENT_KWARGS - {"max_retries"}
            if refused:
                raise ValueError(f"{self.name}: client options not allowed: {sorted(refused)}")
            if client_kwargs.get("max_retries", 0) != 0:
                raise ValueError("max_retries must be 0: the broker owns retries")
            client_kwargs["max_retries"] = 0
            client = openai.OpenAI(**client_kwargs)
        self._client = client
        self._check_client()
        self._sent = _common.harden(client._client)
        self._openai = openai
        self.prices = prices or load_prices()
        _common.quiet_sdk_loggers()

    def _check_client(self) -> None:
        if getattr(self._client, "max_retries", None) != 0:  # T-BUD-4, re-checked before every send
            raise ValueError(f"{self.name}: SDK client must have max_retries == 0, got {self._client.max_retries!r}")

    def close(self) -> None:
        """Close the SDK client and its pooled connections."""
        self._client.close()

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @property
    def max_retries(self) -> int:
        return int(self._client.max_retries)

    def price(self, request: bytes) -> int:
        model, bound, cap = validate(request_object(request))
        return self.prices.max_exposure(PROVIDER, model, input_bound=bound, max_tokens=cap, caching=False)

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            reservation = self.price(request)
            self._check_client()
            if self._client._client.follow_redirects:
                raise ValueError("redirects must be off")
        except (ValueError, UnpricedModel) as exc:
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        _common.quiet_sdk_loggers()
        requested = str(obj["model"])
        api = self._openai
        self._sent.hops = 0
        try:
            raw = self._client.responses.with_raw_response.create(**obj)
        except api.APIStatusError as exc:
            http = exc.response
            return Response(
                status=int(exc.status_code),
                body=http.content,
                cost_usd_micros=0,
                request_id=http.headers.get("x-request-id"),
                usage={"price_table_digest": self.prices.digest},
                model=None,
            )
        except Exception as exc:
            raise _common.classify(self.name, exc, self._sent.hops) from None
        http = raw.http_response
        body = http.content
        cost, usage, model = settle(self.prices, requested, reservation, body)
        return Response(
            status=int(http.status_code),
            body=body,
            cost_usd_micros=cost,
            request_id=http.headers.get("x-request-id"),
            usage=usage,
            model=model,
        )
