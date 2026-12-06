"""T-RUN-3 and recovery behaviour (docs/01 §11)."""

from __future__ import annotations

import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from intelligence_harness.control.recovery import IntegrityError, recover
from intelligence_harness.control.runner import run_local
from intelligence_harness.store import events
from intelligence_harness.store.db import open_reader
from tests.control.support import GRANT_SQL, ROOT, MockWorker, make_run, new_controller


def test_t_run_3_sigkill_then_restart_does_not_repeat_completed_tasks(tmp_path: Path) -> None:
    log, run_file = tmp_path / "exec.log", tmp_path / "run_id"
    proc = subprocess.Popen(
        [sys.executable, "-m", "tests.control.crash_driver", str(tmp_path), str(log), str(run_file)], cwd=ROOT
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if log.exists() and len(log.read_text().splitlines()) >= 4:
            break
        time.sleep(0.02)
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait()
    assert proc.returncode == -signal.SIGKILL
    run_id = run_file.read_text()

    reader = open_reader(tmp_path / ".ih" / "run.db")
    try:
        before = {r["task_id"]: r["state"] for r in reader.execute("SELECT task_id, state FROM tasks")}
    finally:
        reader.close()
    completed_before = {t for t, s in before.items() if s == "COMPLETED"}
    assert completed_before, "the kill should land after some tasks completed"
    assert any(s != "COMPLETED" for s in before.values()), "the kill should land before the run finished"

    with new_controller(tmp_path) as ctrl:
        report = recover(ctrl, run_id)
        assert report.chain_ok
        assert report.completed_untouched == len(completed_before)
        assert run_local(ctrl, run_id, MockWorker(log=log)) == "COMPLETED"
        assert events.verify_chain(ctrl.conn, run_id) is None
        assert [e for e in events.list_events(ctrl.conn, run_id) if e.type == "run.recovered"]

    executions = log.read_text().splitlines()
    for task_id in completed_before:
        assert executions.count(task_id) == 1, f"completed task {task_id} ran again after restart"
    assert len(set(executions)) == 8


def test_recovery_resets_running_tasks_and_voids_old_leases(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        ctrl.mark_running(lease.task_id, lease.lease_token)
    with new_controller(tmp_path) as ctrl:
        report = recover(ctrl, run)
        assert report.reset_to_ready == [lease.task_id]
        from tests.control.support import result

        assert ctrl.commit_result(lease.task_id, lease.lease_token, result(lease.envelope)).status == "rejected"


def test_recovery_marks_dispatched_attempts_uncertain(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        lease = ctrl.lease_next(run, "w")
        assert lease is not None
        ctrl.mark_running(lease.task_id, lease.lease_token)
        ctrl.conn.execute(GRANT_SQL)
        ctrl.conn.execute(
            "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
            " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token, created_at,"
            " updated_at) VALUES ('attempt_1','sha256:x','sha256:x',?,'billable_read','mock','{}','DISPATCHED',5000,"
            " 'grant_1',0,1,'now','now')",
            (lease.task_id,),
        )
    with new_controller(tmp_path) as ctrl:
        report = recover(ctrl, run)
        assert report.attempts_marked_uncertain == ["attempt_1"]
        assert report.marked_uncertain == [lease.task_id]
        assert ctrl._task(lease.task_id)["state"] == "UNCERTAIN"
        assert report.spent_usd_micros == 5000  # held reservation still counts


def test_recovery_refuses_a_tampered_chain(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
    raw = sqlite3.connect(tmp_path / ".ih" / "run.db")
    raw.execute("DROP TRIGGER events_no_update")
    raw.execute("UPDATE events SET reason = 'forged' WHERE seq = 1")
    raw.commit()
    raw.close()
    with new_controller(tmp_path) as ctrl, pytest.raises(IntegrityError, match="breaks at seq 1"):
        recover(ctrl, run)


def test_recovery_refuses_corrupt_artifacts(tmp_path: Path) -> None:
    with new_controller(tmp_path) as ctrl:
        run = make_run(ctrl)
        ctrl.start(run)
        run_local(ctrl, run, MockWorker())
        digest = ctrl.conn.execute("SELECT artifact_digest FROM task_results LIMIT 1").fetchone()[0]
        path = ctrl.artifacts.path(digest)
    path.chmod(0o644)
    path.write_bytes(b"tampered")
    with new_controller(tmp_path) as ctrl, pytest.raises(IntegrityError, match="missing or corrupt"):
        recover(ctrl, run)
