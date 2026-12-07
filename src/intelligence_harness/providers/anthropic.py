"""AnthropicMessagesAdapter: the Claude Messages API as a broker receiver (docs/09 §1).

The request the broker hands over is the JSON body of one ``messages.create`` call. The adapter:

- builds its client with ``max_retries=0`` and refuses to run with any other value (T-BUD-4); the broker owns
  retries, and an SDK retry of a delivered POST would be a second, unrecorded, billed call;
- turns tracing off and filters the SDK loggers, so prompt and response text are never logged or exported;
- prices the request before it is sent (:meth:`price`, the reservation) and settles from reported usage;
- records the provider request id and the model the response says answered, not only the one requested;
- classifies every failure as a response (an HTTP status), :class:`NotSent` or :class:`Uncertain`.

v0.1 accepts only requests whose cost has an upper bound computable in advance: text, tool use and tool results,
client tools, global inference at standard speed. Images, documents, server tools (web search has per-use fees),
``inference_geo`` and fast mode are refused before admission. Non-streaming only, so ``max_tokens`` is capped
below the SDK's ten-minute non-streaming limit.
"""

from __future__ import annotations

import json
from typing import Any

from intelligence_harness.providers import _common
from intelligence_harness.providers._common import UnpriceableRequest, is_pre_send, request_object, utf8_len
from intelligence_harness.providers.base import NO_DEDUP, NotSent, ReceiverDedup, Response, Uncertain
from intelligence_harness.providers.pricing import PriceTable, UnpricedModel, Usage, load_prices

PROVIDER = "anthropic"
# The SDK refuses a non-streaming call whose max_tokens implies more than ten minutes (60*60*max_tokens/128000).
MAX_NONSTREAMING_TOKENS = 21_000
ALLOWED_KEYS = frozenset(
    {
        "model",
        "max_tokens",
        "messages",
        "system",
        "temperature",
        "top_p",
        "top_k",
        "stop_sequences",
        "thinking",
        "output_config",
        "tools",
        "tool_choice",
        "metadata",
        "cache_control",
    }
)
ALLOWED_BLOCKS = frozenset({"text", "tool_use", "tool_result", "thinking", "redacted_thinking"})


def _has_key(value: Any, key: str) -> bool:
    if isinstance(value, dict):
        return key in value or any(_has_key(v, key) for v in value.values())
    if isinstance(value, list):
        return any(_has_key(v, key) for v in value)
    return False


def _check_blocks(content: Any, where: str) -> int:
    """Returns the number of blocks; raises on a block whose token cost is not bounded by its bytes."""
    if isinstance(content, str):
        return 1
    if not isinstance(content, list):
        raise ValueError(f"{where}: content must be a string or a list of blocks")
    for block in content:
        kind = block.get("type") if isinstance(block, dict) else None
        if kind not in ALLOWED_BLOCKS:
            raise UnpriceableRequest(f"{where}: block type {kind!r} is not supported in v0.1")
        if kind == "tool_result" and "content" in block:
            _check_blocks(block["content"], f"{where}.tool_result")
    return len(content)


def validate(obj: dict[str, Any]) -> tuple[str, int, int, bool]:
    """Check a request and return (model, input token bound, max_tokens, caching). Raises before anything is sent."""
    extra = set(obj) - ALLOWED_KEYS
    if extra:
        raise UnpriceableRequest(f"unsupported request fields: {sorted(extra)}")
    model = obj.get("model")
    if not isinstance(model, str) or not model:
        raise ValueError("model is required")
    max_tokens = obj.get("max_tokens")
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or not 0 < max_tokens <= MAX_NONSTREAMING_TOKENS:
        raise ValueError(f"max_tokens must be an integer in 1..{MAX_NONSTREAMING_TOKENS} (non-streaming)")
    messages = obj.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    items = 0
    for i, m in enumerate(messages):
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            raise ValueError(f"messages[{i}]: role must be user or assistant")
        items += 1 + _check_blocks(m.get("content"), f"messages[{i}]")
    if "system" in obj:
        items += _check_blocks(obj["system"], "system")
    for j, tool in enumerate(obj.get("tools") or []):
        if not isinstance(tool, dict) or tool.get("type", "custom") != "custom":
            raise UnpriceableRequest(f"tools[{j}]: only client (custom) tools are supported; server tools carry fees")
        items += 1
    bound = (
        utf8_len(messages)
        + utf8_len(obj.get("system", ""))
        + utf8_len(obj.get("tools", []))
        + utf8_len(obj.get("tool_choice", {}))
        + _common.PER_REQUEST_OVERHEAD
        + _common.PER_ITEM_OVERHEAD * items
    )
    return model, bound, max_tokens, _has_key(obj, "cache_control")


def usage_from(raw_usage: Any) -> Usage:
    """Usage from a Messages API ``usage`` object (as a dict). Unsplit cache writes are priced as 1-hour writes."""
    u = raw_usage or {}
    split = u.get("cache_creation") or {}
    w5 = int(split.get("ephemeral_5m_input_tokens") or 0)
    w1 = int(split.get("ephemeral_1h_input_tokens") or 0)
    total_writes = int(u.get("cache_creation_input_tokens") or 0)
    w1 += max(total_writes - w5 - w1, 0)
    return Usage(
        input_tokens=int(u.get("input_tokens") or 0),
        output_tokens=int(u.get("output_tokens") or 0),
        cache_read_tokens=int(u.get("cache_read_input_tokens") or 0),
        cache_write_5m_tokens=w5,
        cache_write_1h_tokens=w1,
    )


def settle(
    prices: PriceTable, requested: str, reservation: int, body: bytes
) -> tuple[int, dict[str, Any], dict[str, Any] | None]:
    """Cost, usage record and model record for a 2xx body. Exposed for the contract tests."""
    record: dict[str, Any] = {
        "price_table_digest": prices.digest,
        "price_table_as_of": prices.as_of,
        "reservation_usd_micros": reservation,
    }
    try:
        msg = json.loads(body)
        returned = str(msg["model"])
        usage = usage_from(msg.get("usage"))
    except (ValueError, KeyError, TypeError):
        record["flags"] = ["unparsed_response"]  # work was done and billed; charge the reservation
        return reservation, record, None
    record.update(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_input_tokens=usage.cache_read_tokens,
        cache_write_5m_input_tokens=usage.cache_write_5m_tokens,
        cache_write_1h_input_tokens=usage.cache_write_1h_tokens,
        stop_reason=msg.get("stop_reason"),
    )
    flags: list[str] = []
    server = (msg.get("usage") or {}).get("server_tool_use") or {}
    if any(int(v or 0) for v in server.values() if isinstance(v, int | float)):
        flags.append("server_tool_fees_unpriced")
    if prices.has(PROVIDER, returned):
        cost = prices.actual(PROVIDER, returned, usage)
    else:
        flags.append("unpriced_returned_model")
        cost = reservation
    if "server_tool_fees_unpriced" in flags:
        cost = max(cost, reservation)
    if returned != requested:
        flags.append("returned_model_differs")
    if cost > reservation:
        flags.append("exceeded_reservation")
    if flags:
        record["flags"] = flags
    model = {"provider": PROVIDER, "provider_family": PROVIDER, "requested": requested, "returned": returned}
    return cost, record, model


class AnthropicMessagesAdapter:
    name = "anthropic.messages"
    destination = "provider:anthropic"
    dedup: ReceiverDedup = NO_DEDUP  # no idempotency key, no lookup of lost requests (docs/09 §1)
    cost_free = False

    def __init__(self, client: Any = None, *, prices: PriceTable | None = None, **client_kwargs: Any) -> None:
        import anthropic

        if client is None:
            if client_kwargs.get("max_retries", 0) != 0:
                raise ValueError("max_retries must be 0: the broker owns retries")
            client_kwargs["max_retries"] = 0
            client_kwargs.setdefault("open_telemetry", False)
            client = anthropic.Anthropic(**client_kwargs)
        if getattr(client, "max_retries", None) != 0:  # T-BUD-4
            raise ValueError(f"{self.name}: SDK client must have max_retries == 0, got {client.max_retries!r}")
        self._client = client
        self._anthropic = anthropic
        self.prices = prices or load_prices()
        _common.quiet_sdk_loggers()

    @property
    def max_retries(self) -> int:
        return int(self._client.max_retries)

    def price(self, request: bytes) -> int:
        """The reservation for this request, in micro-dollars (maximum exposure, docs/09 §1 rule 4)."""
        model, bound, max_tokens, caching = validate(request_object(request))
        return self.prices.max_exposure(PROVIDER, model, input_bound=bound, max_tokens=max_tokens, caching=caching)

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            reservation = self.price(request)
        except (ValueError, UnpricedModel) as exc:  # nothing was sent; the request is unusable
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        requested = str(obj["model"])
        api = self._anthropic
        try:
            raw = self._client.messages.with_raw_response.create(**obj)
        except api.APIStatusError as exc:
            http = exc.response
            return Response(
                status=int(exc.status_code),
                body=http.content,
                cost_usd_micros=0,  # an error response is not billed
                request_id=http.headers.get("request-id"),
                usage={"price_table_digest": self.prices.digest, "error_type": _error_type(http.content)},
                model=None,
            )
        except api.APIConnectionError as exc:  # APITimeoutError is a subclass
            kind = type(exc).__name__
            if is_pre_send(exc):
                raise NotSent(f"{self.name}: {kind} before the request was written") from None
            raise Uncertain(f"{self.name}: {kind} after the request may have been written") from None
        http = raw.http_response
        body = http.content
        cost, usage, model = settle(self.prices, requested, reservation, body)
        return Response(
            status=int(http.status_code),
            body=body,
            cost_usd_micros=cost,
            request_id=http.headers.get("request-id") or getattr(raw, "request_id", None),
            usage=usage,
            model=model,
        )


def _error_type(body: bytes) -> str | None:
    try:
        err = json.loads(body).get("error") or {}
        return str(err.get("type")) if err.get("type") else None
    except (ValueError, AttributeError):
        return None
