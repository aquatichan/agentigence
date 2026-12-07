"""run.db connections.

One process writes: the controller. It opens the database with
:func:`open_writer`, which takes an exclusive advisory lock on ``<db>.lock`` for
the life of the connection, so a second writer fails fast instead of
interleaving. Every other process uses :func:`open_reader`, a ``mode=ro`` URI
connection on which SQLite refuses writes.

WAL mode is required and is same-host only (docs/01 §13).
"""

from __future__ import annotations

import fcntl
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import IO

# 2: H04 tasks, NOT_SENT (ADR-016); 3: H06 ledger provenance (ADR-024); 4: H07b (ADR-028); 5: H08 (ADR-029)
SCHEMA_VERSION = 5
BUSY_TIMEOUT_MS = 5000


class StoreError(RuntimeError):
    """Base class for run.db errors."""


class WriterLockedError(StoreError):
    """Another process already holds the writer lock."""


class SchemaVersionError(StoreError):
    """The database has a user_version this code does not understand."""


def schema_sql() -> str:
    return resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")


def _ddl_body(sql: str) -> str:
    """schema.sql without its leading PRAGMA line (pragmas are applied by :func:`_create_schema`)."""
    return "\n".join(line for line in sql.splitlines() if not line.startswith("PRAGMA "))


def _create_schema(conn: sqlite3.Connection) -> None:
    sql = schema_sql()
    if "PRAGMA journal_mode=WAL" in sql:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(f"BEGIN IMMEDIATE;\n{_ddl_body(sql)}\nPRAGMA user_version={SCHEMA_VERSION};\nCOMMIT;")


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA recursive_triggers=ON")  # REPLACE deletes then fire DELETE triggers too


@dataclass
class Writer:
    """The controller's read-write handle. Use as a context manager or call close()."""

    path: Path
    conn: sqlite3.Connection
    _lock_file: IO[str] = field(repr=False)

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            fcntl.flock(self._lock_file, fcntl.LOCK_UN)
            self._lock_file.close()

    def __enter__(self) -> Writer:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """BEGIN IMMEDIATE ... COMMIT, rolling back on any exception.

        Re-entrant: inside an open transaction it joins it, and the outermost
        block decides commit or rollback. This lets the controller compose
        repository calls into one atomic step.
        """
        if self.conn.in_transaction:
            yield self.conn
            return
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            self.conn.execute("COMMIT")
        except BaseException:
            if self.conn.in_transaction:  # SQLite may already have rolled back (e.g. SQLITE_FULL)
                self.conn.execute("ROLLBACK")
            raise


def open_writer(path: Path) -> Writer:
    """Open (creating if needed) run.db read-write as the single writer."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path = path.resolve()  # lock on the real file, so a symlink cannot yield a second writer
    lock_file = open(f"{path}.lock", "a+", encoding="utf-8")  # noqa: SIM115 - held for the writer's lifetime
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        lock_file.close()
        raise WriterLockedError(f"{path} is already open for writing by another process") from exc
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(path, isolation_level=None, check_same_thread=True)
        _configure(conn)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            _create_schema(conn)
            _configure(conn)
        elif version != SCHEMA_VERSION:
            raise SchemaVersionError(f"{path} has user_version={version}; expected {SCHEMA_VERSION}")
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        if str(mode).lower() != "wal":
            raise StoreError(f"journal_mode is {mode}, WAL required")
    except BaseException:
        if conn is not None:
            conn.close()
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()
        raise
    os.chmod(path, 0o600)
    return Writer(path=path, conn=conn, _lock_file=lock_file)


def open_reader(path: Path) -> sqlite3.Connection:
    """Open run.db read-only. Writes through this connection raise sqlite3.OperationalError."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, isolation_level=None)
    _configure(conn)
    return conn
