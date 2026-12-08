"""First-party deterministic checkers (H06). Their package digests form the controller's checker allowlist."""

from __future__ import annotations

import json
from importlib import resources
from importlib.util import find_spec

from intelligence_harness.core.canonical import canonical_json, digest, sha256_bytes

_PACKAGES = ("locator-match", "numeric-unit-edition", "source-existence")


# The code that turns check records into R-levels and support statuses; it is pinned with every checker.
LEVEL_CODE = ("intelligence_harness.ledger.levels", "intelligence_harness.ledger.support")


def _code(module: str) -> dict[str, str]:
    from intelligence_harness.catalogue import module_closure

    if find_spec(module) is None:
        raise RuntimeError(f"checker entry {module} not found")
    out: dict[str, str] = {}
    for m in (module, *LEVEL_CODE):
        out.update(module_closure(m))
    return dict(sorted(out.items()))


def package_digest(manifest: dict[str, object]) -> str:
    """Digest of the manifest and the code it runs: the entry's first-party import closure and the level code.
    Editing any of it changes the allowlist and revokes R2 (ADR-024 §7, ADR-030 §9, review M4)."""
    execution = manifest["execution"]
    assert isinstance(execution, dict)
    return digest({"manifest": manifest, "code": sha256_bytes(canonical_json(_code(str(execution["entry"]))))})


def first_party_allowlist() -> dict[str, str]:
    out: dict[str, str] = {}
    root = resources.files("intelligence_harness.packages")
    for name in _PACKAGES:
        manifest = json.loads(root.joinpath(name, "agentigence.json").read_text(encoding="utf-8"))
        out[manifest["package"]["id"]] = package_digest(manifest)
    # imported here because extract imports this module
    from intelligence_harness.retrieval.extract import EXTRACTOR_ID, extractor_digest

    out[EXTRACTOR_ID] = extractor_digest()  # R1 for derived sources (ADR-028 §3); never a check record's id
    return out
