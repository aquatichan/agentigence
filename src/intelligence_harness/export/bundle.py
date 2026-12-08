"""``ih bundle export``: write a run bundle a recipient can verify offline (ADR-030 §1 to §6).

The bundle is written to a temporary directory next to ``out`` and renamed into place at the end, so a failed
export leaves nothing that looks like a bundle. The ledger is pinned to the event chain by a
``bundle.ledger_pinned`` event recorded just before the events are read.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from intelligence_harness.control.controller import Controller
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.ledger.records import LedgerSnapshot
from intelligence_harness.ledger.store import EMPTY_DIGEST, Ledger
from intelligence_harness.store import events

from . import signing

FINAL_STATES = ("COMPLETED", "PARTIAL", "FAILED", "CANCELLED")
PIN_EVENT = "bundle.ledger_pinned"
INCLUDED, REDACTED, PRIVATE = "included", "redacted", "private_reference"
SHINGLE = 40  # characters of a never_export text that may not appear verbatim in any exported file
LEDGER_FILES = ("claims", "reviews", "objections", "sources")
LIMIT_BROKERED = (
    "Completeness holds for brokered inputs only. A model's parametric knowledge is an undeclared read and"
    " cannot be tracked (docs/01 §8)."
)

# The report hook returns the rendered document and its markdown, or (None, None) when there is none.
ReportHook = Callable[[str], tuple[dict[str, Any] | None, str | None]]


class ExportError(ValueError):
    pass


@dataclass(frozen=True)
class ExportResult:
    path: Path
    files: int
    report_included: bool
    reasons: tuple[str, ...]
    withheld: int
    signed_by: str | None


def _ws(text: str) -> str:
    return " ".join(text.split())


def _shingles(text: str) -> set[str]:
    t = _ws(text)
    return {t[i : i + SHINGLE] for i in range(0, max(len(t) - SHINGLE + 1, 0))}


def _quotes_any(text: str, shingles: set[str]) -> bool:
    t = _ws(text)
    return any(t[i : i + SHINGLE] in shingles for i in range(0, max(len(t) - SHINGLE + 1, 0)))


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for k, v in value.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _texts(path: str, blob: bytes) -> list[str]:
    """The text of a file as written, and for JSON files also its decoded string values (escapes undone)."""
    out = [blob.decode("utf-8", "replace")]
    if path.endswith((".json", ".jsonl")):
        for line in blob.splitlines() if path.endswith(".jsonl") else [blob]:
            try:
                out.append("\n".join(_strings(json.loads(line))))
            except ValueError:
                continue
    return out


def _leak_check(files: Mapping[str, bytes], never: set[str], read: Callable[[str], bytes]) -> None:
    """H10 failure condition: no never_export bytes, verbatim or as a 40-character quote, in any file written."""
    if not never:
        return
    raw = [read(d) for d in sorted(never)]
    shingles = set().union(*(_shingles(r.decode("utf-8", "replace")) for r in raw))
    for path, blob in files.items():
        if any(r and r in blob for r in raw) or any(_quotes_any(t, shingles) for t in _texts(path, blob)):
            raise ExportError(f"{path} quotes a never_export source; this run cannot be exported without disclosing it")


class _Collector:
    """Artifacts of one run and the export class of each (ADR-030 §3)."""

    def __init__(self, ctrl: Controller, ledger: Ledger, run_id: str) -> None:
        self.c, self.ledger, self.run_id = ctrl, ledger, run_id
        self.conn = ctrl.conn
        self.kind: dict[str, str] = {}  # digest -> "source" | "model" | "result" | "input" | "other"

    def _add(self, digest: str | None, kind: str) -> None:
        if not digest or digest == EMPTY_DIGEST:
            return
        if self.conn.execute("SELECT 1 FROM artifacts WHERE digest = ?", (digest,)).fetchone() is None:
            return
        # A source classification wins: the same bytes reached as a model response are still source bytes.
        if self.kind.get(digest) != "source":
            self.kind[digest] = kind

    def collect(self, skip: Iterable[str]) -> dict[str, str]:
        q = self.conn.execute
        for r in q("SELECT name, digest FROM run_inputs WHERE run_id = ?", (self.run_id,)):
            self._add(r["digest"], "source" if r["name"] == "sources" else "input")
        for r in q("SELECT content_digest, retrieval_digest FROM sources WHERE run_id = ?", (self.run_id,)):
            self._add(r["content_digest"], "source")
            self._add(r["retrieval_digest"], "source")
        for r in q(
            "SELECT a.response_artifact, g.effect FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
            " JOIN grants g ON g.grant_id = a.grant_id WHERE t.run_id = ?",
            (self.run_id,),
        ):
            self._add(r["response_artifact"], "model" if r["effect"] == "model_call" else "source")
        for r in q(
            "SELECT r.artifact_digest FROM task_results r JOIN tasks t ON t.task_id = r.task_id WHERE t.run_id = ?",
            (self.run_id,),
        ):
            self._add(r["artifact_digest"], "result")
        for r in q("SELECT payload_json FROM events WHERE run_id = ?", (self.run_id,)):
            for d in _digests_in(json.loads(r["payload_json"])):
                if d not in self.kind:
                    self._add(d, "other")
        for d in list(self.kind):  # parents of anything kept (an extraction's raw bytes)
            for r in q("SELECT parent FROM artifact_parents WHERE child = ?", (d,)):
                self._add(r["parent"], self.kind[d])
        for d in skip:
            self.kind.pop(d, None)
        return dict(sorted(self.kind.items()))


def _digests_in(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        if value.startswith("sha256:") and len(value) == 71:
            yield value
    elif isinstance(value, Mapping):
        for v in value.values():
            yield from _digests_in(v)
    elif isinstance(value, list):
        for v in value:
            yield from _digests_in(v)


def _never(conn: Any, kinds: Mapping[str, str], declared: Iterable[str]) -> set[str]:
    """Declared never_export digests, artifacts stored with that retention, and everything derived from them."""
    never = {d for d in declared if d in kinds}
    for d in kinds:
        row = conn.execute("SELECT retention FROM artifacts WHERE digest = ?", (d,)).fetchone()
        if row and row["retention"] == "never_export":
            never.add(d)
    grew = True
    while grew:
        grew = False
        for d in kinds:
            if d in never:
                continue
            parents = {r["parent"] for r in conn.execute("SELECT parent FROM artifact_parents WHERE child = ?", (d,))}
            if parents & never:
                never.add(d)
                grew = True
    return never


def _derived_records(snap: LedgerSnapshot, never: set[str]) -> list[str]:
    """Ledger records that cite, quote or summarise a never_export source (review B1, ADR-030 §3)."""
    if not never:
        return []
    ids = {sid for sid, src in snap.sources.items() if src.content_digest in never}
    grew = True
    while grew:  # extracted text sources point at their parent source
        grew = False
        for sid, src in snap.sources.items():
            if sid not in ids and src.retrieval_kind == "extraction" and src.retrieval_ref in ids:
                ids.add(sid)
                grew = True

    def touches(locs: Iterable[Any]) -> bool:
        return any(loc.source_id in ids or loc.content_digest in never for loc in locs)

    out = [
        c.ref
        for c in snap.claims
        if touches(e.locator for e in c.evidence) or any(d.digest in never for d in c.depends_on)
    ]
    out += [o.objection_id for o in snap.objections if touches(o.evidence)]
    out += [r.review_id for r in snap.reviews if set(r.subject_digests) & never or set(r.subject_ids) & ids]
    return out


def _class(
    conn: Any, digest: str, kind: str, *, include_sources: bool, never: set[str], tainted: bool, sources_input: str
) -> str:
    if digest in never:
        return PRIVATE
    if digest == sources_input and tainted:
        return PRIVATE  # the source list embeds the bytes of every file source, the never_export ones included
    row = conn.execute("SELECT retention FROM artifacts WHERE digest = ?", (digest,)).fetchone()
    retention = row["retention"] if row else "keep"
    if retention == "delete_after_run":
        return PRIVATE
    if retention == "redact_on_export":
        return REDACTED
    if kind == "source":
        return INCLUDED if include_sources else PRIVATE
    if tainted and kind in ("model", "result", "other"):
        return PRIVATE  # they may quote a never_export source (ADR-030 §3)
    return INCLUDED


def spend_of(attempts: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    """The manifest's spend, from the attempt rows (the verifier recomputes it from ledger/attempts.jsonl)."""
    settled = held = unresolvable = 0
    for a in attempts:
        if a["state"] == "SETTLED":
            settled += int(a["settled_usd_micros"] or 0)
        elif a["state"] in ("RESERVED", "DISPATCHED", "UNCERTAIN", "ACKNOWLEDGED"):
            held += int(a["reservation_usd_micros"] or 0)
        elif a["state"] in ("UNRESOLVABLE", "ABANDONED"):
            unresolvable += int(a["reservation_usd_micros"] or 0)
    return {"settled_usd": settled / 1e6, "held_usd": held / 1e6, "unresolvable_charged_usd": unresolvable / 1e6}


def _ended_at(conn: Any, run_id: str) -> str | None:
    row = conn.execute(
        "SELECT at FROM events WHERE run_id = ? AND type = 'run.transition' AND to_state IN (?,?,?,?)"
        " ORDER BY seq DESC LIMIT 1",
        (run_id, *FINAL_STATES),
    ).fetchone()
    return str(row["at"]) if row else None


def report_problems(doc: Mapping[str, Any], snap: LedgerSnapshot, allow: Mapping[str, str]) -> list[str]:
    """Why ``doc`` may not leave as this ledger's report: export.v1 run again over this exact ledger (T-REP-1/2)."""
    from intelligence_harness.gates.engine import evaluate_brief, load_policy
    from intelligence_harness.gates.export import evaluate_export

    if doc.get("ledger_digest") != snap.digest:
        return ["the report was not rendered from this ledger"]
    evidence = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, allow)
    result = evaluate_export("export_gate", load_policy("export.v1"), snap, dict(doc), evidence)
    if result.verdict in ("PASS", "WARN"):
        return []
    return [f"export.v1 {result.verdict}: {r}" for r in result.reasons] or [f"export.v1 {result.verdict}"]


def _jsonl(rows: Iterable[Mapping[str, Any]]) -> bytes:
    return b"".join(canonical_json(dict(r)) + b"\n" for r in rows)


def _notice(
    final_state: str, reasons: tuple[str, ...], withheld: list[tuple[str, str]], signed: bool, incomplete: list[str]
) -> str:
    lines = ["# What this bundle proves", "", f"- {LIMIT_BROKERED}"]
    if signed:
        lines.append(
            "- The checkpoint is signed. The signature covers bundle.json, which lists every file with its digest."
            " It means only that someone holding the private key signed it. Nothing here protects, rotates or"
            " revokes keys."
        )
    else:
        lines.append(
            "- The bundle is not signed. `ih bundle verify` can show that its files, events, ledger and R-levels"
            " agree with each other. Anyone can rebuild a consistent bundle, so it shows nothing about who made it."
            " Three things are tied to nothing but their own digest, so in an unsigned bundle they can be edited"
            " freely: report/brief.md (brief.json is re-checked, the markdown is not re-rendered), this NOTICE.md,"
            " and the settled amounts in ledger/attempts.jsonl."
        )
    lines.append(f"- Final state of the run: {final_state}.")
    if incomplete:
        lines.append(f"- {len(incomplete)} task(s) did not complete: {', '.join(incomplete)}.")
    if reasons:
        lines += ["", "## The report is not in this bundle", ""] + [f"- {r}" for r in reasons]
    if withheld:
        lines += [
            "",
            "## Withheld files",
            "",
            "These files are listed in bundle.json but their bytes are not included. Their digests stay visible in"
            " the event log and the ledger, so a short secret stored as an artifact could be guessed from its digest.",
            "",
        ]
        lines += [f"- `{p}` ({c})" for p, c in withheld]
        lines += [
            "",
            "Withholding a source's bytes does not stop the report and the model replies in this bundle from quoting"
            " it. Only a source marked never_export is kept out of every file.",
        ]
    return "\n".join(lines) + "\n"


def export_bundle(
    ctrl: Controller,
    ledger: Ledger,
    run_id: str,
    out: Path,
    *,
    report: ReportHook | None = None,
    never_export: Iterable[str] = (),
    include_sources: bool = False,
    extra_files: Mapping[str, bytes] | None = None,
    signing_key: Path | None = None,
) -> ExportResult:
    """Write ``out`` (which must not exist). Raises ExportError, leaving nothing at ``out``, on any refusal."""
    out = Path(out)
    if out.exists():
        raise ExportError(f"{out} already exists")
    state = ctrl.run_state(run_id)
    if state not in FINAL_STATES:
        raise ExportError(f"run {run_id} is {state}; only a finished run can be exported")
    key = signing.load_private(signing_key) if signing_key is not None else None

    # The report: decided by ADR-025 §4. The bundle itself is always allowed for a finished run.
    reasons: tuple[str, ...]
    if ctrl.gate_evaluator is None or report is None:
        allowed, reasons = False, ("this workflow renders no report",)
    else:
        decision = ctrl.gate_evaluator.decide_export(run_id, ctrl.graph(run_id))  # type: ignore[attr-defined]
        allowed, reasons = bool(decision.report_allowed), tuple(decision.reasons)
    snap = ledger.refresh(run_id)
    snap_bytes = canonical_json(snap.to_json())
    conn = ctrl.conn
    run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()

    files: dict[str, bytes] = {}  # path -> bytes, for every file that is written
    entries: list[dict[str, Any]] = []
    withheld: list[tuple[str, str]] = []

    def put(path: str, data: bytes) -> None:
        files[path] = data
        entries.append({"path": path, "digest": sha256_bytes(data), "export": INCLUDED})

    wf_bytes = ctrl.artifacts.read(run["workflow_digest"])
    lock_bytes = ctrl.artifacts.read(run["lock_digest"])
    kinds = _Collector(ctrl, ledger, run_id).collect(skip=(run["workflow_digest"], run["lock_digest"]))
    never = _never(conn, kinds, never_export)
    tainted = bool(never)
    derived = _derived_records(snap, never)
    if derived:
        raise ExportError(
            "the ledger holds records derived from a never_export source (" + ", ".join(derived[:5]) + "): check"
            " results, objections and reviews quote or summarise it, and v0.1 has no redacted ledger view"
        )
    if tainted and allowed:
        allowed = False
        reasons = (*reasons, "the run read a never_export source, and the report quotes its sources")
    sources_input = next(
        (
            r["digest"]
            for r in conn.execute("SELECT digest FROM run_inputs WHERE run_id = ? AND name = 'sources'", (run_id,))
        ),
        "",
    )
    for d, kind in kinds.items():
        cls = _class(
            conn, d, kind, include_sources=include_sources, never=never, tainted=tainted, sources_input=sources_input
        )
        path = f"artifacts/{d.removeprefix('sha256:')}"
        if cls == INCLUDED:
            put(path, ctrl.artifacts.read(d))
        else:
            entries.append({"path": path, "digest": d, "export": cls})
            withheld.append((path, cls))

    put("workflow.json", wf_bytes)
    put("lock.json", lock_bytes)
    put("ledger/snapshot.json", snap_bytes)
    data = snap.to_json()
    put("ledger/claims.jsonl", _jsonl(data["claims"]))
    put("ledger/reviews.jsonl", _jsonl(data["reviews"]))
    put("ledger/objections.jsonl", _jsonl(data["objections"]))
    put("ledger/sources.jsonl", _jsonl(data["sources"][k] for k in sorted(data["sources"])))
    attempts = conn.execute(
        "SELECT a.* FROM attempts a JOIN tasks t ON t.task_id = a.task_id WHERE t.run_id = ? ORDER BY a.created_at,"
        " a.attempt_id",
        (run_id,),
    ).fetchall()
    put("ledger/attempts.jsonl", _jsonl({k: a[k] for k in a.keys()} for a in attempts))  # noqa: SIM118 (sqlite3.Row)
    put("ledger/allowlist.json", canonical_json(dict(sorted(ledger.allow.items()))))
    for path, blob in sorted((extra_files or {}).items()):
        put(path, blob)
    if allowed and report is not None:
        doc, md = report(run_id)
        problems = report_problems(doc, snap, ledger.allow) if doc is not None else []
        if doc is None or md is None:
            allowed, reasons = False, (*reasons, "no rendered report")
        elif problems:
            allowed, reasons = False, (*reasons, *problems)  # the anchor check, run again at export (H10 §4)
        else:
            put("report/brief.json", canonical_json(doc))
            put("report/brief.md", md.encode("utf-8"))

    incomplete = [
        str(r["task_id"])
        for r in conn.execute(
            "SELECT task_id FROM tasks WHERE run_id = ? AND state NOT IN ('COMPLETED','SKIPPED') ORDER BY task_id",
            (run_id,),
        )
    ]
    put("NOTICE.md", _notice(state, () if allowed else reasons, withheld, key is not None, incomplete).encode("utf-8"))

    # Every refusal check runs before the pin, so a refused export writes nothing to the run (review m7). The pin
    # event carries only a digest, so scanning the events read now covers the events written.
    pre = events.list_events(conn, run_id)
    _leak_check({**files, "events.jsonl": _jsonl(r.to_json() for r in pre)}, never, ctrl.artifacts.read)
    current = [c for c in snap.claims if c.status == "current"]
    workflow = json.loads(wf_bytes)
    manifest: dict[str, Any] = {
        "schema_version": "0.1",
        "run_id": run_id,
        "mode": run["mode"],
        "workflow": {"id": workflow["workflow_id"], "version": workflow["version"], "digest": run["workflow_digest"]},
        "lock_digest": run["lock_digest"],
        "started_at": run["created_at"],
        "final_state": state,
        "files": [],
        "event_log_head": pre[-1].hash,
        "checkpoint_signature": None,
        "spend": spend_of([{k: a[k] for k in a.keys()} for a in attempts]),  # noqa: SIM118 (sqlite3.Row)
        "claims_by_level": dict(sorted(Counter(c.reproduction_level for c in current).items())),
        "open_objections": sum(1 for o in snap.objections if o.status == "open"),
        "not_checked": sorted(c.ref for c in current if c.support_status == "not_checked"),
        "incomplete_tasks": incomplete,
    }
    ended = _ended_at(conn, run_id)
    if ended:
        manifest["ended_at"] = ended
    from intelligence_harness.core import schemas

    problems = schemas.errors("run-bundle", {**manifest, "files": entries})
    if problems:
        raise ExportError("bundle.json is not valid: " + "; ".join(problems))

    # Pin the ledger to the chain, then read the chain up to this export's own pin: a concurrent export's later
    # pin must not end up in this bundle (review m7).
    with ctrl._txn() as tx:
        pin = events.append(
            tx,
            run_id=run_id,
            type=PIN_EVENT,
            actor="controller",
            subject_id=run_id,
            reason="ledger snapshot exported in a bundle",
            payload={"snapshot_digest": sha256_bytes(snap_bytes)},
        )
    records = [r for r in events.list_events(conn, run_id) if r.seq <= pin.seq]
    put("events.jsonl", _jsonl(r.to_json() for r in records))
    entries.sort(key=lambda e: e["path"])
    manifest["files"] = entries
    manifest["event_log_head"] = records[-1].hash
    if key is not None:  # the signature covers the whole manifest but itself (review B2)
        manifest["checkpoint_signature"] = signing.sign(key, signing.checkpoint(manifest))

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out.name}-", dir=out.parent))
    try:
        for path, blob in files.items():
            target = tmp / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
        (tmp / "bundle.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return ExportResult(
        path=out,
        files=len(files) + 1,
        report_included=allowed and "report/brief.md" in files,
        reasons=() if allowed else reasons,
        withheld=len(withheld),
        signed_by=signing.public_b64(key.public_key()) if key is not None else None,
    )
