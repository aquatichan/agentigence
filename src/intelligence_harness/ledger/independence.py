"""How a review may be labelled (invariant I9, T-IND-1, T-IND-2).

"independent" needs all of: a separate reviewer whose identity the provider or
host reported (not the caller), a measured catch rate on withheld-fact
fixtures, a fresh context, and no sight of the executor's conclusions. Anything
less is a "second reader". No reviewer at all is a "self-check".
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .records import ReviewRecord

TRUSTED_IDENTITY = frozenset({"provider-reported", "host-attested"})


def _identity_ok(identity: Mapping[str, Any] | None) -> bool:
    return bool(identity) and identity is not None and identity.get("identity_source") in TRUSTED_IDENTITY


def label(review: ReviewRecord) -> str:
    if review.deterministic and review.writer == "controller":
        return "deterministic check"
    ind = review.independence
    reviewer = ind.get("reviewer")
    if not reviewer:
        return "self-check"
    if ind.get("measured_catch_rate") is None:
        return "second reader"
    if not (_identity_ok(reviewer) and _identity_ok(ind.get("executor"))):
        return "second reader"
    if not ind.get("fresh_context") or ind.get("saw_executor_conclusions"):
        return "second reader"
    return "independent"
