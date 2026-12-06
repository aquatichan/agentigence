"""A minimal local run loop: lease, execute, commit, repeat.

In v0.1 workers run in the controller's process behind the ``Worker`` protocol
(docs/adr/ADR-020). A subprocess worker host can replace this loop without
changing the controller, because workers only ever see a ``TaskEnvelope`` and
an ``ArtifactReader`` and return a result envelope as plain JSON.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Protocol

from intelligence_harness.broker import netguard
from intelligence_harness.store import events
from intelligence_harness.store.artifacts import ArtifactReader

from .controller import Controller
from .envelope import TaskEnvelope

if TYPE_CHECKING:
    from intelligence_harness.broker.broker import Broker, EffectPort


class Worker(Protocol):
    def execute(
        self, envelope: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None
    ) -> dict[str, Any]: ...


def run_local(
    controller: Controller,
    run_id: str,
    worker: Worker,
    *,
    broker: Broker | None = None,
    holder: str = "local",
    max_steps: int = 10_000,
) -> str:
    """Drive a run until it is terminal or waiting on a human. Returns the run state.

    While a worker executes, direct network access is refused (I4, T-INV-4). Its only way out is the
    ``effects`` port, which goes through the broker.
    """
    from intelligence_harness.broker.broker import EffectUncertain

    reader = ArtifactReader(controller.artifacts.root)
    for _ in range(max_steps):
        controller.tick(run_id)
        lease = controller.lease_next(run_id, holder)
        if lease is None:
            break
        controller.mark_running(lease.task_id, lease.lease_token)
        port = broker.port(lease.task_id, lease.lease_token) if broker is not None else None
        blocked: list[str] = []
        try:
            with netguard.worker_context(lease.task_id, on_block=_collector(blocked)):
                result = worker.execute(lease.envelope, reader, port)
        except EffectUncertain:
            _record_blocked(controller, run_id, lease.task_id, blocked)
            continue  # the broker already moved the task to UNCERTAIN; a human decides (ADR-023 §4)
        except Exception as exc:  # a worker crash is a task failure, never a controller crash
            _record_blocked(controller, run_id, lease.task_id, blocked)
            controller.fail_task(lease.task_id, lease.lease_token, f"worker raised {type(exc).__name__}")
            continue
        _record_blocked(controller, run_id, lease.task_id, blocked)
        controller.commit_result(lease.task_id, lease.lease_token, result)
    controller.tick(run_id)
    return controller.run_state(run_id)


def _record_blocked(controller: Controller, run_id: str, task_id: str, blocked: list[str]) -> None:
    if not blocked:
        return
    with controller.writer.transaction() as conn:
        events.append(
            conn,
            run_id=run_id,
            type="effect.refused",
            actor="broker",
            subject_id=task_id,
            reason="direct network access from worker code refused (I4)",
            payload={"audit_events": sorted(set(blocked))},
        )


def _collector(sink: list[str]) -> Callable[[str, str], None]:
    def collect(_task_id: str, event: str) -> None:
        sink.append(event)

    return collect
