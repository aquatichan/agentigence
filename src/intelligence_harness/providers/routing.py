"""The routing table (docs/09 §2, ADR-027).

Routing maps tiers to provider model ids and policies (roles) to tiers. It is configuration, never a role property.
For an evaluation run every routed model must be a pinned snapshot, because scores are compared only across the
same snapshot (docs/09 §4):

- an Anthropic id ending in ``-YYYYMMDD``, or an OpenAI id ending in ``-YYYY-MM-DD``, is pinned (Ollama tags can be
  re-pointed, so no Ollama id is pinned by its name);
- a dateless id is pinned only when ``pinned_snapshots`` lists it for its provider with the provider page that
  says so (Anthropic documents its dateless ids from the 4.6 generation on as pinned snapshots);
- an id containing ``latest`` is never pinned.

A returned model id that differs from the routed one excludes the result row (docs/09 §4): :func:`row_usable`.

Enforcement: v0.1 has no evaluation run mode yet (run modes are simulation, replay and fresh_live). The evaluation
runner (H11) must call :meth:`Routing.check_evaluation` before a holdout run and :func:`row_usable` per row; until
then ``ih doctor`` reports unpinned ids as a warning. Tracked in PROGRESS open issues.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from intelligence_harness.core.canonical import digest

# Dated snapshot forms per provider. Ollama tags can be re-pointed, so no Ollama id is pinned by its name.
DATED = {
    "anthropic": re.compile(r"-(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$"),
    "openai": re.compile(r"-(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"),
}
PROVIDERS = frozenset({"anthropic", "openai", "ollama"})


class RoutingError(ValueError):
    pass


@dataclass(frozen=True)
class Route:
    tier: str
    provider: str
    model: str


@dataclass(frozen=True)
class Routing:
    tiers: Mapping[str, Route]
    policies: Mapping[str, Mapping[str, Any]]
    pinned: Mapping[str, frozenset[str]]
    digest: str

    def resolve(self, policy: str) -> Route:
        spec = self.policies.get(policy) or self.policies.get("default")
        if spec is None:
            raise RoutingError(f"no routing policy {policy!r} and no default")
        return self.tiers[str(spec["tier"])]

    def is_pinned(self, route: Route) -> bool:
        if "latest" in route.model:
            return False
        dated = DATED.get(route.provider)
        if dated is not None and dated.search(route.model):
            return True
        return route.model in self.pinned.get(route.provider, frozenset())

    def unpinned(self) -> list[Route]:
        return [r for r in self.tiers.values() if not self.is_pinned(r)]

    def check_evaluation(self) -> None:
        """Refuse an evaluation run whose routing uses an id that is not a pinned snapshot."""
        bad = self.unpinned()
        if bad:
            names = ", ".join(f"{r.tier}={r.provider}/{r.model}" for r in bad)
            raise RoutingError(f"evaluation runs need pinned snapshot ids; not pinned: {names}")


def row_usable(route: Route, returned_model: str | None) -> bool:
    """An evaluation result row counts only if the provider says the routed model answered (docs/09 §4)."""
    return returned_model is not None and returned_model == route.model


def _parse(raw: Mapping[str, Any]) -> Routing:
    if raw.get("schema_version") != "0.1":
        raise RoutingError("routing: schema_version must be '0.1'")
    tiers: dict[str, Route] = {}
    for name, spec in (raw.get("tiers") or {}).items():
        if not isinstance(spec, dict):
            raise RoutingError(f"routing: tier {name} must be a mapping with provider and model")
        provider, model = spec.get("provider"), spec.get("model")
        if provider not in PROVIDERS:
            raise RoutingError(f"routing: tier {name}: unknown provider {provider!r}")
        if not isinstance(model, str) or not model or "<" in model:
            raise RoutingError(f"routing: tier {name}: model id missing or a placeholder")
        tiers[name] = Route(tier=name, provider=provider, model=model)
    if not tiers:
        raise RoutingError("routing: no tiers")
    policies = dict(raw.get("policies") or {})
    for name, spec in policies.items():
        if not isinstance(spec, dict) or spec.get("tier") not in tiers:
            raise RoutingError(f"routing: policy {name} names unknown tier {spec.get('tier')!r}")
    pinned: dict[str, frozenset[str]] = {}
    for provider, spec in (raw.get("pinned_snapshots") or {}).items():
        if not isinstance(spec, dict) or not isinstance(spec.get("source"), str) or not spec["source"]:
            raise RoutingError(f"routing: pinned_snapshots.{provider} needs a source")
        pinned[provider] = frozenset(str(x) for x in spec.get("ids") or [])
    return Routing(tiers=tiers, policies=policies, pinned=pinned, digest=digest(dict(raw)))


def load_routing(path: Path | None = None) -> Routing:
    if path is None:
        text = resources.files("intelligence_harness.config").joinpath("routing.yaml").read_text(encoding="utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    if not isinstance(raw, dict):
        raise RoutingError("routing: not a mapping")
    return _parse(raw)
