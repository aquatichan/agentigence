"""Typed ULIDs: ``<kind>_<26 Crockford base32 chars>``, e.g. ``claim_01J...``.

Implemented here (about 40 lines) instead of adding a dependency. Monotonic
within a process: two ids minted in the same millisecond still sort in mint
order, as the ULID spec recommends.
"""

from __future__ import annotations

import re
import secrets
import threading
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_KIND = re.compile(r"^[a-z][a-z0-9_]*$")
TYPED_ID = re.compile(r"^[a-z][a-z0-9_]*_[0-9A-HJKMNP-TV-Z]{26}$")

_lock = threading.Lock()
_last_ms = -1
_last_rand = 0


def _encode(value: int, length: int) -> str:
    out = []
    for _ in range(length):
        out.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def ulid(now_ms: int | None = None) -> str:
    """Return a 26-character ULID string."""
    global _last_ms, _last_rand
    ms = int(time.time() * 1000) if now_ms is None else now_ms
    if ms < 0 or ms >= 1 << 48:
        raise ValueError("timestamp out of ULID range")
    with _lock:
        if ms <= _last_ms:
            ms = _last_ms
            rand = _last_rand + 1
            if rand >= 1 << 80:
                raise OverflowError("ULID randomness exhausted within one millisecond")
        else:
            rand = secrets.randbits(80)
        _last_ms, _last_rand = ms, rand
    return _encode(ms, 10) + _encode(rand, 16)


def new_id(kind: str) -> str:
    """Return a typed id such as ``run_01JABC...``."""
    if not _KIND.match(kind):
        raise ValueError(f"invalid id kind {kind!r}")
    return f"{kind}_{ulid()}"


def is_typed_id(value: str, kind: str | None = None) -> bool:
    if not TYPED_ID.match(value):
        return False
    return kind is None or value.rsplit("_", 1)[0] == kind
