"""Canonical JSON and digests.

Canonical form: UTF-8, keys sorted, no insignificant whitespace, non-ASCII kept
as-is, floats rejected unless they are integral (money is integer micro-dollars
inside the runtime). This is a deliberately small subset of RFC 8785 that is
unambiguous for the values the runtime hashes.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

DIGEST_PREFIX = "sha256:"


class CanonicalizationError(ValueError):
    """Raised when a value has no single canonical encoding under our rules."""


def _check(value: Any) -> None:
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise CanonicalizationError(f"non-integral float {value!r} cannot be canonicalized; use integers")
    elif isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalizationError(f"object key {k!r} is not a string")
            _check(v)
    elif isinstance(value, list | tuple):
        for v in value:
            _check(v)
    elif value is None or isinstance(value, bool | int | str):
        return
    else:
        raise CanonicalizationError(f"unsupported type {type(value).__name__}")


def canonical_json(value: Any) -> bytes:
    """Return the canonical UTF-8 encoding of ``value``."""
    _check(value)
    normalized = _normalize(value)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _normalize(value: Any) -> Any:
    if isinstance(value, float):
        return int(value)
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_normalize(v) for v in value]
    return value


def sha256_bytes(data: bytes) -> str:
    """Return ``sha256:<hex>`` for raw bytes."""
    return DIGEST_PREFIX + hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    """Return ``sha256:<hex>`` of the canonical JSON encoding of ``value``."""
    return sha256_bytes(canonical_json(value))
