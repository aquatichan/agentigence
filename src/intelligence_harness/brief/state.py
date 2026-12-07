"""Read-only lookups the brief's worker host and binder share. Nothing here writes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

SOURCES_BOUND = "brief.sources_bound"
NODE_SNAPSHOT = "snapshot_sources"


@dataclass(frozen=True)
class BoundSource:
    key: str
    title: str
    edition: str | None
    source_id: str  # the retrieved or ingested record
    text_source_id: str | None  # the record whose bytes locators point into (itself, or its extracted text)
    existence: str
    note: str


def bound_sources(conn: Any, run_id: str) -> dict[str, BoundSource]:
    """The source list keys and the ledger sources ``snapshot_sources`` bound them to (newest binding)."""
    row = conn.execute(
        "SELECT payload_json FROM events WHERE run_id = ? AND type = ? ORDER BY seq DESC LIMIT 1",
        (run_id, SOURCES_BOUND),
    ).fetchone()
    if row is None:
        return {}
    payload = json.loads(row["payload_json"])
    return {k: BoundSource(key=k, **v) for k, v in payload["sources"].items()}


def claim_for(conn: Any, obligation_id: str) -> str | None:
    row = conn.execute("SELECT claim_id FROM obligation_claims WHERE obligation_id = ?", (obligation_id,)).fetchone()
    return str(row["claim_id"]) if row else None


def obligation_for(conn: Any, claim_id: str) -> str | None:
    row = conn.execute("SELECT obligation_id FROM obligation_claims WHERE claim_id = ?", (claim_id,)).fetchone()
    return str(row["obligation_id"]) if row else None


def run_input(conn: Any, run_id: str, name: str) -> str | None:
    row = conn.execute("SELECT digest FROM run_inputs WHERE run_id = ? AND name = ?", (run_id, name)).fetchone()
    return str(row["digest"]) if row else None


def attempt_model(conn: Any, attempt_id: str | None) -> dict[str, Any] | None:
    """The model the provider reported for an attempt (never the one requested, ADR-027)."""
    if not attempt_id:
        return None
    row = conn.execute("SELECT model_json, task_id FROM attempts WHERE attempt_id = ?", (attempt_id,)).fetchone()
    if row is None or not row["model_json"]:
        return None
    model: dict[str, Any] = json.loads(row["model_json"])
    return model


def attempt_task(conn: Any, attempt_id: str) -> str | None:
    row = conn.execute("SELECT task_id FROM attempts WHERE attempt_id = ?", (attempt_id,)).fetchone()
    return str(row["task_id"]) if row else None


def latest_result(conn: Any, run_id: str, node_id: str, obligation_id: str | None = None) -> str | None:
    """Artifact digest of the newest committed result of a node (for one obligation when keyed)."""
    sql = (
        "SELECT r.artifact_digest FROM task_results r JOIN tasks t ON t.task_id = r.task_id"
        " WHERE t.run_id = ? AND t.node_id = ?"
    )
    args: list[Any] = [run_id, node_id]
    if obligation_id is not None:
        sql += " AND t.obligation_id = ?"
        args.append(obligation_id)
    row = conn.execute(sql + " ORDER BY r.committed_event DESC LIMIT 1", args).fetchone()
    return str(row["artifact_digest"]) if row else None
