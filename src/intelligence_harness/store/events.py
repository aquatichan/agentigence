"""Append-only, hash-chained event log (docs/01 §5, docs/13 §1).

Each run has its own chain. For an event e with predecessor p in the same run:

    e.prev_hash = p.hash            (None for the run's first event)
    e.hash      = sha256(prev_hash_bytes || canonical_json(e without "hash"))

where ``prev_hash_bytes`` is the UTF-8 of ``p.hash`` (empty for the first
event) and the hashed object includes ``seq``. Payloads are canonical JSON, so
they may not contain non-integral floats (money is integer micro-dollars).

SQLite triggers make the table append-only. :func:`verify_chain` detects edits
made by anyone who bypasses the triggers, and deletions anywhere except at the
tail; detecting a truncated tail needs a head the verifier already trusts
(signed checkpoints, H10).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from intelligence_harness.core.canonical import DIGEST_PREFIX, canonical_json
from intelligence_harness.core.ids import new_id

EVENT_TYPE = re.compile(r"^[a-z_]+\.[a-z_]+$")  # event.schema.json


@dataclass(frozen=True)
class EventRecord:
    seq: int
    event_id: str
    run_id: str
    type: str
    actor: str
    at: str
    subject_id: str
    from_state: str | None
    to_state: str | None
    reason: str
    payload: dict[str, Any] = field(default_factory=dict)
    prev_hash: str | None = None
    hash: str = ""

    def hashed_fields(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "event_id": self.event_id,
            "run_id": self.run_id,
            "type": self.type,
            "actor": self.actor,
            "at": self.at,
            "subject_id": self.subject_id,
            "from_state": self.from_state,
            "to_state": self.to_state,
            "reason": self.reason,
            "payload": self.payload,
            "prev_hash": self.prev_hash,
        }

    def to_json(self) -> dict[str, Any]:
        """The event as an event.schema.json instance."""
        return {**self.hashed_fields(), "hash": self.hash}


def compute_hash(prev_hash: str | None, hashed_fields: dict[str, Any]) -> str:
    h = hashlib.sha256()
    h.update((prev_hash or "").encode("utf-8"))
    h.update(canonical_json(hashed_fields))
    return DIGEST_PREFIX + h.hexdigest()


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _row_to_record(row: sqlite3.Row) -> EventRecord:
    return EventRecord(
        seq=row["seq"],
        event_id=row["event_id"],
        run_id=row["run_id"],
        type=row["type"],
        actor=row["actor"],
        at=row["at"],
        subject_id=row["subject_id"],
        from_state=row["from_state"],
        to_state=row["to_state"],
        reason=row["reason"],
        payload=json.loads(row["payload_json"]),
        prev_hash=row["prev_hash"],
        hash=row["hash"],
    )


def append(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    type: str,
    actor: str,
    subject_id: str,
    reason: str,
    from_state: str | None = None,
    to_state: str | None = None,
    payload: dict[str, Any] | None = None,
    at: str | None = None,
) -> EventRecord:
    """Append one event. Call inside the writer's transaction so the event commits with the change it records."""
    if not conn.in_transaction:
        raise RuntimeError("events.append must run inside a transaction")
    if not reason:
        raise ValueError("every event needs a reason")
    if not EVENT_TYPE.match(type):
        raise ValueError(f"event type {type!r} must match <noun>.<verb> in lower snake case")
    if payload is not None and not isinstance(payload, dict):
        raise ValueError("event payload must be an object")
    body = payload or {}
    payload_text = canonical_json(body).decode("utf-8")
    prev = conn.execute("SELECT hash FROM events WHERE run_id = ? ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
    prev_hash = prev["hash"] if prev else None
    next_seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM events").fetchone()[0]
    record = EventRecord(
        seq=next_seq,
        event_id=new_id("event"),
        run_id=run_id,
        type=type,
        actor=actor,
        at=at or utc_now(),
        subject_id=subject_id,
        from_state=from_state,
        to_state=to_state,
        reason=reason,
        payload=body,
        prev_hash=prev_hash,
    )
    record = EventRecord(**{**record.__dict__, "hash": compute_hash(prev_hash, record.hashed_fields())})
    conn.execute(
        "INSERT INTO events (seq, event_id, run_id, type, actor, at, subject_id, from_state, to_state, reason,"
        " payload_json, prev_hash, hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            record.seq,
            record.event_id,
            record.run_id,
            record.type,
            record.actor,
            record.at,
            record.subject_id,
            record.from_state,
            record.to_state,
            record.reason,
            payload_text,
            record.prev_hash,
            record.hash,
        ),
    )
    return record


def list_events(conn: sqlite3.Connection, run_id: str) -> list[EventRecord]:
    rows = conn.execute("SELECT * FROM events WHERE run_id = ? ORDER BY seq", (run_id,)).fetchall()
    return [_row_to_record(r) for r in rows]


def verify_chain(conn: sqlite3.Connection, run_id: str) -> int | None:
    """Return the seq of the first event whose hash or link does not verify, or None if the chain is intact."""
    prev_hash: str | None = None
    for row in conn.execute("SELECT * FROM events WHERE run_id = ? ORDER BY seq", (run_id,)):
        try:
            record = _row_to_record(row)
            expected = compute_hash(record.prev_hash, record.hashed_fields())
        except Exception:  # any undecodable row is a break, never a crash
            return int(row["seq"])
        if record.prev_hash != prev_hash or record.hash != expected:
            return record.seq
        prev_hash = record.hash
    return None


def head(conn: sqlite3.Connection, run_id: str) -> str | None:
    """Hash of the run's latest event (the value a signed checkpoint would cover)."""
    row = conn.execute("SELECT hash FROM events WHERE run_id = ? ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
    return row["hash"] if row else None
