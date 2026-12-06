from __future__ import annotations

from pathlib import Path

from intelligence_harness.store.db import Writer, open_writer
from intelligence_harness.store.repo import NewTask, Repository

DIGEST = "sha256:" + "0" * 64


def new_store(tmp_path: Path) -> tuple[Writer, Repository]:
    writer = open_writer(tmp_path / "run.db")
    return writer, Repository(writer)


def make_run(repo: Repository) -> str:
    return repo.create_run(
        workflow_id="claim-support-brief@0.1.0",
        workflow_digest=DIGEST,
        lock_digest=DIGEST,
        mode="simulation",
        budget_usd_micros=3_000_000,
    )


def make_task(repo: Repository, run_id: str, node_id: str = "locate_passages") -> str:
    return repo.add_task(
        run_id,
        NewTask(
            node_id=node_id,
            package_id="agentigence/investigator",
            package_digest=DIGEST,
            context_policy="fresh",
            max_cost_usd_micros=500_000,
            max_wall_seconds=120,
            max_attempts=1,
        ),
    )
