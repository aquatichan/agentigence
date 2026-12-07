"""OllamaAdapter: a local Ollama server's ``/api/chat`` as a broker receiver (docs/09 §1).

Local calls cost nothing, so the adapter declares ``cost_free`` and the broker admits it with a zero reservation.
The adapter refuses a base URL whose host is not loopback and model names that mark Ollama's billed cloud models.
That narrows the risk but does not remove it: a signed-in local daemon can serve a cloud model under a local
alias, and a tunnel or proxy can listen on a loopback port. Pointing this adapter at such a server is an operator
error that the adapter cannot detect (ADR-027 §4). The output is not deterministic even though the cost is zero.

No retries: the adapter makes exactly one HTTP request per invoke, through an httpx2 client whose transport has
``retries=0``. ``stream`` must be stated as false in the request (Ollama streams by default).
"""

from __future__ import annotations

import ipaddress
import json
from typing import Any
from urllib.parse import urlsplit

import httpx2

from intelligence_harness.providers import _common
from intelligence_harness.providers._common import UnpriceableRequest, request_object
from intelligence_harness.providers.base import NO_DEDUP, FirstPartyReceiver, NotSent, ReceiverDedup, Response

PROVIDER = "ollama"
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
ALLOWED_KEYS = frozenset({"model", "messages", "format", "options", "stream", "keep_alive", "think", "tools"})


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate(obj: dict[str, Any]) -> str:
    extra = set(obj) - ALLOWED_KEYS
    if extra:
        raise UnpriceableRequest(f"unsupported request fields: {sorted(extra)}")
    if obj.get("stream") is not False:
        raise ValueError("stream must be false")
    model = obj.get("model")
    if not isinstance(model, str) or not model:
        raise ValueError("model is required")
    if str(model).endswith("-cloud") or ":cloud" in model:
        raise UnpriceableRequest("Ollama cloud models are billed and not supported by the local adapter")
    messages = obj.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    return model


class OllamaAdapter(FirstPartyReceiver):
    name = "ollama.chat"
    effects = frozenset({"model_call"})
    destination = "provider:ollama-local"
    dedup: ReceiverDedup = NO_DEDUP
    cost_free = True
    max_retries = 0

    def __init__(
        self, base_url: str = DEFAULT_BASE_URL, *, _test_transport: httpx2.BaseTransport | None = None
    ) -> None:
        parts = urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not parts.hostname or not _is_loopback(parts.hostname):
            raise ValueError(f"{self.name}: base_url must be a loopback http(s) URL, got {base_url!r}")
        self.base_url = base_url.rstrip("/")
        self._client = httpx2.Client(
            transport=_test_transport or httpx2.HTTPTransport(retries=0),
            timeout=httpx2.Timeout(600.0, connect=5.0),
            trust_env=False,  # never route a local call through a proxy
            follow_redirects=False,
        )
        self._sent = _common.harden(self._client)

    def close(self) -> None:
        """Close the HTTP client and its pooled connections."""
        self._client.close()

    def __enter__(self) -> OllamaAdapter:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
        _common.quiet_sdk_loggers()

    def price(self, request: bytes) -> int:
        validate(request_object(request))
        return 0

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            obj = request_object(request)
            requested = validate(obj)
        except ValueError as exc:
            raise NotSent(f"request refused before send: {type(exc).__name__}") from None
        self._sent.hops = 0
        try:
            http = self._client.post(
                f"{self.base_url}/api/chat", content=request, headers={"content-type": "application/json"}
            )
        except Exception as exc:
            raise _common.classify(self.name, exc, self._sent.hops) from None
        body = http.content
        usage: dict[str, Any] = {}
        model: dict[str, Any] | None = None
        if 200 <= http.status_code < 300:
            try:
                out = json.loads(body)
                usage = {
                    "input_tokens": int(out.get("prompt_eval_count") or 0),
                    "output_tokens": int(out.get("eval_count") or 0),
                    "done_reason": out.get("done_reason"),
                }
                returned = str(out["model"])
                model = {"provider": PROVIDER, "provider_family": None, "requested": requested, "returned": returned}
            except (ValueError, KeyError, TypeError, AttributeError):
                usage = {"flags": ["unparsed_response"]}
        return Response(
            status=http.status_code, body=body, cost_usd_micros=0, request_id=None, usage=usage, model=model
        )
