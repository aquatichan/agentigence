"""``ih`` command-line entry point.

H01 ships ``ih init`` and ``ih doctor``. Later handoffs add run, claims, bundle,
pkg and eval commands (docs/13 §3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from intelligence_harness import __version__

from . import doctor as doctor_checks
from .exit_codes import ExitCode

app = typer.Typer(
    name="ih",
    help="Intelligence Harness: research workflows with an evidence ledger.",
    no_args_is_help=True,
    add_completion=False,
)

PROJECT_DIR_NAME = ".ih"
PROJECT_CONFIG = "project.json"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"ih {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version and exit.")
    ] = False,
) -> None:
    """Intelligence Harness."""


@app.command()
def init(
    path: Annotated[Path, typer.Argument(help="Project directory (created if missing).")] = Path("."),
) -> None:
    """Create an ih project: a .ih/ directory holding runs and local config."""
    project = path.resolve()
    state_dir = project / PROJECT_DIR_NAME
    config = state_dir / PROJECT_CONFIG
    if config.exists():
        typer.echo(f"already initialised: {state_dir}")
        raise typer.Exit(ExitCode.OK)
    (state_dir / "runs").mkdir(parents=True, exist_ok=True)
    (state_dir / "artifacts").mkdir(exist_ok=True)
    config.write_text(
        json.dumps({"schema_version": "0.1", "ih_version": __version__}, indent=2) + "\n", encoding="utf-8"
    )
    gitignore = state_dir / ".gitignore"
    gitignore.write_text("runs/\nartifacts/\n", encoding="utf-8")
    typer.echo(f"initialised {state_dir}")


@app.command()
def doctor(
    path: Annotated[Path, typer.Argument(help="Project directory.")] = Path("."),
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Check Python, SQLite WAL support, lockfile, offline mode and provider credentials (never printed)."""
    checks = doctor_checks.run_all(path.resolve())
    if as_json:
        typer.echo(json.dumps([c.__dict__ for c in checks], indent=2))
    else:
        marks = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}
        for c in checks:
            typer.echo(f"[{marks[c.status]}] {c.name}: {c.detail}")
    if any(c.status == "fail" for c in checks):
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


def _register_brief_commands() -> None:
    from . import brief_cmds

    app.add_typer(brief_cmds.run_app, name="run")
    app.add_typer(brief_cmds.obligations_app, name="obligations")
    app.add_typer(brief_cmds.pkg_app, name="pkg")
    app.command("brief")(brief_cmds.brief)

    from . import bundle_cmds

    app.add_typer(bundle_cmds.bundle_app, name="bundle")
    app.add_typer(bundle_cmds.key_app, name="key")
    app.add_typer(bundle_cmds.claim_app, name="claim")


_register_brief_commands()


if __name__ == "__main__":  # pragma: no cover
    app()
