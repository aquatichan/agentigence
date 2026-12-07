"""The price table and the two prices the broker needs (docs/09 §1 rule 4).

- :meth:`PriceTable.max_exposure` is the reservation: an upper bound on what one call can cost, computed before
  the call from the request alone. Input is priced at the dearest input rate the request can trigger (the 1-hour
  cache-write rate when the request asks for caching), output at ``max_tokens``, and a tiered model at the tier
  that the input bound reaches.
- :meth:`PriceTable.actual` is the settlement: the cost from the usage the provider reported.

Amounts are integer micro-dollars. A price per million tokens times a token count is already micro-dollars, so
``micros = tokens * usd_per_mtok``; fractions are rounded up, never down.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from intelligence_harness.core.canonical import digest

RATE_KEYS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")


class UnpricedModel(LookupError):
    """The table has no price for this provider and model, so no reservation can be computed."""


@dataclass(frozen=True)
class Tier:
    max_prompt_tokens: int | None  # None: no upper limit
    rates: Mapping[str, Decimal]  # USD per million tokens


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0

    @property
    def prompt_tokens(self) -> int:
        return self.input_tokens + self.cache_read_tokens + self.cache_write_5m_tokens + self.cache_write_1h_tokens


def _micros(tokens: int, usd_per_mtok: Decimal) -> Decimal:
    return Decimal(tokens) * usd_per_mtok


def _ceil(value: Decimal) -> int:
    return math.ceil(value)


@dataclass(frozen=True)
class PriceTable:
    as_of: str
    source: str
    models: Mapping[str, Mapping[str, tuple[Tier, ...]]]
    digest: str
    fees: Mapping[str, Mapping[str, Decimal]] = dataclasses.field(default_factory=dict)

    def fee(self, provider: str, item: str) -> int:
        """A per-request fee in micro-dollars (ADR-028 §7). An unknown fee is an error, never zero."""
        try:
            return _ceil(self.fees[provider][item] * 1_000_000)
        except KeyError:
            raise UnpricedModel(f"no fee for {provider}/{item} in the price table of {self.as_of}") from None

    def tiers(self, provider: str, model: str) -> tuple[Tier, ...]:
        try:
            return self.models[provider][model]
        except KeyError:
            raise UnpricedModel(f"no price for {provider}/{model} in the price table of {self.as_of}") from None

    def has(self, provider: str, model: str) -> bool:
        return model in self.models.get(provider, {})

    def tier_for(self, provider: str, model: str, prompt_tokens: int) -> Tier:
        for tier in self.tiers(provider, model):
            if tier.max_prompt_tokens is None or prompt_tokens <= tier.max_prompt_tokens:
                return tier
        raise ValueError(f"{provider}/{model}: the last tier must have no upper limit")

    def max_exposure(self, provider: str, model: str, *, input_bound: int, max_tokens: int, caching: bool) -> int:
        if input_bound < 0 or max_tokens <= 0:
            raise ValueError("input_bound must be >= 0 and max_tokens > 0")
        tier = self.tier_for(provider, model, input_bound)
        input_rate = max(tier.rates["input"], tier.rates["cache_write_1h"]) if caching else tier.rates["input"]
        return _ceil(_micros(input_bound, input_rate) + _micros(max_tokens, tier.rates["output"]))

    def actual(self, provider: str, model: str, usage: Usage) -> int:
        tier = self.tier_for(provider, model, usage.prompt_tokens)
        r = tier.rates
        total = (
            _micros(usage.input_tokens, r["input"])
            + _micros(usage.cache_read_tokens, r["cache_read"])
            + _micros(usage.cache_write_5m_tokens, r["cache_write_5m"])
            + _micros(usage.cache_write_1h_tokens, r["cache_write_1h"])
            + _micros(usage.output_tokens, r["output"])
        )
        return _ceil(total)


def _parse(raw: Mapping[str, Any]) -> PriceTable:
    if raw.get("schema_version") != "0.1":
        raise ValueError("price table: schema_version must be '0.1'")
    for key in ("as_of", "source"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise ValueError(f"price table: {key} is required")
    models: dict[str, dict[str, tuple[Tier, ...]]] = {}
    for provider, entries in (raw.get("models") or {}).items():
        models[provider] = {}
        for model, spec in (entries or {}).items():
            tiers: list[Tier] = []
            for t in spec["tiers"]:
                rates = {k: Decimal(str(t[k])) for k in RATE_KEYS}
                if any(v < 0 for v in rates.values()):
                    raise ValueError(f"price table: negative rate for {provider}/{model}")
                limit = t.get("max_prompt_tokens")
                tiers.append(Tier(max_prompt_tokens=None if limit is None else int(limit), rates=rates))
            if not tiers or tiers[-1].max_prompt_tokens is not None:
                raise ValueError(f"price table: {provider}/{model} needs a last tier with no upper limit")
            limits = [t.max_prompt_tokens for t in tiers[:-1]]
            if any(x is None for x in limits) or limits != sorted(limits):  # type: ignore[type-var]
                raise ValueError(f"price table: {provider}/{model} tiers must be in ascending order")
            models[provider][model] = tuple(tiers)
    fees: dict[str, dict[str, Decimal]] = {}
    for provider, spec in (raw.get("fees") or {}).items():
        if not isinstance(spec, dict) or not isinstance(spec.get("source"), str) or not spec["source"]:
            raise ValueError(f"price table: fees.{provider} needs a source")
        fees[provider] = {str(k): Decimal(str(v)) for k, v in (spec.get("items") or {}).items()}
        if any(v < 0 for v in fees[provider].values()):
            raise ValueError(f"price table: negative fee for {provider}")
    return PriceTable(as_of=raw["as_of"], source=raw["source"], models=models, digest=digest(dict(raw)), fees=fees)


def load_prices(path: Path | None = None) -> PriceTable:
    """Load the price table: the shipped one, or the file at ``path``."""
    if path is None:
        text = resources.files("intelligence_harness.config").joinpath("prices.yaml").read_text(encoding="utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    if not isinstance(raw, dict):
        raise ValueError("price table: not a mapping")
    return _parse(raw)
