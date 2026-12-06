"""A minimal local run loop: lease, execute, commit, repeat.

In v0.1 workers run in the controller's process behind the ``Worker`` protocol
(docs/adr/ADR-020). A subprocess worker host can replace this loop without
changing the controller, because workers only ever see a ``TaskEnvelope`` and
an ``ArtifactReader`` and return a result envelope as plain JSON.
"""

from __future__ import annotations

from typing import Any, Protocol

from intelligence_harness.store.artifacts import ArtifactReader

from .controller import Controller
from .envelope import TaskEnvelope


class Worker(Protocol):
    def execute(self, envelope: TaskEnvelope, artifacts: ArtifactReader) -> dict[str, Any]: ...


def run_local(
    controller: Controller, run_id: str, worker: Worker, *, holder: str = "local", max_steps: int = 10_000
) -> str:
    """Drive a run until it is terminal or waiting on a human. Returns the run state."""
    reader = ArtifactReader(controller.artifacts.root)
    for _ in range(max_steps):
        controller.tick(run_id)
        lease = controller.lease_next(run_id, holder)
        if lease is None:
            break
        controller.mark_running(lease.task_id, lease.lease_token)
        try:
            result = worker.execute(lease.envelope, reader)
        except Exception as exc:  # a worker crash is a task failure, never a controller crash
            controller.fail_task(lease.task_id, lease.lease_token, f"worker raised {type(exc).__name__}")
            continue
        controller.commit_result(lease.task_id, lease.lease_token, result)
    controller.tick(run_id)
    return controller.run_state(run_id)
