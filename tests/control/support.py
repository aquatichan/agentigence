"""Shared fixtures for controller tests: workflows, a scriptable mock worker, and a run factory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from intelligence_harness.control.compile import lock_for
from intelligence_harness.control.controller import Controller
from intelligence_harness.control.envelope import TaskEnvelope
from intelligence_harness.store.artifacts import ArtifactReader

ROOT = Path(__file__).resolve().parents[2]
BRIEF = (ROOT / "spec" / "workflows" / "claim-support-brief.workflow.json").read_bytes()
PKG = {"version": "0.1.0", "digest": "sha256:" + "1" * 64}


def node(
    nid: str, kind: str, inputs: list[str], *, cost: float = 0.1, on_failure: str = "mark_partial", **extra: Any
) -> dict[str, Any]:
    n: dict[str, Any] = {
        "id": nid,
        "kind": kind,
        "inputs": inputs,
        "budget": {"max_cost_usd": cost, "max_wall_seconds": 60},
        "on_failure": on_failure,
    }
    if kind in {"obligation", "deterministic"}:
        n["package"] = {"id": f"test/{nid.replace('_', '-')}", **PKG}
    if kind == "obligation":
        n.setdefault("predicate", f"do_{nid}")
        n.setdefault("context_policy", "fresh")
    n.update(extra)
    return n


def workflow(
    nodes: list[dict[str, Any]],
    *,
    gates: list[dict[str, Any]] | None = None,
    budget: float = 2.0,
    inputs: list[dict[str, Any]] | None = None,
) -> bytes:
    wf = {
        "schema_version": "0.1",
        "workflow_id": "test/linear",
        "version": "0.1.0",
        "inputs": inputs
        if inputs is not None
        else [
            {
                "name": "doc",
                "schema": "text/plain",
                "required": True,
                "required_by_nodes": [],
                "on_missing": "refuse_run",
            }
        ],
        "nodes": nodes,
        "gates": gates or [],
        "outputs": [nodes[-1]["id"]],
        "run_budget": {"max_cost_usd": budget, "max_wall_seconds": 600, "reserved_verification_fraction": 0.3},
        "completion": "test",
    }
    return json.dumps(wf, indent=1).encode()


LINEAR = workflow(
    [
        node("prepare", "deterministic", ["input:doc"], cost=0, on_failure="fail_run"),
        node("analyse", "obligation", ["prepare"], cost=0.5),
        node("review", "obligation", ["analyse"], cost=0.5, context_policy="zero_context"),
        node("render", "deterministic", ["review"], cost=0),
    ]
)


def result(env: TaskEnvelope, kind: str = "candidate", **extra: Any) -> dict[str, Any]:
    return {
        "task_id": env.task_id,
        "lease_token": env.lease_token,
        "kind": kind,
        "result": {"node": env.node_id, "obligation": (env.obligation or {}).get("obligation_id")},
        **extra,
    }


class MockWorker:
    """Deterministic worker. Behaviour per node id can be overridden with a callable."""

    def __init__(self, claims: int = 3, log: Path | None = None, overrides: dict[str, Any] | None = None) -> None:
        self.claims = claims
        self.log = log
        self.overrides = overrides or {}
        self.calls: list[str] = []

    def execute(self, env: TaskEnvelope, artifacts: ArtifactReader, effects: Any = None) -> dict[str, Any]:
        self.calls.append(env.node_id)
        for ref in env.inputs:  # every input the controller hands out must verify
            artifacts.read(ref.digest)
        if self.log is not None:
            with self.log.open("a") as fh:
                fh.write(env.task_id + "\n")
        if env.node_id in self.overrides:
            out: dict[str, Any] = self.overrides[env.node_id](env)
            return out
        if env.predicate == "extract_material_claims":
            return result(
                env,
                proposed_obligations=[
                    {
                        "predicate": "passage_supports_claim",
                        "parameters": {"claim_text": f"claim {i}"},
                        "scope": {"level": "domain", "subject": "test", "time_window": None, "parent_scope_id": None},
                    }
                    for i in range(self.claims)
                ],
            )
        return result(env)


def new_controller(tmp_path: Path, **kwargs: Any) -> Controller:
    return Controller(tmp_path, **kwargs)


def make_run(ctrl: Controller, wf: bytes = LINEAR, inputs: dict[str, bytes] | None = None, **kw: Any) -> str:
    if inputs is None:
        inputs = {"draft": b"# draft", "sources": b"[]"} if wf is BRIEF else {"doc": b"hello"}
    return ctrl.create_run(wf, lock_for(wf), inputs, **kw)


def states_by_node(ctrl: Controller, run_id: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for t in ctrl.tasks(run_id):
        out.setdefault(t["node_id"], []).append(t["state"])
    return out


GRANT_SQL = (
    "INSERT OR IGNORE INTO grants VALUES ('grant_1','task:x','mock','model_call',NULL,'[]',1,1,"
    "'2099-01-01T00:00:00Z',0,NULL)"
)
