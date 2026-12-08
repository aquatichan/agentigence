"""Package catalogue: load first-party and third-party packages, pinned by the lockfile (ADR-029 §2).

A package is loaded only if its manifest is schema-valid, its requested grants are within its role's contract,
it is pinned in the lockfile, and its recomputed digest equals the pin (T-PKG-1, T-PKG-3, T-PKG-4). Every
problem is reported, not just the first. A manifest is a declaration, never a security boundary (docs/10 §2).
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from functools import cache
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from intelligence_harness.core import schemas
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.core.paths import catalogue_dir, lockfile_path, spec_dir

NULL_DIGEST = "sha256:" + "0" * 64
MANIFEST = "agentigence.json"
WORKFLOW_SUFFIX = ".workflow.json"
_SKIP_DIRS = frozenset({"__pycache__"})
# Role-contract grant words (spec/data/roles.json) -> manifest effects. read_artifact is the run's own inputs
# and needs no grant; it is not a manifest effect.
_GRANT_WORDS = {"model_call", "read_source", "public_search", "write_artifact", "execute_sandboxed", "network_egress"}


class PackageError(ValueError):
    """A package failed to load. ``problems`` lists every reason."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Package:
    id: str
    version: str
    type: str
    root: Path
    manifest: dict[str, Any]
    digest: str
    contracts: dict[str, dict[str, Any]] = field(default_factory=dict)
    prompt_bytes: bytes | None = None  # read once, from the same bytes the digest was computed over (review M2)

    @property
    def execution(self) -> dict[str, Any]:
        return dict(self.manifest["execution"])

    @property
    def prompt(self) -> str:
        """The package prompt (declarative packages), as read when the package was loaded and digested. Later
        edits to the file on disk are never used: a changed file only loads through a fresh, failing load."""
        if self.prompt_bytes is None:
            raise PackageError([f"{self.id} has no prompt (it is not a declarative package)"])
        return self.prompt_bytes.decode("utf-8")

    def contract(self, predicate: str) -> dict[str, Any]:
        if predicate not in self.contracts:
            raise KeyError(f"{self.id} provides no contract for {predicate}")
        return self.contracts[predicate]

    def grants(self) -> list[dict[str, Any]]:
        return [dict(g) for g in self.manifest.get("requested_grants", [])]


def _read_all(root: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_dir() or any(part in _SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def _files(root: Path) -> dict[str, str]:
    return {rel: sha256_bytes(data) for rel, data in _read_all(root).items()}


FIRST_PARTY = "intelligence_harness"


def _imports(module: str, path: Path) -> set[str]:
    """First-party modules ``module`` imports, read from its source (the module itself is not imported)."""
    tree = ast.parse(path.read_bytes(), filename=str(path))
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                parent = ".".join([*base, node.module] if node.module else base)
            else:
                parent = node.module or ""
            out.add(parent)
            out.update(f"{parent}.{a.name}" for a in node.names)  # ``from pkg import mod`` imports a module
    return {m for m in out if m == FIRST_PARTY or m.startswith(FIRST_PARTY + ".")}


def module_closure(entry: str) -> dict[str, str]:
    """``{module: sha256}`` for ``entry`` and every first-party module in its import closure (ADR-030 §9).

    Imports are read from source, not executed, but ``find_spec`` on a dotted name imports its parent packages
    (so their ``__init__`` runs). Names that are not modules (``from pkg import function``) are skipped. Parent
    packages' ``__init__`` files are included, because importing a submodule runs them.
    """
    seen: dict[str, str] = {}
    todo = [entry]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        try:
            spec = find_spec(name)
        except (ImportError, ValueError):
            spec = None
        if spec is None or spec.origin is None or not spec.origin.endswith(".py"):
            continue
        path = Path(spec.origin)
        seen[name] = sha256_bytes(path.read_bytes())
        parts = name.split(".")
        todo += [".".join(parts[:i]) for i in range(1, len(parts))]
        todo += sorted(_imports(name, path) - seen.keys())
    return dict(sorted(seen.items()))


def _entry_digest(manifest: dict[str, Any]) -> str | None:
    execution = manifest.get("execution") or {}
    if execution.get("kind") != "deterministic_python":
        return None
    entry = str(execution.get("entry", ""))
    if find_spec(entry) is None:
        raise PackageError([f"entry module {entry} not found"])
    return sha256_bytes(canonical_json(module_closure(entry)))


def policies_digest() -> str:
    """Digest of ``{policy_id: policy_digest}`` over every gate policy shipped in ``policies/`` (ADR-030 §9)."""
    from importlib import resources

    from intelligence_harness.gates.engine import load_policy, policy_digest

    names = sorted(
        f.name.removesuffix(".json")
        for f in resources.files("intelligence_harness.policies").iterdir()
        if f.name.endswith(".json")
    )
    return sha256_bytes(canonical_json({n: policy_digest(load_policy(n)) for n in names}))


def python_lock_digest() -> str:
    """sha256 of ``uv.lock`` in a source checkout; the null digest when there is none (an installed wheel)."""
    try:
        path = spec_dir().parent / "uv.lock"
    except FileNotFoundError:
        return NULL_DIGEST
    return sha256_bytes(path.read_bytes()) if path.is_file() else NULL_DIGEST


def package_digest(root: Path) -> str:
    """sha256 over every file in the package and, for deterministic Python packages, the entry module and its
    first-party import closure (ADR-030 §9).

    A workflow package is pinned by its workflow file's bytes, which is what the controller compiles and stores
    (H04). Its manifest is validated on load but not pinned (ADR-029 §2).
    """
    return _digest_of(root, _read_all(root))


def _digest_of(root: Path, blobs: dict[str, bytes]) -> str:
    manifest = json.loads(blobs[MANIFEST]) if MANIFEST in blobs else {}
    if manifest.get("package", {}).get("type") == "workflow":
        files = sorted(root.glob(f"*{WORKFLOW_SUFFIX}"))
        if len(files) != 1:
            raise PackageError([f"{root.name}: a workflow package holds exactly one {WORKFLOW_SUFFIX} file"])
        return sha256_bytes(blobs[files[0].name])
    digests = {rel: sha256_bytes(data) for rel, data in blobs.items()}
    return sha256_bytes(canonical_json({"files": digests, "entry": _entry_digest(manifest)}))


@cache
def _role_grants() -> dict[str, frozenset[str]]:
    roles = json.loads((spec_dir() / "data" / "roles.json").read_text(encoding="utf-8"))
    out: dict[str, frozenset[str]] = {}
    for role in roles:
        words = {re.split(r"[\s(]", g, maxsplit=1)[0] for g in role.get("grants", [])}
        out[role["role_id"]] = frozenset(words & _GRANT_WORDS)
    return out


def role_grant_problems(package: Package, role_id: str) -> list[str]:
    """A node's package may not request a grant its role's contract does not list (docs/03; ADR-029 §2)."""
    allowed = _role_grants().get(role_id)
    if allowed is None:
        return [f"unknown role {role_id}"]
    return [
        f"{package.id} requests {g['effect']}, outside role {role_id}'s contract"
        for g in package.grants()
        if g["effect"] not in allowed
    ]


def _check_manifest(manifest: Any, root: Path) -> list[str]:
    problems = [f"manifest: {e}" for e in schemas.errors("package-manifest", manifest)]
    if problems:
        return problems
    for rel in manifest.get("provides", []):
        if not (root / rel).is_file():
            problems.append(f"provides {rel}, which is missing")
    entry = manifest["execution"]["entry"]
    if manifest["execution"]["kind"] == "declarative_prompt" and not (root / entry).is_file():
        problems.append(f"entry {entry} is missing")
    return problems


def read_manifest(root: Path) -> dict[str, Any]:
    path = root / MANIFEST
    if not path.is_file():
        raise PackageError([f"{root.name}: no {MANIFEST}"])
    try:
        manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PackageError([f"{root.name}: {MANIFEST} is not JSON: {exc}"]) from exc
    return manifest


def load_unpinned(root: Path) -> Package:
    """Validate a package directory without the lockfile (``ih pkg conform``, ``ih pkg lock``).

    Every file is read once; the manifest, contracts, prompt and digest all come from those same bytes."""
    read_manifest(root)  # clear errors for a missing or malformed manifest
    blobs = _read_all(root)
    manifest: dict[str, Any] = json.loads(blobs[MANIFEST])
    problems = _check_manifest(manifest, root)
    if problems:
        raise PackageError([f"{root.name}: {p}" for p in problems])
    contracts: dict[str, dict[str, Any]] = {}
    for rel in manifest.get("provides", []):
        if rel not in blobs:
            raise PackageError([f"{root.name}: provides {rel}, which is missing"])
        contract = json.loads(blobs[rel])
        errs = schemas.errors("capability-contract", contract)
        if errs:
            raise PackageError([f"{root.name}/{rel}: {e}" for e in errs])
        contracts[contract["predicate"]] = contract
    info = manifest["package"]
    prompt = None
    if manifest["execution"]["kind"] == "declarative_prompt":
        prompt = blobs.get(str(manifest["execution"]["entry"]))
    return Package(
        id=info["id"],
        version=info["version"],
        type=info["type"],
        root=root,
        manifest=manifest,
        digest=_digest_of(root, blobs),
        contracts=contracts,
        prompt_bytes=prompt,
    )


@dataclass(frozen=True)
class Lock:
    raw: dict[str, Any]
    digest: str

    def pin(self, package_id: str, version: str) -> str | None:
        for p in self.raw["packages"]:
            if p["id"] == package_id and p["version"] == version:
                return str(p["digest"])
        return None


def parse_lock(data: bytes) -> Lock:
    try:
        raw = json.loads(data)
    except json.JSONDecodeError as exc:
        raise PackageError([f"lockfile is not JSON: {exc}"]) from exc
    errs = schemas.errors("lockfile", raw)
    if errs:
        raise PackageError([f"lockfile: {e}" for e in errs])
    return Lock(raw, sha256_bytes(data))


class Catalogue:
    """Packages by id, each verified against the lockfile when loaded."""

    def __init__(self, root: Path | None = None, lock_bytes: bytes | None = None) -> None:
        self.root = Path(root) if root is not None else catalogue_dir()
        self.lock_bytes = lock_bytes if lock_bytes is not None else lockfile_path().read_bytes()
        self.lock = parse_lock(self.lock_bytes)
        self._dirs = self._index()
        self._loaded: dict[tuple[str, str], Package] = {}

    def _index(self) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for manifest in sorted(self.root.glob(f"*/*/{MANIFEST}")):
            try:
                pid = json.loads(manifest.read_text(encoding="utf-8"))["package"]["id"]
            except (json.JSONDecodeError, KeyError, TypeError):
                continue  # reported if anything asks for it
            out[str(pid)] = manifest.parent
        return out

    def load(self, package_id: str, version: str) -> Package:
        key = (package_id, version)
        if key in self._loaded:
            return self._loaded[key]
        problems: list[str] = []
        pin = self.lock.pin(package_id, version)
        if pin is None:
            problems.append(f"{package_id}@{version} is not in the lockfile")
        root = self._dirs.get(package_id)
        if root is None:
            raise PackageError([*problems, f"{package_id} is not in the catalogue at {self.root}"])
        try:
            pkg = load_unpinned(root)
        except PackageError as exc:
            raise PackageError([*problems, *exc.problems]) from exc
        if pkg.version != version:
            problems.append(f"{package_id} in the catalogue is {pkg.version}, not {version}")
        if pin is not None and pkg.digest != pin:
            problems.append(f"{package_id}@{version} bytes digest {pkg.digest} differ from the lockfile pin {pin}")
        if problems:
            raise PackageError(problems)
        self._loaded[key] = pkg
        return pkg

    def verified(self, package_id: str, digest: str) -> Package:
        """The package a task names, by id and pinned digest (the worker host's load, T-PKG-4)."""
        versions = [p["version"] for p in self.lock.raw["packages"] if p["id"] == package_id and p["digest"] == digest]
        if not versions:
            raise PackageError([f"{package_id} at {digest} is not pinned in the lockfile"])
        return self.load(package_id, str(versions[0]))

    def workflow_bytes(self, workflow_id: str, version: str) -> bytes:
        """The workflow file of a workflow package, after the package itself verifies."""
        pkg = self.load(workflow_id, version)
        (path,) = sorted(pkg.root.glob(f"*{WORKFLOW_SUFFIX}"))
        return path.read_bytes()


def build_lock(root: Path | None = None, *, generated_at: str = "2026-12-07T00:00:00Z") -> tuple[bytes, list[Path]]:
    """Recompute every digest: packages first, then write them into each workflow, then pin the workflows.

    Returns the lockfile bytes and the workflow files that were rewritten (``ih pkg lock``).
    """
    root = Path(root) if root is not None else catalogue_dir()
    dirs = sorted(p.parent for p in root.glob(f"*/*/{MANIFEST}"))
    pins: dict[tuple[str, str], str] = {}
    workflows: list[Path] = []
    for d in dirs:
        manifest = read_manifest(d)
        if manifest["package"]["type"] == "workflow":
            workflows.append(d)
            continue
        pkg = load_unpinned(d)
        pins[(pkg.id, pkg.version)] = pkg.digest
    rewritten: list[Path] = []
    for d in workflows:
        (wf_path,) = sorted(d.glob(f"*{WORKFLOW_SUFFIX}"))
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        for node in wf["nodes"]:
            ref = node.get("package")
            if ref is None:
                continue
            key = (ref["id"], ref["version"])
            if key not in pins:
                raise PackageError([f"workflow {wf['workflow_id']} names {key[0]}@{key[1]}, not in the catalogue"])
            ref["digest"] = pins[key]
        text = json.dumps(wf, indent=1, ensure_ascii=False) + "\n"
        if wf_path.read_text(encoding="utf-8") != text:
            wf_path.write_text(text, encoding="utf-8")
            rewritten.append(wf_path)
        pkg = load_unpinned(d)
        pins[(pkg.id, pkg.version)] = pkg.digest
        if (wf["workflow_id"], wf["version"]) != (pkg.id, pkg.version):
            raise PackageError([f"{d.name}: workflow id/version differ from the package's"])
    lock = {
        "schema_version": "0.1",
        "generated_at": generated_at,
        "packages": [{"id": i, "version": v, "digest": dg} for (i, v), dg in sorted(pins.items())],
        "python_lock_digest": python_lock_digest(),
        "policy_digest": policies_digest(),
    }
    return (json.dumps(lock, indent=2, sort_keys=True) + "\n").encode("utf-8"), rewritten
