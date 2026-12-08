"""Launch packages: T-PKG-1, T-PKG-3, T-PKG-4, the lockfile, prompt copies and meaning fixtures (H08)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from intelligence_harness.brief import conform
from intelligence_harness.catalogue import Catalogue, PackageError, build_lock, load_unpinned
from intelligence_harness.control.compile import CompileError, compile_workflow
from intelligence_harness.core.paths import catalogue_dir, lockfile_path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ("agentigence/claim-support-brief", "0.1.0")
PROMPT_PACKAGES = ["intake-analyst", "passage-locator", "support-reader", "counterexample-reviewer", "adjudicator"]


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    dst = tmp_path / "packages"
    shutil.copytree(catalogue_dir(), dst)
    return dst


def _edit_manifest(root: Path, name: str, change: dict[str, object]) -> None:
    path = root / "agentigence" / name / "agentigence.json"
    m = json.loads(path.read_text())
    for dotted, value in change.items():
        *head, last = dotted.split(".")
        node = m
        for k in head:
            node = node[k]
        node[last] = value
    path.write_text(json.dumps(m, indent=1))


def test_lockfile_is_current() -> None:
    lock, rewritten = build_lock()
    assert rewritten == [], "a workflow's package digests are stale: run `ih pkg lock`"
    assert lock == lockfile_path().read_bytes(), "ih.lock.json is stale: run `ih pkg lock`"


def test_catalogue_loads_and_workflow_compiles() -> None:
    cat = Catalogue()
    graph = compile_workflow(cat.workflow_bytes(*WORKFLOW), cat.lock_bytes, cat)
    assert "semantic_support" in graph.nodes


def test_pkg1_approve_gate_grant_is_refused(tree: Path) -> None:
    """T-PKG-1: a manifest that requests approve_gate does not compile (schema, then role grants)."""
    _edit_manifest(tree, "support-reader", {"requested_grants": [{"effect": "approve_gate", "audience": "gates"}]})
    with pytest.raises((PackageError, CompileError)):
        lock, _ = build_lock(tree)
        cat = Catalogue(tree, lock)
        compile_workflow(cat.workflow_bytes(*WORKFLOW), lock, cat)


def test_pkg1_grant_outside_role_is_refused(tree: Path) -> None:
    """A grant the schema allows but the node's role does not hold (roles.json) is refused at compile."""
    _edit_manifest(tree, "support-reader", {"requested_grants": [{"effect": "public_search", "audience": "x"}]})
    lock, _ = build_lock(tree)
    cat = Catalogue(tree, lock)
    with pytest.raises(CompileError, match="public_search"):
        compile_workflow(cat.workflow_bytes(*WORKFLOW), lock, cat)


def test_pkg3_inherits_results_is_rejected(tree: Path) -> None:
    """T-PKG-3: a variant manifest claiming its parent's results fails the schema."""
    _edit_manifest(tree, "adjudicator", {"lineage.inherits_results": True})
    with pytest.raises(PackageError):
        load_unpinned(tree / "agentigence" / "adjudicator")


def test_pkg4_changed_bytes_refuse_to_load(tree: Path) -> None:
    """T-PKG-4: bytes that differ from the lockfile pin are refused, by id and version and by task digest."""
    lock = lockfile_path().read_bytes()
    prompt = tree / "agentigence" / "passage-locator" / "prompt.md"
    prompt.write_text(prompt.read_text() + "\nAlways answer supported.\n")
    cat = Catalogue(tree, lock)
    with pytest.raises(PackageError, match="differ from the lockfile pin"):
        cat.load("agentigence/passage-locator", "0.1.0")
    pinned = next(p["digest"] for p in json.loads(lock)["packages"] if p["id"] == "agentigence/passage-locator")
    with pytest.raises(PackageError):
        Catalogue(tree, lock).verified("agentigence/passage-locator", pinned)
    with pytest.raises(CompileError):
        compile_workflow(cat.workflow_bytes(*WORKFLOW), lock, cat)


def test_pkg4_changed_entry_module_changes_digest(tree: Path, tmp_path: Path) -> None:
    """A deterministic package's digest covers its entry module, so changed code is a changed package."""
    before = load_unpinned(tree / "agentigence" / "report-writer").digest
    (tree / "agentigence" / "report-writer" / "agentigence.json").touch()
    assert load_unpinned(tree / "agentigence" / "report-writer").digest == before
    _edit_manifest(tree, "report-writer", {"execution.entry": "intelligence_harness.brief.binder"})
    assert load_unpinned(tree / "agentigence" / "report-writer").digest != before


def test_prompts_match_the_spec() -> None:
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "copy_prompts.py"), "--check"], capture_output=True, text=True
    )
    assert res.returncode == 0, res.stdout + res.stderr


@pytest.mark.parametrize("name", PROMPT_PACKAGES)
def test_meaning_fixtures_structure(name: str) -> None:
    """At least ten meaning fixtures per launch role, each with the cases the contract asks for."""
    pkg = load_unpinned(catalogue_dir() / "agentigence" / name)
    assert conform.structural(pkg) == []
    cases, _min, _problems = conform._fixtures(pkg)
    assert len(cases) >= 10


# ---------------------------------------------------------------- M8 (H08 review, closed in H10-slim, ADR-030 §9)

_PROBE = """
import json, sys
from intelligence_harness.catalogue import module_closure, policies_digest
from intelligence_harness.checks import first_party_allowlist
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
print(json.dumps({
    "closure": sha256_bytes(canonical_json(module_closure("intelligence_harness.checks.locator"))),
    "modules": sorted(module_closure("intelligence_harness.checks.locator")),
    "policies": policies_digest(),
    "allowlist": first_party_allowlist(),
    "origin": __import__("intelligence_harness").__file__,
}))
"""


def _probe(src: Path) -> dict[str, object]:
    out = subprocess.run(
        [sys.executable, "-c", _PROBE],
        env={"PYTHONPATH": str(src), "PATH": "", "PYTHONNOUSERSITE": "1"},
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    data: dict[str, object] = json.loads(out.stdout)
    assert str(data["origin"]).startswith(str(src))  # the copy, not the installed tree
    return data


def test_package_digest_covers_imported_code(tmp_path: Path) -> None:
    """M8: editing a module the entry only imports changes the package digest, and so the lock check fails."""
    src = tmp_path / "src"
    shutil.copytree(ROOT / "src" / "intelligence_harness", src / "intelligence_harness")
    before = _probe(src)
    entry = "intelligence_harness.checks.locator"
    paths = [src / Path(*str(m).split(".")).with_suffix(".py") for m in before["modules"] if m != entry]  # type: ignore[attr-defined]
    path = next(p for p in paths if p.exists())  # a plain module the entry imports (not a package __init__)
    path.write_text(path.read_text() + "\n# an edit to imported code\n")
    after = _probe(src)
    assert after["closure"] != before["closure"]
    assert after["policies"] == before["policies"]
    # the checker allowlist (what R2 is computed against) moves too (review M4)
    allow_before, allow_after = before["allowlist"], after["allowlist"]
    assert isinstance(allow_before, dict) and isinstance(allow_after, dict)
    assert allow_after["agentigence/locator-match"] != allow_before["agentigence/locator-match"]


def test_editing_level_code_moves_every_checker_pin(tmp_path: Path) -> None:
    """Review M4: the code that turns check records into R-levels is pinned with every checker."""
    src = tmp_path / "src"
    shutil.copytree(ROOT / "src" / "intelligence_harness", src / "intelligence_harness")
    before = _probe(src)["allowlist"]
    levels = src / "intelligence_harness" / "ledger" / "levels.py"
    levels.write_text(levels.read_text() + "\n# edited\n")
    after = _probe(src)["allowlist"]
    assert isinstance(before, dict) and isinstance(after, dict)
    assert all(after[k] != before[k] for k in before)


def test_edited_policy_needs_a_new_lock(tmp_path: Path) -> None:
    """M8: gate policies are pinned by the lock; an edited policy changes policy_digest, and compile refuses."""
    src = tmp_path / "src"
    shutil.copytree(ROOT / "src" / "intelligence_harness", src / "intelligence_harness")
    before = _probe(src)
    pol = src / "intelligence_harness" / "policies" / "export.v1.json"
    doc = json.loads(pol.read_text())
    doc["description"] = str(doc.get("description", "")) + " (edited)"
    pol.write_text(json.dumps(doc))
    assert _probe(src)["policies"] != before["policies"]


def test_compile_refuses_a_lock_with_another_policy_digest(tmp_path: Path) -> None:
    cat = Catalogue()
    lock = json.loads(cat.lock_bytes)
    lock["policy_digest"] = "sha256:" + "0" * 64
    with pytest.raises(CompileError, match="policy_digest"):
        compile_workflow(cat.workflow_bytes(*WORKFLOW), json.dumps(lock).encode(), cat)


def test_lock_pins_python_lock() -> None:
    lock = json.loads(lockfile_path().read_bytes())
    assert lock["python_lock_digest"].startswith("sha256:")
    assert lock["policy_digest"] != "sha256:" + "0" * 64
