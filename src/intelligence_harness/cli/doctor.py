"""Environment checks for ``ih doctor``.

Each check returns a ``Check`` with a status of ok, warn or fail. Nothing here
prints or returns a secret value: provider credentials are reported only as
present or absent.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Status = Literal["ok", "warn", "fail"]

MIN_SQLITE = (3, 35, 0)  # RETURNING, and generally sane WAL behaviour
SUPPORTED_PYTHON = ((3, 12), (3, 13))
PROVIDER_ENV_VARS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY")
LOCKFILE_NAME = "ih.lock.json"


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    detail: str


def check_python(version: tuple[int, int] | None = None) -> Check:
    major_minor = version or (sys.version_info.major, sys.version_info.minor)
    text = f"{major_minor[0]}.{major_minor[1]}"
    if major_minor in SUPPORTED_PYTHON:
        return Check("python", "ok", text)
    return Check("python", "fail", f"{text} (need 3.12 or 3.13)")


def check_sqlite(project: Path | None = None) -> Check:
    """Probe WAL on the project's own filesystem, where it can actually fail (e.g. network mounts)."""
    version = sqlite3.sqlite_version_info
    text = ".".join(map(str, version))
    if version < MIN_SQLITE:
        return Check("sqlite", "fail", f"{text} (need >= {'.'.join(map(str, MIN_SQLITE))})")
    probe_parent = project if project is not None and project.is_dir() else None
    with tempfile.TemporaryDirectory(dir=probe_parent, prefix=".ih-probe-") as tmp:
        conn = sqlite3.connect(Path(tmp) / "probe.db")
        try:
            mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        finally:
            conn.close()
    if str(mode).lower() != "wal":
        return Check("sqlite", "fail", f"{text}, WAL unavailable (journal_mode={mode})")
    return Check("sqlite", "ok", f"{text}, WAL supported")


def check_lockfile(project: Path) -> Check:
    path = project / LOCKFILE_NAME
    if path.is_file():
        return Check("lockfile", "ok", str(path))
    return Check("lockfile", "warn", f"{LOCKFILE_NAME} not found (created by `ih pkg lock` once packages exist)")


def offline_requested(env: dict[str, str] | None = None) -> bool:
    value = (env if env is not None else dict(os.environ)).get("IH_OFFLINE", "")
    return value.lower() in {"1", "true", "yes"}


def check_offline(env: dict[str, str] | None = None) -> Check:
    if offline_requested(env):
        return Check("offline", "ok", "offline mode on (IH_OFFLINE): cloud-routed tasks will be refused")
    return Check("offline", "ok", "offline mode off (set IH_OFFLINE=1 to refuse all cloud-routed work)")


def check_providers(env: dict[str, str] | None = None) -> Check:
    source = env if env is not None else dict(os.environ)
    present = [name for name in PROVIDER_ENV_VARS if source.get(name)]
    if not present:
        return Check("providers", "warn", "no provider credentials found; only mock and local runs are possible")
    return Check("providers", "ok", "credentials present for: " + ", ".join(present))


def run_all(project: Path, env: dict[str, str] | None = None) -> list[Check]:
    return [
        check_python(),
        check_sqlite(project),
        check_lockfile(project),
        check_offline(env),
        check_providers(env),
    ]
