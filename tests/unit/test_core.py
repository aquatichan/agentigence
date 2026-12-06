from __future__ import annotations

import pytest

from intelligence_harness.core.canonical import CanonicalizationError, canonical_json, digest
from intelligence_harness.core.ids import is_typed_id, new_id, ulid


def test_canonical_json_sorts_and_compacts() -> None:
    assert canonical_json({"b": 1, "a": [True, None, "é"]}) == '{"a":[true,null,"é"],"b":1}'.encode()


def test_canonical_json_rejects_fractional_floats() -> None:
    with pytest.raises(CanonicalizationError):
        canonical_json({"cost": 0.1})
    assert canonical_json({"n": 2.0}) == b'{"n":2}'


def test_canonical_json_rejects_non_string_keys() -> None:
    with pytest.raises(CanonicalizationError):
        canonical_json({1: "x"})


def test_digest_is_order_independent() -> None:
    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})
    assert digest({"a": 1}).startswith("sha256:") and len(digest({"a": 1})) == 71


def test_ulids_are_unique_and_monotonic() -> None:
    ids = [ulid(now_ms=1_700_000_000_000) for _ in range(1000)]
    assert len(set(ids)) == 1000
    assert ids == sorted(ids)


def test_typed_ids_match_schema_pattern() -> None:
    rid = new_id("run")
    assert is_typed_id(rid, "run")
    assert not is_typed_id(rid, "claim")
    with pytest.raises(ValueError):
        new_id("Bad-Kind")
