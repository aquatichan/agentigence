"""run.db acceptance tests: T-RUN-1, T-RUN-2, T-INV-7 (attempts half), single writer."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import pytest

from intelligence_harness.store import events
from intelligence_harness.store.db import SchemaVersionError, WriterLockedError, open_reader, open_writer
from intelligence_harness.store.repo import Repository, StaleStateError, snapshot
from tests.helpers import DIGEST, make_run, make_task, new_store

ROOT = Path(__file__).resolve().parents[2]


def test_t_run_1_reload_in_new_process_gives_identical_state(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    run_id = make_run(repo)
    task_id = make_task(repo, run_id)
    repo.transition("tasks", task_id, from_state="BLOCKED", to_state="READY", reason="inputs ready", run_id=run_id)
    before = snapshot(writer.conn, run_id)
    writer.close()

    code = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from intelligence_harness.store.db import open_reader\n"
        "from intelligence_harness.store.events import verify_chain\n"
        "from intelligence_harness.store.repo import snapshot\n"
        "conn = open_reader(Path(sys.argv[1]))\n"
        "print(json.dumps({'snap': snapshot(conn, sys.argv[2]), 'broken': verify_chain(conn, sys.argv[2])}))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "run.db"), run_id],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    result = json.loads(out.stdout)
    assert result["broken"] is None
    assert result["snap"] == before


def test_t_run_2_each_transition_writes_exactly_one_event(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        task_id = make_task(repo, run_id)
        path = ["BLOCKED", "READY", "LEASED", "RUNNING", "COMPLETED"]
        for a, b in pairwise(path):
            n_before = len(events.list_events(writer.conn, run_id))
            ev = repo.transition("tasks", task_id, from_state=a, to_state=b, reason=f"{a}->{b}", run_id=run_id)
            after = events.list_events(writer.conn, run_id)
            assert len(after) == n_before + 1
            assert (ev.from_state, ev.to_state, ev.reason, ev.subject_id) == (a, b, f"{a}->{b}", task_id)
        transitions = [e for e in events.list_events(writer.conn, run_id) if e.type == "task.transition"]
        assert [(e.from_state, e.to_state) for e in transitions] == list(pairwise(path))


def test_failed_transition_writes_no_event_and_changes_nothing(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        task_id = make_task(repo, run_id)
        n = len(events.list_events(writer.conn, run_id))
        with pytest.raises(StaleStateError, match="expected state READY, found BLOCKED"):
            repo.transition("tasks", task_id, from_state="READY", to_state="LEASED", reason="x", run_id=run_id)
        with pytest.raises(StaleStateError, match="<missing>"):
            repo.transition("tasks", "task_missing", from_state="READY", to_state="LEASED", reason="x", run_id=run_id)
        assert len(events.list_events(writer.conn, run_id)) == n
        state = writer.conn.execute("SELECT state FROM tasks WHERE task_id=?", (task_id,)).fetchone()[0]
        assert state == "BLOCKED"


def test_run_transition_and_extra_columns(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        repo.transition("runs", run_id, from_state="CREATED", to_state="PLANNING", reason="compile", run_id=run_id)
        task_id = make_task(repo, run_id)
        repo.transition(
            "tasks",
            task_id,
            from_state="BLOCKED",
            to_state="READY",
            reason="r",
            run_id=run_id,
            extra_columns={"input_revision": 1},
        )
        assert repo.run_row(run_id)["state"] == "PLANNING"
        row = writer.conn.execute("SELECT input_revision FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        assert row[0] == 1
        with pytest.raises(ValueError, match="bad column"):
            repo.transition(
                "tasks",
                task_id,
                from_state="READY",
                to_state="LEASED",
                reason="r",
                run_id=run_id,
                extra_columns={"state; DROP TABLE runs": 1},
            )
        with pytest.raises(KeyError):
            repo.run_row("run_missing")


def test_create_run_validates_inputs(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        kwargs = {"workflow_id": "w", "workflow_digest": DIGEST, "lock_digest": DIGEST, "mode": "simulation"}
        with pytest.raises(ValueError):
            repo.create_run(**kwargs, budget_usd_micros=0)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            repo.create_run(**kwargs, budget_usd_micros=1, reserved_verification_fraction=1.0)  # type: ignore[arg-type]
        with pytest.raises(sqlite3.IntegrityError):
            repo.create_run(**{**kwargs, "mode": "bogus"}, budget_usd_micros=1)  # type: ignore[arg-type]


def _insert_attempt(conn: sqlite3.Connection, run_id: str, task_id: str) -> None:
    conn.execute(
        "INSERT INTO grants VALUES ('grant_1','task:x','anthropic.messages','model_call',NULL,'[]',1000,1,"
        "'2099-01-01T00:00:00Z',0,NULL)"
    )
    conn.execute(
        "INSERT INTO attempts (attempt_id, effect_id, request_digest, task_id, effect_class, receiver,"
        " receiver_dedup_json, state, reservation_usd_micros, grant_id, policy_revision, lease_token,"
        " created_at, updated_at) VALUES ('attempt_1', ?, ?, ?, 'billable_read', 'mock', '{}', 'UNRESOLVABLE',"
        " 1000, 'grant_1', 0, 1, 'now', 'now')",
        (DIGEST, DIGEST, task_id),
    )


def test_t_inv_7_failed_attempts_cannot_be_deleted(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        task_id = make_task(repo, run_id)
        with writer.transaction() as conn:
            _insert_attempt(conn, run_id, task_id)
        with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
            writer.conn.execute("DELETE FROM attempts WHERE attempt_id='attempt_1'")
        assert writer.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 1


def test_artifacts_are_immutable(tmp_path: Path) -> None:
    writer, _ = new_store(tmp_path)
    with writer:
        writer.conn.execute(
            "INSERT INTO artifacts VALUES (?, 'artifact_1', 'text/plain', 3, NULL, NULL, '{}', 'keep', 'now')",
            (DIGEST,),
        )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            writer.conn.execute("UPDATE artifacts SET bytes = 4")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            writer.conn.execute("DELETE FROM artifacts")


def test_single_writer_and_read_only_readers(tmp_path: Path) -> None:
    db = tmp_path / "run.db"
    writer = open_writer(db)
    try:
        with pytest.raises(WriterLockedError):
            open_writer(db)
        run_id = make_run(Repository(writer))
        reader = open_reader(db)
        try:
            assert reader.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                reader.execute("INSERT INTO capability_gaps VALUES ('o','p','r','t')")
            assert events.verify_chain(reader, run_id) is None
        finally:
            reader.close()
    finally:
        writer.close()
    open_writer(db).close()  # lock released on close


def test_writer_lock_is_held_across_processes(tmp_path: Path) -> None:
    db = tmp_path / "run.db"
    with open_writer(db):
        code = (
            "import sys\nfrom pathlib import Path\n"
            "from intelligence_harness.store.db import open_writer, WriterLockedError\n"
            "try:\n    open_writer(Path(sys.argv[1]))\nexcept WriterLockedError:\n    print('locked')\n"
        )
        out = subprocess.run([sys.executable, "-c", code, str(db)], capture_output=True, text=True, check=True)
        assert out.stdout.strip() == "locked"


def test_pragmas_and_version(tmp_path: Path) -> None:
    db = tmp_path / "run.db"
    with open_writer(db) as w:
        assert w.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert w.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert w.conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert w.conn.execute("PRAGMA user_version").fetchone()[0] == 1
        tables = {r[0] for r in w.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"runs", "events", "tasks", "attempts", "claims", "deps", "approvals", "capability_gaps"} <= tables
    with open_writer(db) as w:  # reopen existing db: schema not re-applied
        assert w.conn.execute("PRAGMA user_version").fetchone()[0] == 1
    raw = sqlite3.connect(db)
    raw.execute("PRAGMA user_version=99")
    raw.close()
    with pytest.raises(SchemaVersionError):
        open_writer(db)
    with pytest.raises(FileNotFoundError):
        open_reader(tmp_path / "missing.db")


def test_transaction_rolls_back_on_error(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with pytest.raises(RuntimeError), writer.transaction() as conn:
            events.append(conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason="r")
            raise RuntimeError("boom")
        assert len(events.list_events(writer.conn, run_id)) == 1


def test_writer_refuses_non_wal_journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """If WAL cannot be enabled (e.g. some network filesystems), opening fails and releases the lock."""
    from intelligence_harness.store import db as dbmod

    original = dbmod.schema_sql()
    monkeypatch.setattr(dbmod, "schema_sql", lambda: original.replace("PRAGMA journal_mode=WAL;", ""))
    with pytest.raises(dbmod.StoreError, match="WAL required"):
        open_writer(tmp_path / "run.db")
    monkeypatch.undo()
