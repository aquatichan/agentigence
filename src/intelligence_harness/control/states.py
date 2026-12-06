"""Run and task state machines (docs/01 §5), with the H04 amendments.

Amendments (recorded in docs/handoffs/H04-report.md):
- Task ``LEASED -> READY`` and ``RUNNING -> READY``: lease expiry and recovery
  when no attempt has passed INTENDED (docs/01 §11 requires this edge but §5
  omits it). Both bump the lease token so a late result is stale.
- Task ``BLOCKED -> WAITING_FOR_APPROVAL`` and ``WAITING_FOR_APPROVAL -> COMPLETED``
  for human nodes, which are never leased to a worker.
- Run ``PLANNING`` executes pre-approval nodes (e.g. extract_claims) and moves to
  ``AWAITING_OBLIGATION_APPROVAL`` when a human node waits, or to ``RUNNING``
  directly when the workflow has none. ``PLANNING -> FAILED`` and pausing from
  PLANNING are allowed.
- Run ``NEEDS_APPROVAL`` is entered from RUNNING or PLANNING when the only tasks
  left are UNCERTAIN or REVIEW_REQUIRED (ADR-023 §4), and returns to the state it
  came from. ``NEEDS_APPROVAL -> FAILED`` covers a fail_run task the human fails.
- Task ``REVIEW_REQUIRED -> FAILED``: a human gives up on a task whose request
  changed on replay (H05 review M7).
"""

from __future__ import annotations

TASK_TERMINAL = frozenset({"COMPLETED", "FAILED", "SKIPPED", "CANCELLED"})
TASK_ACTIVE = frozenset({"LEASED", "RUNNING"})

TASK_EDGES: dict[str, frozenset[str]] = {
    "BLOCKED": frozenset({"READY", "SKIPPED", "WAITING_FOR_APPROVAL"}),
    "READY": frozenset({"LEASED", "SKIPPED"}),
    "LEASED": frozenset({"RUNNING", "READY", "UNCERTAIN"}),
    "RUNNING": frozenset(
        {"COMPLETED", "WAITING_FOR_APPROVAL", "REVIEW_REQUIRED", "RETRY_WAIT", "UNCERTAIN", "FAILED", "READY"}
    ),
    "WAITING_FOR_APPROVAL": frozenset({"READY", "COMPLETED"}),
    "REVIEW_REQUIRED": frozenset({"READY", "COMPLETED", "FAILED"}),
    "RETRY_WAIT": frozenset({"READY"}),
    "UNCERTAIN": frozenset({"READY", "FAILED"}),
    "COMPLETED": frozenset({"STALE"}),
    "STALE": frozenset({"READY"}),
    "FAILED": frozenset(),
    "SKIPPED": frozenset(),
    "CANCELLED": frozenset(),
}

RUN_TERMINAL = frozenset({"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"})
RUN_ACCEPTS_LEASES = frozenset({"PLANNING", "RUNNING"})

RUN_EDGES: dict[str, frozenset[str]] = {
    "CREATED": frozenset({"PLANNING"}),
    "PLANNING": frozenset({"AWAITING_OBLIGATION_APPROVAL", "RUNNING", "PAUSED", "FAILED", "NEEDS_APPROVAL"}),
    "AWAITING_OBLIGATION_APPROVAL": frozenset({"RUNNING", "FAILED"}),
    "RUNNING": frozenset({"VERIFYING", "PAUSED", "NEEDS_APPROVAL", "FAILED", "AWAITING_OBLIGATION_APPROVAL"}),
    "PAUSED": frozenset({"RUNNING", "PLANNING"}),
    "NEEDS_APPROVAL": frozenset({"RUNNING", "PLANNING", "FAILED"}),
    "VERIFYING": frozenset({"COMPLETED", "PARTIAL", "FAILED"}),
    "COMPLETED": frozenset(),
    "PARTIAL": frozenset(),
    "FAILED": frozenset(),
    "CANCELLED": frozenset(),
}


class IllegalTransition(ValueError):
    pass


def check_task(from_state: str, to_state: str) -> None:
    if to_state == "CANCELLED" and from_state not in TASK_TERMINAL:
        return
    if to_state not in TASK_EDGES.get(from_state, frozenset()):
        raise IllegalTransition(f"task {from_state} -> {to_state} is not allowed")


def check_run(from_state: str, to_state: str) -> None:
    if to_state == "CANCELLED" and from_state not in RUN_TERMINAL:
        return
    if to_state not in RUN_EDGES.get(from_state, frozenset()):
        raise IllegalTransition(f"run {from_state} -> {to_state} is not allowed")
