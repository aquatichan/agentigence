"""JSON Schema validation against spec/schemas (Draft 2020-12).

The schemas are the interface contract. Pydantic models are generated from
them for typed code; this module validates raw JSON with the schemas
themselves, so a drift between the two shows up in tests.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from .paths import schema_dir


@cache
def _load_all() -> tuple[dict[str, dict[str, Any]], Registry]:
    schemas: dict[str, dict[str, Any]] = {}
    registry: Registry = Registry()
    for path in sorted(schema_dir().glob("*.schema.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        stem = path.name.removesuffix(".schema.json")
        schemas[stem] = doc
        resource = Resource.from_contents(doc)
        registry = registry.with_resource(path.name, resource)
        if "$id" in doc:
            registry = registry.with_resource(doc["$id"], resource)
    return schemas, registry


def schema_names() -> list[str]:
    return sorted(_load_all()[0])


def validator(name: str) -> Draft202012Validator:
    schemas, registry = _load_all()
    return Draft202012Validator(schemas[name], registry=registry)


def validate(name: str, instance: Any) -> None:
    """Raise ``jsonschema.ValidationError`` if ``instance`` does not match schema ``name``."""
    validator(name).validate(instance)


def errors(name: str, instance: Any) -> list[str]:
    return [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator(name).iter_errors(instance)
    ]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
