"""``ih run``, ``ih obligations``, ``ih brief`` and ``ih pkg`` for the claim-support brief (H08, ADR-029)."""

from __future__ import annotations

import json
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, Any

import typer

from .exit_codes import ExitCode

run_app = typer.Typer(help="Create and drive runs of the claim-support brief.", no_args_is_help=True)
obligations_app = typer.Typer(help="Review the obligations a run proposes.", no_args_is_help=True)
pkg_app = typer.Typer(help="Package tooling: validate, conform, lock.", no_args_is_help=True)

Project = Annotated[Path, typer.Option("--project", help="Project directory (holds .ih/).")]


def _runtime(
    project: Path, stack: ExitStack, *, live: bool = True, record: Path | None = None, replay: Path | None = None
) -> Any:
    """The live runtime: Anthropic for models, http.fetch for URLs (recorded or replayed when asked).

    ``live=False`` opens the project with no receivers, for commands that only read or record decisions; they
    need no credentials and can send nothing."""
    from intelligence_harness.brief.runtime import BriefRuntime

    if not live:
        rt0 = BriefRuntime(project.resolve(), [])
        stack.callback(rt0.close)
        return rt0
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter
    from intelligence_harness.retrieval.receivers import FetchReceiver
    from intelligence_harness.retrieval.recording import Recording, RecordingReceiver, ReplayReceiver

    model = stack.enter_context(AnthropicMessagesAdapter())
    fetch: Any = stack.enter_context(FetchReceiver())
    if replay is not None:
        fetch = ReplayReceiver.like(fetch, Recording(replay))
    elif record is not None:
        fetch = RecordingReceiver(fetch, Recording(record))
    rt = BriefRuntime(project.resolve(), [model, fetch])
    stack.callback(rt.close)
    return rt


def _after_advance(rt: Any, run_id: str, project: Path) -> None:
    from intelligence_harness.brief import review

    state = rt.ctrl.run_state(run_id)
    typer.echo(f"run {run_id}: {state}")
    if state == "AWAITING_OBLIGATION_APPROVAL":
        rows = review.rows(rt.ctrl, run_id)
        typer.echo(review.table(rows))
        out = project / f"review-{run_id}.json"
        out.write_text(review.edit_file(run_id, rows), encoding="utf-8")
        typer.echo(
            f"\nEdit {out} if you want, then run:\n"
            f"  ih obligations review {run_id} --apply {out} --approver <your name>"
        )
    elif state in ("COMPLETED", "PARTIAL", "FAILED"):
        typer.echo(json.dumps(rt.summary(run_id), indent=1))
        typer.echo(f"Read the brief: ih brief {run_id}")


@run_app.command("create")
def run_create(
    draft: Annotated[Path, typer.Option("--draft", help="The draft (markdown or text).")],
    sources: Annotated[
        Path,
        typer.Option("--sources", help="Sources: a source-list.v1 file or a JSON list of entries with path/url/doi."),
    ],
    project: Project = Path("."),
    budget: Annotated[
        float | None, typer.Option("--budget", help="Run budget in USD (default: the workflow's).")
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", help="Allow sending the draft and sources to the destinations listed.")
    ] = False,
    record: Annotated[
        Path | None, typer.Option("--record", help="Record every fetch response here for replay.")
    ] = None,
    replay: Annotated[
        Path | None, typer.Option("--replay", help="Serve fetches from this recording; nothing is sent.")
    ] = None,
) -> None:
    """Create a claim-support-brief run, start it, and stop at obligation review."""
    from intelligence_harness.brief import sourcelist

    raw = json.loads(sources.read_text(encoding="utf-8"))
    try:
        source_bytes = (
            sources.read_bytes()
            if isinstance(raw, dict) and raw.get("format") == sourcelist.FORMAT
            else sourcelist.build(raw if isinstance(raw, list) else raw["sources"], sources.parent)
        )
        entries = sourcelist.parse(source_bytes)
    except ValueError as exc:
        typer.echo(f"source list refused: {exc}", err=True)
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from None
    # Ask before opening any receiver: no credentials are needed, and nothing is opened, until the person agrees
    # (review minor 14). The runtime then checks that its receivers send to exactly the destinations agreed.
    from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter
    from intelligence_harness.retrieval.receivers import FetchReceiver

    send_to = sorted(
        {AnthropicMessagesAdapter.destination} | ({FetchReceiver.destination} if any(e.url for e in entries) else set())
    )
    typer.echo("This run sends the draft and source text to: " + ", ".join(send_to))
    files = [e.file_name for e in entries if e.file_name]
    if files:
        typer.echo("Local files included: " + ", ".join(files))
    if not yes and not typer.confirm("Proceed?", default=False):
        raise typer.Exit(ExitCode.VALIDATION_ERROR)
    with ExitStack() as stack:
        rt = _runtime(project, stack, record=record, replay=replay)
        if rt.destinations(source_bytes) != send_to:
            typer.echo(f"internal error: receivers send to {rt.destinations(source_bytes)}, not {send_to}", err=True)
            raise typer.Exit(ExitCode.VALIDATION_ERROR)
        run_id = rt.create(draft.read_bytes(), source_bytes, send_to=send_to, budget_usd=budget)
        rt.advance(run_id)
        _after_advance(rt, run_id, project)


@run_app.command("resume")
def run_resume(
    run_id: str,
    project: Project = Path("."),
    replay: Annotated[Path | None, typer.Option("--replay")] = None,
    record: Annotated[Path | None, typer.Option("--record")] = None,
) -> None:
    """Continue a run (after obligation review, or after a crash)."""
    with ExitStack() as stack:
        rt = _runtime(project, stack, record=record, replay=replay)
        if rt.ctrl.run_state(run_id) == "PAUSED":
            rt.ctrl.resume(run_id)
        rt.advance(run_id)
        _after_advance(rt, run_id, project)


@run_app.command("status")
def run_status(run_id: str, project: Project = Path(".")) -> None:
    """State, claims, spend, and task counts by state."""
    with ExitStack() as stack:
        rt = _runtime(project, stack, live=False)
        counts: dict[str, int] = {}
        for t in rt.ctrl.tasks(run_id):
            counts[t["state"]] = counts.get(t["state"], 0) + 1
        typer.echo(json.dumps({**rt.summary(run_id), "tasks": counts}, indent=1))


@obligations_app.command("review")
def obligations_review(
    run_id: str,
    project: Project = Path("."),
    apply: Annotated[Path | None, typer.Option("--apply", help="An edited review file to apply.")] = None,
    approver: Annotated[str | None, typer.Option("--approver", help="Your name; recorded as human:<name>.")] = None,
) -> None:
    """Show the proposed obligations as plain-language rows, or apply an edited review file."""
    from intelligence_harness.brief import review

    with ExitStack() as stack:
        rt = _runtime(project, stack, live=False)
        if apply is None:
            rows = review.rows(rt.ctrl, run_id)
            typer.echo(review.table(rows))
            out = project / f"review-{run_id}.json"
            out.write_text(review.edit_file(run_id, rows), encoding="utf-8")
            typer.echo(f"\nEditable copy: {out}")
            return
        if not approver:
            typer.echo("--approver is required with --apply", err=True)
            raise typer.Exit(ExitCode.VALIDATION_ERROR)
        draft = rt.binder.draft_text(run_id)
        doc = json.loads(apply.read_text(encoding="utf-8"))
        done = review.apply(rt.ctrl, rt.ledger, run_id, doc, approver, draft=draft)
        typer.echo(json.dumps(done, indent=1))
        typer.echo(f"Continue: ih run resume {run_id}")


def brief(
    run_id: str,
    project: Project = Path("."),
    out: Annotated[Path | None, typer.Option("--out", help="Write the markdown here.")] = None,
) -> None:
    """Print the rendered brief, if the export decision allows it (ADR-025 §4)."""
    with ExitStack() as stack:
        rt = _runtime(project, stack, live=False)
        decision = rt.ctrl.gate_evaluator.decide_export(run_id, rt.ctrl.graph(run_id))
        md = rt.binder.markdown(run_id)
        if not decision.report_allowed or md is None:
            typer.echo("report refused: " + "; ".join(decision.reasons or ("not rendered",)), err=True)
            raise typer.Exit(ExitCode.VALIDATION_ERROR)
        if out is not None:
            out.write_text(md, encoding="utf-8")
        typer.echo(md)


@pkg_app.command("lock")
def pkg_lock(
    check: Annotated[bool, typer.Option("--check", help="Exit 1 if ih.lock.json is out of date.")] = False,
) -> None:
    """Recompute every package digest, write them into the workflows, and write ih.lock.json."""
    from intelligence_harness.catalogue import build_lock
    from intelligence_harness.core.paths import catalogue_dir, lockfile_path

    path = lockfile_path()
    if check:
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "packages"
            shutil.copytree(catalogue_dir(), copy)
            data, rewritten = build_lock(copy)
        if rewritten or not path.is_file() or path.read_bytes() != data:
            typer.echo("ih.lock.json or a workflow's package digests are out of date: run `ih pkg lock`", err=True)
            raise typer.Exit(1)
        typer.echo("lock is current")
        return
    data, rewritten = build_lock()
    path.write_bytes(data)
    for w in rewritten:
        typer.echo(f"updated {w}")
    typer.echo(f"wrote {path}")


@pkg_app.command("validate")
def pkg_validate(directory: Path) -> None:
    """Schema-check a package's manifest and contracts."""
    from intelligence_harness.catalogue import PackageError, load_unpinned

    try:
        pkg = load_unpinned(directory)
    except PackageError as exc:
        for p in exc.problems:
            typer.echo(p, err=True)
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from None
    typer.echo(f"schema-valid {pkg.id}@{pkg.version} {pkg.digest}")


@pkg_app.command("conform")
def pkg_conform(
    directory: Path,
    live: Annotated[
        bool, typer.Option("--live", help="Run the meaning fixtures against the routed model (spends money).")
    ] = False,
    k: Annotated[int, typer.Option("--k")] = 3,
    max_usd: Annotated[float, typer.Option("--max-usd")] = 1.0,
    out: Annotated[Path | None, typer.Option("--out", help="Write the eval-result JSON here.")] = None,
) -> None:
    """Structural checks; with --live, k repeats of every meaning fixture (docs/10 §3)."""
    from intelligence_harness.brief import conform

    with ExitStack() as stack:
        receiver = None
        if live:
            from intelligence_harness.providers.anthropic import AnthropicMessagesAdapter

            receiver = stack.enter_context(AnthropicMessagesAdapter())
        report = conform.run(directory, receiver=receiver, k=k, max_usd=max_usd)
    for p in report.problems:
        typer.echo(f"problem: {p}", err=True)
    for r in report.rows:  # every failed fixture run, with the grader's reason, so a failure can be read
        if r["outcome"] != "success":
            typer.echo(f"failed: {r['task_id']} ({r['group']}) repeat {r['repeat']}: {r['note']}", err=True)
    typer.echo(f"{report.package} {report.digest}: {report.status()}")
    if report.agreement is not None:
        typer.echo(
            f"agreement {report.agreement:.3f} · stability {report.stability:.3f}"
            f" · spent ${report.spent_usd_micros / 1e6:.4f}"
        )
    if out is not None:
        out.write_text(json.dumps(conform.eval_result(report), indent=1) + "\n", encoding="utf-8")
    if report.problems or report.incomplete or (live and not report.passed):
        raise typer.Exit(1)
