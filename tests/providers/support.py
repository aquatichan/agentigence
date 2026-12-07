"""Mock HTTP transports for adapter contract tests.

The adapters are driven through the real SDK clients; only the transport is replaced, so retry logic, error
mapping and header handling are the SDKs' own. ``Script`` counts every request the transport receives: a
count above one for one invoke is an SDK-level retry (the H07 failure condition).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2

from intelligence_harness.providers.pricing import PriceTable, load_prices

FIXTURES = Path(__file__).parent / "fixtures"
SECRET_PROMPT = "PROMPT-SECRET-7f3a91"
SECRET_SOURCE = "SOURCE-TEXT-SECRET-c41d"


def fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


Step = Callable[[httpx2.Request], httpx2.Response]


def reply(name: str, status: int = 200, **extra_headers: str) -> Step:
    fx = fixture(name)

    def step(req: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, json=fx["body"], headers={**fx["headers"], **extra_headers})

    return step


def raw(status: int, body: bytes, **headers: str) -> Step:
    def step(req: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, content=body, headers=headers)

    return step


def fail(exc_type: type[httpx2.TransportError]) -> Step:
    def step(req: httpx2.Request) -> httpx2.Response:
        raise exc_type("simulated", request=req)

    return step


@dataclass
class Script:
    """A transport that plays one step per request; the last step repeats."""

    steps: list[Step]
    requests: list[httpx2.Request] = field(default_factory=list)

    def __call__(self, req: httpx2.Request) -> httpx2.Response:
        self.requests.append(req)
        step = self.steps[min(len(self.requests) - 1, len(self.steps) - 1)]
        return step(req)

    @property
    def count(self) -> int:
        return len(self.requests)

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self)


def priced() -> PriceTable:
    """The shipped table plus a priced OpenAI test model (the shipped table has no OpenAI prices)."""
    base = load_prices()
    from decimal import Decimal

    from intelligence_harness.providers.pricing import Tier

    rates = {
        "input": Decimal("1"),
        "cache_write_5m": Decimal("1"),
        "cache_write_1h": Decimal("1"),
        "cache_read": Decimal("0.10"),
        "output": Decimal("8"),
    }
    models = {p: dict(m) for p, m in base.models.items()}
    models["openai"] = {"gpt-test-2026-11-01": (Tier(max_prompt_tokens=None, rates=rates),)}
    return PriceTable(as_of=base.as_of, source="test", models=models, digest="sha256:" + "1" * 64)


def anthropic_adapter(script: Script, **kw: Any) -> Any:
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter

    return AnthropicMessagesAdapter(
        api_key="test-key",
        base_url="https://api.anthropic.test",
        http_client=httpx2.Client(transport=script.transport()),
        **kw,
    )


def openai_adapter(script: Script, **kw: Any) -> Any:
    from intelligence_harness.providers.openai import OpenAIResponsesAdapter

    return OpenAIResponsesAdapter(
        api_key="test-key",
        base_url="https://api.openai.test/v1",
        http_client=httpx2.Client(transport=script.transport()),
        prices=kw.pop("prices", None) or priced(),
        **kw,
    )


def anthropic_request(model: str = "claude-opus-5-5", max_tokens: int = 1000, **extra: Any) -> bytes:
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "system": "You check claims.",
        "messages": [{"role": "user", "content": f"Check this: {SECRET_PROMPT} {SECRET_SOURCE}"}],
        **extra,
    }
    return json.dumps(body).encode()


def openai_request(model: str = "gpt-test-2026-11-01", cap: int = 1000, **extra: Any) -> bytes:
    body = {
        "model": model,
        "max_output_tokens": cap,
        "store": False,
        "service_tier": "default",
        "instructions": "You check claims.",
        "input": [{"role": "user", "content": [{"type": "input_text", "text": f"{SECRET_PROMPT} {SECRET_SOURCE}"}]}],
        **extra,
    }
    return json.dumps(body).encode()


def ollama_request(**extra: Any) -> bytes:
    body = {"model": "llama3.2", "stream": False, "messages": [{"role": "user", "content": SECRET_PROMPT}], **extra}
    return json.dumps(body).encode()
