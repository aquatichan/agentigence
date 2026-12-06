from __future__ import annotations

import json

import pytest

from intelligence_harness.control import states
from intelligence_harness.control.compile import CompileError, compile_workflow, lock_for
from tests.control.support import BRIEF, LINEAR, ROOT, node, workflow


def test_brief_compiles_with_expected_fan_out() -> None:
    g = compile_workflow(BRIEF, lock_for(BRIEF))
    expanding = [n.id for n in g.nodes.values() if n.expanding]
    keyed = [n.id for n in g.nodes.values() if n.keyed]
    assert expanding == ["locate_passages"]
    assert keyed == ["locate_passages", "deterministic_checks", "semantic_support", "counterexamples"]
    assert g.nodes["semantic_support"].budget_class == "verification"
    assert g.nodes["counterexamples"].budget_class == "verification"
    assert g.nodes["locate_passages"].budget_class == "work"
    assert g.reserved_verification_fraction == 0.3


def test_lockfile_digest_mismatch_is_refused() -> None:
    lock = json.loads(lock_for(LINEAR))
    for p in lock["packages"]:
        if p["id"] == "test/analyse":
            p["digest"] = "sha256:" + "2" * 64
    with pytest.raises(CompileError, match="digest differs from the lockfile"):
        compile_workflow(LINEAR, json.dumps(lock).encode())


def test_workflow_bytes_must_match_lock() -> None:
    edited = LINEAR.replace(b'"max_wall_seconds": 600', b'"max_wall_seconds": 601')
    with pytest.raises(CompileError, match="does not match lockfile"):
        compile_workflow(edited, lock_for(LINEAR))


def test_missing_package_and_bad_refs_all_reported() -> None:
    wf = workflow([node("a", "deterministic", ["input:nope"]), node("b", "obligation", ["zzz"])])
    lock = json.loads(lock_for(wf))
    lock["packages"] = [p for p in lock["packages"] if p["id"] != "test/a"]
    with pytest.raises(CompileError) as exc:
        compile_workflow(wf, json.dumps(lock).encode())
    msg = str(exc.value)
    assert (
        "undeclared input nope" in msg and "not an earlier node" in msg and "test/a@0.1.0 is not in the lockfile" in msg
    )


def test_node_budgets_above_run_budget_refused() -> None:
    wf = workflow([node("a", "obligation", ["input:doc"], cost=1.5), node("b", "obligation", ["a"], cost=1.0)])
    with pytest.raises(CompileError, match="above the run budget"):
        compile_workflow(wf, lock_for(wf))


def test_spec_dossier_budget_defect_is_caught() -> None:
    """Spec defect (ASSESSMENT D5): the dossier's node budgets ($12.40) exceed its run budget ($12.00)."""
    wf = (ROOT / "spec" / "workflows" / "deep-research-dossier.workflow.json").read_bytes()
    with pytest.raises(CompileError, match=r"\$12.40, above the run budget \$12.00"):
        compile_workflow(wf, lock_for(wf))


def test_invalid_json_and_schema() -> None:
    with pytest.raises(CompileError, match="invalid JSON"):
        compile_workflow(b"{", b"{}")
    with pytest.raises(CompileError, match="workflow:"):
        compile_workflow(b"{}", lock_for(LINEAR))


@pytest.mark.parametrize(
    ("a", "b", "ok"),
    [
        ("BLOCKED", "READY", True),
        ("READY", "LEASED", True),
        ("LEASED", "RUNNING", True),
        ("RUNNING", "COMPLETED", True),
        ("RUNNING", "READY", True),
        ("COMPLETED", "STALE", True),
        ("UNCERTAIN", "READY", True),
        ("READY", "COMPLETED", False),
        ("COMPLETED", "READY", False),
        ("FAILED", "READY", False),
        ("RETRY_WAIT", "RUNNING", False),
        ("RUNNING", "CANCELLED", True),
        ("COMPLETED", "CANCELLED", False),
    ],
)
def test_task_edges(a: str, b: str, ok: bool) -> None:
    if ok:
        states.check_task(a, b)
    else:
        with pytest.raises(states.IllegalTransition):
            states.check_task(a, b)


def test_run_edges() -> None:
    states.check_run("CREATED", "PLANNING")
    states.check_run("PAUSED", "CANCELLED")
    for a, b in [("CREATED", "RUNNING"), ("COMPLETED", "RUNNING"), ("PARTIAL", "CANCELLED"), ("VERIFYING", "PAUSED")]:
        with pytest.raises(states.IllegalTransition):
            states.check_run(a, b)
