"""``ih bundle``, ``ih key`` and ``ih claim`` (H10-slim, ADR-030)."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Annotated

import typer

from .brief_cmds import Project, _runtime
from .exit_codes import ExitCode

bundle_app = typer.Typer(help="Export a finished run as a bundle, or verify one offline.", no_args_is_help=True)
key_app = typer.Typer(help="Local signing keys for bundles.", no_args_is_help=True)
claim_app = typer.Typer(help="Look at one claim of a run.", no_args_is_help=True)


@bundle_app.command("export")
def bundle_export(
    run_id: str,
    out: Annotated[Path, typer.Option("--out", help="Directory to create; it must not exist.")],
    project: Project = Path("."),
    include_sources: Annotated[
        bool, typer.Option("--include-sources", help="Include source bytes (never the never_export ones).")
    ] = False,
    sign: Annotated[Path | None, typer.Option("--sign", help="Sign the checkpoint with this private key.")] = None,
) -> None:
    """Write a run bundle. The report goes in only if the export decision allows it."""
    from intelligence_harness.export.bundle import ExportError

    with ExitStack() as stack:
        rt = _runtime(project, stack, live=False)
        try:
            res = rt.export(run_id, out, include_sources=include_sources, signing_key=sign)
        except ExportError as exc:
            typer.echo(f"export refused: {exc}", err=True)
            raise typer.Exit(ExitCode.REFUSED_BY_POLICY) from exc
    typer.echo(f"wrote {res.path} ({res.files} files, {res.withheld} withheld)")
    if res.report_included:
        typer.echo("report included")
    else:
        typer.echo("report not included: " + "; ".join(res.reasons))
    if res.signed_by:
        typer.echo(f"signed by {res.signed_by}")


@bundle_app.command("verify")
def bundle_verify(
    directory: Path,
    trust: Annotated[
        str | None, typer.Option("--trust", help="Public key (base64) the signature must come from.")
    ] = None,
) -> None:
    """Check a bundle offline: files, event chain, ledger, R-levels, dependencies, report, signature."""
    from intelligence_harness.export.verify import verify_bundle

    verdict = verify_bundle(directory, trust=trust)
    for note in verdict.notes:
        typer.echo(f"note: {note}")
    for problem in verdict.problems:
        typer.echo(f"FAIL: {problem}")
    if not verdict.ok:
        typer.echo(f"{directory}: does not verify ({len(verdict.problems)} problem(s))")
        raise typer.Exit(ExitCode.INTEGRITY_FAILURE)
    typer.echo(f"{directory}: verifies")


@key_app.command("generate")
def key_generate(
    out: Annotated[Path, typer.Option("--out", help="Where to write the private key (must not exist).")],
) -> None:
    """Make an Ed25519 key. Keeping it safe is up to you: nothing here protects, rotates or revokes it."""
    from intelligence_harness.export import signing

    try:
        pub = signing.generate(out)
    except FileExistsError as exc:
        typer.echo(f"{out} already exists", err=True)
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
    typer.echo(f"private key: {out} (mode 0600)")
    typer.echo(f"public key: {pub}")


@claim_app.command("show")
def claim_show(run_id: str, claim_id: str, project: Project = Path(".")) -> None:
    """One claim as the brief shows it: status, level, passage, checks, objections."""
    with ExitStack() as stack:
        rt = _runtime(project, stack, live=False)
        try:
            typer.echo(rt.binder.claim_view(run_id, claim_id))
        except KeyError as exc:
            typer.echo(f"run {run_id} has no claim {claim_id}", err=True)
            raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
