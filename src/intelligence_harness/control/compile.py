"""Compile a workflow package against the lockfile into a fixed graph (docs/01 §4, §10).

The graph is fixed here. At run time the controller only expands nodes over
human-approved obligations; no model output can add a node or an edge (I1).

Fan-out rule: a node is *expanding* if it is an obligation node with a
predicate whose inputs include a human (approval) node. After approval it gets one
task per approved obligation whose predicate matches (and whose
``target_node``, if set, names it). Nodes downstream of an expanding node
inherit its keys, until a ``join`` node collapses them back to one task.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from intelligence_harness.core import schemas
from intelligence_harness.core.canonical import sha256_bytes

if TYPE_CHECKING:
    from intelligence_harness.catalogue import Catalogue

HARD_CONCURRENCY_CAP = 8
DEFAULT_CONCURRENCY = 3


class CompileError(ValueError):
    """The workflow or lockfile is invalid; exit code 2."""


def usd_to_micros(value: float | int) -> int:
    return round(float(value) * 1_000_000)


@dataclass(frozen=True)
class CompiledNode:
    id: str
    kind: str
    inputs: tuple[str, ...]  # upstream node ids (run inputs excluded)
    run_inputs: tuple[str, ...]  # names of input:<name> references
    package_id: str
    package_digest: str
    role_id: str | None
    predicate: str | None
    context_policy: str
    budget_usd_micros: int
    max_wall_seconds: int
    on_failure: str
    budget_class: Literal["work", "verification"]
    optional: bool
    enabled_by_default: bool
    human_ancestors: frozenset[str]
    expanding: bool
    keyed: bool  # one task per obligation key (expanding or downstream of one, before a join)

    @property
    def max_attempts(self) -> int:
        return 2 if self.on_failure == "retry_once" else 1


@dataclass(frozen=True)
class CompiledGraph:
    workflow_id: str
    version: str
    workflow_digest: str
    lock_digest: str
    nodes: dict[str, CompiledNode]
    order: tuple[str, ...]
    run_budget_usd_micros: int
    run_max_wall_seconds: int
    reserved_verification_fraction: float
    required_inputs: frozenset[str]
    optional_inputs: frozenset[str]
    gates: tuple[dict[str, Any], ...]
    raw: dict[str, Any] = field(repr=False, compare=False)

    def dependents(self, node_id: str) -> list[str]:
        return [n for n in self.order if node_id in self.nodes[n].inputs]


NULL_DIGEST = "sha256:" + "0" * 64
_NO_PACKAGE = {"id": "agentigence/controller", "version": "0.1.0", "digest": NULL_DIGEST}


def _lock_index(lock: dict[str, Any]) -> dict[tuple[str, str], str]:
    return {(p["id"], p["version"]): p["digest"] for p in lock["packages"]}


def compile_workflow(workflow_bytes: bytes, lock_bytes: bytes, catalogue: Catalogue | None = None) -> CompiledGraph:
    """Validate and compile. Raises CompileError with every problem found, not just the first.

    With a ``catalogue`` (new runs), every package a node names is also loaded: its manifest must be valid, its
    bytes must match the lockfile pin, and its requested grants must lie within the node's role contract
    (T-PKG-1/3/4, ADR-029 §2). Reloading a stored run compiles without one: its digests were verified at creation.
    """
    try:
        wf = json.loads(workflow_bytes)
        lock = json.loads(lock_bytes)
    except json.JSONDecodeError as exc:
        raise CompileError(f"invalid JSON: {exc}") from exc
    problems = [f"workflow: {e}" for e in schemas.errors("workflow", wf)]
    problems += [f"lockfile: {e}" for e in schemas.errors("lockfile", lock)]
    if problems:
        raise CompileError("; ".join(problems))

    pinned = _lock_index(lock)
    if catalogue is not None and sha256_bytes(catalogue.lock_bytes) != sha256_bytes(lock_bytes):
        problems.append("the catalogue was opened with a different lockfile")
    if catalogue is not None:
        from intelligence_harness.catalogue import policies_digest

        if lock.get("policy_digest") != policies_digest():  # ADR-030 §9: an edited gate policy needs a new lock
            problems.append("the lockfile's policy_digest does not match the gate policies; run `ih pkg lock`")
    wf_digest = sha256_bytes(workflow_bytes)
    wf_key = (wf["workflow_id"], wf["version"])
    if wf_key not in pinned:
        problems.append(f"workflow {wf_key[0]}@{wf_key[1]} is not in the lockfile")
    elif pinned[wf_key] != wf_digest:
        problems.append(f"workflow {wf_key[0]}@{wf_key[1]} digest {wf_digest} does not match lockfile {pinned[wf_key]}")

    declared_inputs = {i["name"]: i for i in wf["inputs"]}
    # ADR-017: nodes a gate reads default to the verification budget class.
    gate_inputs = {after for gate in wf["gates"] for after in gate["after"]}
    nodes: dict[str, CompiledNode] = {}
    order: list[str] = []
    for raw in wf["nodes"]:
        nid = raw["id"]
        if nid in nodes:
            problems.append(f"duplicate node id {nid}")
            continue
        upstream, run_inputs = [], []
        for ref in raw["inputs"]:
            if ref.startswith("input:"):
                name = ref.removeprefix("input:")
                if name not in declared_inputs:
                    problems.append(f"node {nid} reads undeclared input {name}")
                run_inputs.append(name)
            elif ref not in nodes:
                problems.append(f"node {nid} input {ref} is not an earlier node (cycle or dangling)")
            else:
                upstream.append(ref)
        pkg = raw.get("package") or _NO_PACKAGE
        if raw["kind"] in {"obligation", "deterministic"}:
            if "package" not in raw:
                problems.append(f"node {nid} ({raw['kind']}) has no package")
            else:
                key = (pkg["id"], pkg["version"])
                if key not in pinned:
                    problems.append(f"node {nid}: package {key[0]}@{key[1]} is not in the lockfile")
                elif pinned[key] != pkg["digest"]:
                    problems.append(f"node {nid}: package {key[0]}@{key[1]} digest differs from the lockfile")
                elif catalogue is not None:
                    problems += _catalogue_problems(catalogue, nid, raw, key)
        if raw["kind"] == "obligation" and not raw.get("predicate"):
            problems.append(f"obligation node {nid} has no predicate")
        human_anc: set[str] = set()
        for u in upstream:
            human_anc |= nodes[u].human_ancestors
            if nodes[u].kind == "human":
                human_anc.add(u)
        direct_human = any(nodes[u].kind == "human" for u in upstream)
        expanding = raw["kind"] == "obligation" and bool(raw.get("predicate")) and direct_human
        keyed_inputs = any(nodes[u].keyed for u in upstream)
        keyed = raw["kind"] != "join" and (expanding or keyed_inputs)
        if expanding and keyed_inputs:
            expanding = False  # inherits keys instead of expanding again
        context_policy = raw.get("context_policy", "not_applicable")
        budget_class: Literal["work", "verification"] = (
            "verification"
            if raw.get("budget_class", "") == "verification"
            or ("budget_class" not in raw and (context_policy == "zero_context" or nid in gate_inputs))
            else "work"
        )
        nodes[nid] = CompiledNode(
            id=nid,
            kind=raw["kind"],
            inputs=tuple(upstream),
            run_inputs=tuple(run_inputs),
            package_id=pkg["id"],
            package_digest=pkg["digest"],
            role_id=raw.get("role_id"),
            predicate=raw.get("predicate"),
            context_policy=context_policy,
            budget_usd_micros=usd_to_micros(raw["budget"]["max_cost_usd"]),
            max_wall_seconds=raw["budget"]["max_wall_seconds"],
            on_failure=raw["on_failure"],
            budget_class=budget_class,
            optional=bool(raw.get("optional", False)),
            enabled_by_default=bool(raw.get("enabled_by_default", True)),
            human_ancestors=frozenset(human_anc),
            expanding=expanding,
            keyed=keyed,
        )
        order.append(nid)
    for gate in wf["gates"]:
        for after in gate["after"]:
            if after not in nodes:
                problems.append(f"gate {gate['id']} follows unknown node {after}")
    for out in wf["outputs"]:
        if out not in nodes:
            problems.append(f"output {out} is not a node")
    budget = wf["run_budget"]
    node_total = sum(n.budget_usd_micros for n in nodes.values())
    run_micros = usd_to_micros(budget["max_cost_usd"])
    if node_total > run_micros:
        problems.append(f"node budgets total ${node_total / 1e6:.2f}, above the run budget ${run_micros / 1e6:.2f}")
    if problems:
        raise CompileError("; ".join(problems))
    return CompiledGraph(
        workflow_id=wf["workflow_id"],
        version=wf["version"],
        workflow_digest=wf_digest,
        lock_digest=sha256_bytes(lock_bytes),
        nodes=nodes,
        order=tuple(order),
        run_budget_usd_micros=run_micros,
        run_max_wall_seconds=budget["max_wall_seconds"],
        reserved_verification_fraction=float(budget["reserved_verification_fraction"]),
        required_inputs=frozenset(n for n, i in declared_inputs.items() if i["required"]),
        optional_inputs=frozenset(n for n, i in declared_inputs.items() if not i["required"]),
        gates=tuple(wf["gates"]),
        raw=wf,
    )


def _catalogue_problems(catalogue: Catalogue, nid: str, raw: dict[str, Any], key: tuple[str, str]) -> list[str]:
    from intelligence_harness.catalogue import PackageError, role_grant_problems

    try:
        package = catalogue.load(*key)
    except PackageError as exc:
        return [f"node {nid}: {p}" for p in exc.problems]
    role = raw.get("role_id")
    return [f"node {nid}: {p}" for p in role_grant_problems(package, role)] if role else []


def lock_for(workflow_bytes: bytes, *, generated_at: str = "2026-01-01T00:00:00Z") -> bytes:
    """Build a lockfile pinning a workflow and the packages it names (development and tests)."""
    wf = json.loads(workflow_bytes)
    packages = {(wf["workflow_id"], wf["version"]): sha256_bytes(workflow_bytes)}
    for node in wf["nodes"]:
        if "package" in node:
            p = node["package"]
            packages[(p["id"], p["version"])] = p["digest"]
    lock = {
        "schema_version": "0.1",
        "generated_at": generated_at,
        "packages": [{"id": i, "version": v, "digest": d} for (i, v), d in sorted(packages.items())],
        "python_lock_digest": NULL_DIGEST,
        "policy_digest": NULL_DIGEST,
    }
    return json.dumps(lock, indent=2, sort_keys=True).encode("utf-8")
