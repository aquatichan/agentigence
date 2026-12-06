"""Content-addressed artifact store (docs/01 §3).

Bytes live at ``<root>/<hex>`` named by their SHA-256; metadata lives in the
``artifacts`` table. Writing the same bytes twice is a no-op that returns the
same digest. Files are written to a temp name and renamed, so a crash never
leaves a partial file under a digest name. Reads verify the digest.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from intelligence_harness.core.canonical import DIGEST_PREFIX
from intelligence_harness.core.ids import new_id

from .db import StoreError
from .events import utc_now

DEFAULT_LABEL: dict[str, Any] = {
    "project_id": "local",
    "visibility": "private",
    "permitted_destinations": ["local"],
    "tainted_by_untrusted": False,
}


class ArtifactIntegrityError(StoreError):
    """Stored bytes no longer hash to their digest, or the file is missing."""


def _hex(digest: str) -> str:
    if not digest.startswith(DIGEST_PREFIX) or len(digest) != len(DIGEST_PREFIX) + 64:
        raise ValueError(f"not a sha256 digest: {digest!r}")
    return digest.removeprefix(DIGEST_PREFIX)


class ArtifactReader:
    """Read-only access to artifact bytes, verifying each read."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def path(self, digest: str) -> Path:
        return self.root / _hex(digest)

    def read(self, digest: str) -> bytes:
        path = self.path(digest)
        try:
            data = path.read_bytes()
        except FileNotFoundError as exc:
            raise ArtifactIntegrityError(f"artifact {digest} is missing") from exc
        if DIGEST_PREFIX + hashlib.sha256(data).hexdigest() != digest:
            raise ArtifactIntegrityError(f"artifact {digest} does not match its digest")
        return data

    def read_json(self, digest: str) -> Any:
        return json.loads(self.read(digest))

    def verify(self, digest: str) -> bool:
        try:
            self.read(digest)
        except ArtifactIntegrityError:
            return False
        return True


class ArtifactStore(ArtifactReader):
    """Writer side. ``put`` must run inside the controller's transaction so the row commits with its caller."""

    def put(
        self,
        conn: sqlite3.Connection,
        data: bytes,
        *,
        media_type: str,
        produced_by_task: str | None = None,
        produced_by_attempt: str | None = None,
        flow_label: dict[str, Any] | None = None,
        retention: str = "keep",
        parents: list[str] | None = None,
    ) -> str:
        if not conn.in_transaction:
            raise RuntimeError("ArtifactStore.put must run inside a transaction")
        digest = DIGEST_PREFIX + hashlib.sha256(data).hexdigest()
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.path(digest)
        if not target.exists():
            fd, tmp = tempfile.mkstemp(dir=self.root, prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, target)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        exists = conn.execute("SELECT 1 FROM artifacts WHERE digest = ?", (digest,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO artifacts (digest, artifact_id, media_type, bytes, produced_by_task, produced_by_attempt,"
                " flow_label_json, retention, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    digest,
                    new_id("artifact"),
                    media_type,
                    len(data),
                    produced_by_task,
                    produced_by_attempt,
                    json.dumps(flow_label or DEFAULT_LABEL, sort_keys=True),
                    retention,
                    utc_now(),
                ),
            )
            for parent in parents or []:
                conn.execute("INSERT OR IGNORE INTO artifact_parents (child, parent) VALUES (?, ?)", (digest, parent))
        return digest
