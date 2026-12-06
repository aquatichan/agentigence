"""Event log: append, hash chain, tamper detection, append-only triggers (H02; T-INV-7)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from intelligence_harness.core import schemas
from intelligence_harness.store import events
from tests.helpers import make_run, new_store


def _drop_append_only_triggers(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TRIGGER events_no_update")
    conn.execute("DROP TRIGGER events_no_delete")


def test_append_builds_a_chain_that_verifies(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with writer.transaction() as conn:
            e2 = events.append(conn, run_id=run_id, type="run.note", actor="controller", subject_id=run_id, reason="x")
            e3 = events.append(
                conn,
                run_id=run_id,
                type="run.note",
                actor="human:luck",
                subject_id=run_id,
                reason="y",
                payload={"n": 1, "nested": {"b": [1, 2]}},
            )
        chain = events.list_events(writer.conn, run_id)
        assert [e.type for e in chain] == ["run.created", "run.note", "run.note"]
        assert chain[0].prev_hash is None
        assert e2.prev_hash == chain[0].hash and e3.prev_hash == e2.hash
        assert events.verify_chain(writer.conn, run_id) is None
        assert events.head(writer.conn, run_id) == e3.hash
        for e in chain:
            assert schemas.errors("event", e.to_json()) == []


def test_chains_are_per_run(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        a, b = make_run(repo), make_run(repo)
        assert events.list_events(writer.conn, b)[0].prev_hash is None
        assert events.verify_chain(writer.conn, a) is None and events.verify_chain(writer.conn, b) is None


def test_head_and_verify_on_empty_run(tmp_path: Path) -> None:
    writer, _ = new_store(tmp_path)
    with writer:
        assert events.head(writer.conn, "run_00000000000000000000000000") is None
        assert events.verify_chain(writer.conn, "run_00000000000000000000000000") is None


def test_append_requires_transaction_and_reason(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with pytest.raises(RuntimeError, match="inside a transaction"):
            events.append(writer.conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason="r")
        with pytest.raises(ValueError, match="reason"), writer.transaction() as conn:
            events.append(conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason="")


def test_append_rejects_float_payloads(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with pytest.raises(ValueError), writer.transaction() as conn:
            events.append(
                conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason="r", payload={"usd": 0.1}
            )
        assert len(events.list_events(writer.conn, run_id)) == 1  # rolled back


def test_update_and_delete_on_events_abort(tmp_path: Path) -> None:
    """T-INV-7 (events half)."""
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            writer.conn.execute("UPDATE events SET reason = 'edited' WHERE run_id = ?", (run_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            writer.conn.execute("DELETE FROM events WHERE run_id = ?", (run_id,))
        assert events.verify_chain(writer.conn, run_id) is None


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("reason", "rewritten history"),
        ("payload_json", '{"forged":true}'),
        ("actor", "human:mallory"),
        ("hash", "sha256:" + "f" * 64),
        ("prev_hash", None),
        ("payload_json", "not json"),
        ("payload_json", '{"usd":0.5}'),
    ],
)
def test_tampered_row_is_detected(tmp_path: Path, column: str, value: str | None) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with writer.transaction() as conn:
            for i in range(3):
                events.append(conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason=f"r{i}")
        target = events.list_events(writer.conn, run_id)[2].seq
        _drop_append_only_triggers(writer.conn)
        writer.conn.execute(f"UPDATE events SET {column} = ? WHERE seq = ?", (value, target))
        assert events.verify_chain(writer.conn, run_id) == target


def test_deleted_middle_row_is_detected(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with writer.transaction() as conn:
            for i in range(3):
                events.append(conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason=f"r{i}")
        chain = events.list_events(writer.conn, run_id)
        _drop_append_only_triggers(writer.conn)
        writer.conn.execute("DELETE FROM events WHERE seq = ?", (chain[1].seq,))
        assert events.verify_chain(writer.conn, run_id) == chain[2].seq


def test_recomputed_forgery_is_detected_downstream(tmp_path: Path) -> None:
    """Rewriting an event and fixing its own hash still breaks the next link."""
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with writer.transaction() as conn:
            for i in range(2):
                events.append(conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason=f"r{i}")
        chain = events.list_events(writer.conn, run_id)
        forged = events.EventRecord(**{**chain[1].__dict__, "reason": "forged"})
        new_hash = events.compute_hash(forged.prev_hash, forged.hashed_fields())
        _drop_append_only_triggers(writer.conn)
        writer.conn.execute("UPDATE events SET reason = 'forged', hash = ? WHERE seq = ?", (new_hash, chain[1].seq))
        assert events.verify_chain(writer.conn, run_id) == chain[2].seq


def test_payload_is_stored_canonically(tmp_path: Path) -> None:
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with writer.transaction() as conn:
            events.append(
                conn, run_id=run_id, type="run.note", actor="c", subject_id=run_id, reason="r", payload={"b": 1, "a": 2}
            )
        raw = writer.conn.execute("SELECT payload_json FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0]
        assert raw == '{"a":2,"b":1}'
        assert json.loads(raw) == {"a": 2, "b": 1}


def test_append_validates_type_and_payload(tmp_path: Path) -> None:
    """Review m5."""
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        with pytest.raises(ValueError, match="event type"), writer.transaction() as conn:
            events.append(conn, run_id=run_id, type="Bad Type", actor="c", subject_id=run_id, reason="r")
        with pytest.raises(ValueError, match="object"), writer.transaction() as conn:
            events.append(
                conn,
                run_id=run_id,
                type="run.note",
                actor="c",
                subject_id=run_id,
                reason="r",
                payload=[1, 2],  # type: ignore[arg-type]
            )


def test_verify_chain_never_crashes_on_hostile_rows(tmp_path: Path) -> None:
    """Review m4: a deeply nested payload returns the broken seq instead of raising."""
    writer, repo = new_store(tmp_path)
    with writer:
        run_id = make_run(repo)
        seq = events.list_events(writer.conn, run_id)[0].seq
        _drop_append_only_triggers(writer.conn)
        writer.conn.execute("UPDATE events SET payload_json = ? WHERE seq = ?", ("[" * 100_000 + "]" * 100_000, seq))
        assert events.verify_chain(writer.conn, run_id) == seq
