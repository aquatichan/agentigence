"""Run by test_recovery as a child process, then SIGKILLed mid-run.

Usage: python -m tests.control.crash_driver <project_dir> <log_file> <run_id_file>
Each task appends its id to the log, then sleeps, so the parent can kill the
process while tasks are leased, running or committed.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from intelligence_harness.control.controller import Controller
from intelligence_harness.control.envelope import TaskEnvelope
from intelligence_harness.control.runner import run_local
from intelligence_harness.store.artifacts import ArtifactReader
from tests.control.support import MockWorker, make_run, node, workflow

CHAIN = workflow(
    [node("n0", "deterministic", ["input:doc"], cost=0, on_failure="fail_run")]
    + [node(f"n{i}", "obligation", [f"n{i - 1}"], cost=0.1) for i in range(1, 8)]
)


class SlowWorker(MockWorker):
    def execute(self, env: TaskEnvelope, artifacts: ArtifactReader, effects: Any = None) -> dict[str, Any]:
        out = super().execute(env, artifacts)
        time.sleep(0.15)
        return out


def main() -> None:
    project, log, run_file = (Path(p) for p in sys.argv[1:4])
    ctrl = Controller(project)
    run = make_run(ctrl, CHAIN)
    run_file.write_text(run)
    ctrl.start(run)
    run_local(ctrl, run, SlowWorker(log=log))


if __name__ == "__main__":
    main()
