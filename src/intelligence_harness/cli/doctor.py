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
from datetime import date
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


def check_routing(project: Path) -> Check:
    """docs/09 §2: evaluation runs are refused when routing uses an id that is not a pinned snapshot (ADR-027)."""
    from intelligence_harness.providers.routing import RoutingError, load_routing

    override = project / "config" / "routing.yaml"
    try:
        routing = load_routing(override if override.is_file() else None)
    except (RoutingError, OSError, ValueError, TypeError, AttributeError) as exc:
        return Check("routing", "fail", f"routing table unreadable: {type(exc).__name__}: {exc}")
    where = str(override) if override.is_file() else "shipped default"
    bad = routing.unpinned()
    if bad:
        names = ", ".join(f"{r.tier}={r.model}" for r in bad)
        return Check("routing", "warn", f"{where}: not pinned ({names}); not usable for evaluation runs (ADR-027)")
    return Check("routing", "ok", f"{where}: {len(routing.tiers)} tiers, all pinned snapshots")


def check_prices(project: Path, today: date | None = None) -> Check:
    """docs/09 §1 rule 4: the price table is dated; re-verify it before each release."""
    from intelligence_harness.providers.pricing import load_prices

    override = project / "config" / "prices.yaml"
    try:
        table = load_prices(override if override.is_file() else None)
        age = ((today or date.today()) - date.fromisoformat(table.as_of)).days
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        return Check("prices", "fail", f"price table unreadable: {type(exc).__name__}: {exc}")
    text = f"price table as of {table.as_of} ({table.digest[:15]}...)"
    if age > 30:
        return Check("prices", "warn", f"{text} is {age} days old; re-verify prices")
    return Check("prices", "ok", text)


def run_all(project: Path, env: dict[str, str] | None = None) -> list[Check]:
    return [
        check_python(),
        check_sqlite(project),
        check_lockfile(project),
        check_offline(env),
        check_providers(env),
        check_routing(project),
        check_prices(project),
    ]
