"""Schema round-trip: every spec example validates and survives model parse -> dump.

Acceptance: H01 "schema round-trip test". Also covers workflows, package
manifests, capability contracts and the 55 role records, since later handoffs
load all of them through these models.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from intelligence_harness.core import schemas
from intelligence_harness.core.paths import spec_dir
from intelligence_harness.core.types import MODELS_BY_SCHEMA

SPEC = spec_dir()


def _cases() -> list[tuple[str, Path]]:
    cases = [
        (p.name.removesuffix(".example.json"), p)
        for p in sorted((SPEC / "examples" / "instances").glob("*.example.json"))
    ]
    cases += [("workflow", p) for p in sorted((SPEC / "workflows").glob("*.workflow.json"))]
    pkg = SPEC / "examples" / "packages" / "passage-locator"
    cases += [("package-manifest", p) for p in sorted(pkg.glob("*agentigence.json"))]
    cases += [("capability-contract", p) for p in sorted(pkg.glob("contract.*.json"))]
    return cases


CASES = _cases()


def _roundtrip(schema: str, instance: Any) -> Any:
    model = MODELS_BY_SCHEMA[schema].model_validate(instance)
    return model.model_dump(mode="json", by_alias=True, exclude_unset=True)


def test_every_schema_is_valid_2020_12() -> None:
    for name in schemas.schema_names():
        Draft202012Validator.check_schema(schemas.validator(name).schema)


def test_every_schema_except_common_has_a_model() -> None:
    assert set(schemas.schema_names()) - {"common"} == set(MODELS_BY_SCHEMA)


def test_cases_found() -> None:
    # 8 examples + 5 workflows + 2 manifests + 1 contract in the spec at H01 time
    assert len(CASES) >= 16


@pytest.mark.parametrize(("schema", "path"), CASES, ids=[str(p.relative_to(SPEC)) for _, p in CASES])
def test_instance_roundtrips(schema: str, path: Path) -> None:
    original = json.loads(path.read_text(encoding="utf-8"))
    assert schemas.errors(schema, original) == []
    dumped = _roundtrip(schema, original)
    assert schemas.errors(schema, dumped) == []
    assert dumped == original


def test_role_records_roundtrip() -> None:
    roles = json.loads((SPEC / "data" / "roles.json").read_text(encoding="utf-8"))
    records = roles if isinstance(roles, list) else roles["roles"]
    assert len(records) == 55
    for record in records:
        assert schemas.errors("role-contract", record) == []
        assert _roundtrip("role-contract", record) == record


def test_models_reject_unknown_fields() -> None:
    """Invariants I1/I2 rely on extra='forbid': a worker cannot smuggle fields through a model."""
    path = SPEC / "examples" / "instances" / "claim.example.json"
    claim = json.loads(path.read_text(encoding="utf-8"))
    claim["accepted"] = True
    assert schemas.errors("claim", claim)
    with pytest.raises(ValueError):
        MODELS_BY_SCHEMA["claim"].model_validate(claim)
