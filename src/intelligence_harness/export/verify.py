"""``ih bundle verify``: check a run bundle offline (ADR-030 §4).

It reads only the bundle directory. It opens no database, no network connection, and needs no credentials.
Every check runs, and every failure is reported.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from intelligence_harness.core import schemas
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.ledger.levels import compute_level
from intelligence_harness.ledger.records import LedgerSnapshot
from intelligence_harness.ledger.support import derive_support
from intelligence_harness.store.events import EventRecord, compute_hash

from . import signing
from .bundle import INCLUDED, LEDGER_FILES, PIN_EVENT, report_problems


@dataclass
class Verdict:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    signer: str | None = None

    @property
    def ok(self) -> bool:
        return not self.problems


class _BadLine(ValueError):
    pass


def _read_jsonl(data: bytes, name: str = "file") -> list[dict[str, Any]]:
    out = []
    for i, line in enumerate(data.splitlines()):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise _BadLine(f"{name} line {i + 1} is not JSON") from exc
        if not isinstance(row, dict):
            raise _BadLine(f"{name} line {i + 1} is not a JSON object")
        out.append(row)
    return out


def _jsonl_or_problem(data: bytes, name: str, v: Verdict) -> list[dict[str, Any]] | None:
    try:
        return _read_jsonl(data, name)
    except _BadLine as exc:
        v.problems.append(str(exc))
        return None


def _events(data: bytes, run_id: str, v: Verdict) -> list[EventRecord]:
    out: list[EventRecord] = []
    prev: str | None = None
    rows = _jsonl_or_problem(data, "events.jsonl", v)
    for i, raw in enumerate(rows or []):
        try:
            rec = EventRecord(**raw)
            expected = compute_hash(rec.prev_hash, rec.hashed_fields())
        except (TypeError, ValueError) as exc:
            v.problems.append(f"events.jsonl line {i + 1} is not an event: {exc}")
            return out
        if rec.run_id != run_id:
            v.problems.append(f"event {rec.seq} belongs to run {rec.run_id}, not {run_id}")
        if rec.prev_hash != prev or rec.hash != expected:
            v.problems.append(f"event chain breaks at event {rec.seq}")
            return out
        prev = rec.hash
        out.append(rec)
    return out


def verify_bundle(root: Path, *, trust: str | None = None) -> Verdict:
    root = Path(root)
    v = Verdict()
    try:
        manifest = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        v.problems.append(f"bundle.json cannot be read: {exc}")
        return v
    problems = schemas.errors("run-bundle", manifest)
    if problems:
        v.problems += [f"bundle.json: {p}" for p in problems]
        return v
    run_id = manifest["run_id"]

    # 2. Files: present and matching when included, absent otherwise, nothing unlisted.
    listed = {e["path"]: e for e in manifest["files"]}
    blobs: dict[str, bytes] = {}
    for path, e in listed.items():
        target = root / path
        if ".." in Path(path).parts or Path(path).is_absolute():
            v.problems.append(f"{path}: not a path inside the bundle")
            continue
        if path.startswith("artifacts/") and e["digest"] != "sha256:" + path.removeprefix("artifacts/"):
            v.problems.append(f"{path} is listed with another artifact's digest")  # events name artifacts by digest
            continue
        if e["export"] == INCLUDED:
            if not target.is_file():
                v.problems.append(f"{path} is listed as included but missing")
                continue
            blob = target.read_bytes()
            if sha256_bytes(blob) != e["digest"]:
                v.problems.append(f"{path} does not match its digest")
                continue
            blobs[path] = blob
        elif target.exists():
            v.problems.append(f"{path} is listed as {e['export']} but its bytes are present")
    present = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    for extra in sorted(present - set(listed) - {"bundle.json"}):
        v.problems.append(f"{extra} is in the bundle but not listed in bundle.json")
    withheld = [p for p, e in listed.items() if e["export"] != INCLUDED]
    if withheld:
        v.notes.append(f"{len(withheld)} file(s) withheld (redacted or private reference); their bytes are not checked")

    for path, field_name, expected in (
        ("lock.json", "lock_digest", manifest["lock_digest"]),
        ("workflow.json", "workflow.digest", manifest["workflow"]["digest"]),
    ):
        if path in blobs and sha256_bytes(blobs[path]) != expected:
            v.problems.append(f"{path} is not the file named by {field_name}")

    # 3. Event chain to event_log_head.
    if "events.jsonl" not in blobs:
        v.problems.append("events.jsonl is missing")
        return v
    evs = _events(blobs["events.jsonl"], run_id, v)
    if not evs or evs[-1].hash != manifest["event_log_head"]:
        v.problems.append("the event chain does not end at event_log_head")
    created = next((e for e in evs if e.type == "run.created"), None)
    if created is None:
        v.problems.append("the event log has no run.created event")
    else:
        if created.payload.get("workflow_digest") != manifest["workflow"]["digest"]:
            v.problems.append("workflow.digest is not the workflow the run was created with")
        if "lock_digest" not in created.payload:
            v.notes.append("this run predates lock pinning in run.created; lock.json is checked by digest only")
        elif created.payload["lock_digest"] != manifest["lock_digest"]:
            v.problems.append("lock_digest is not the lock the run was created with")

    # 8. Signature over the checkpoint.
    sig = manifest.get("checkpoint_signature")
    if sig:
        try:
            v.signer = signing.verify(sig, signing.checkpoint(manifest))
        except signing.SignatureError as exc:
            v.problems.append(str(exc))
        else:
            if trust is not None and v.signer != trust:
                v.problems.append(f"signed by {v.signer}, not by the trusted key {trust}")
            elif trust is None:
                v.notes.append(f"signed by key {v.signer}, which you have not said you trust (--trust)")
    elif trust is not None:
        v.problems.append("the bundle is not signed, but a trusted key was given")
    else:
        v.notes.append("not signed: this shows internal consistency only, not who made the bundle")

    # 4. The ledger is bound to the chain.
    snap_bytes = blobs.get("ledger/snapshot.json")
    if snap_bytes is None:
        v.problems.append("ledger/snapshot.json is missing")
        return v
    pins = [e for e in evs if e.type == PIN_EVENT]
    if not pins or pins[-1].payload.get("snapshot_digest") != sha256_bytes(snap_bytes):
        v.problems.append("ledger/snapshot.json is not the snapshot pinned in the event log")
    try:
        data = json.loads(snap_bytes)
        snap = LedgerSnapshot.from_json(data)
    except (ValueError, KeyError, TypeError) as exc:
        v.problems.append(f"ledger/snapshot.json is not a ledger snapshot: {exc}")
        return v
    if canonical_json(data) != snap_bytes:
        v.problems.append("ledger/snapshot.json is not in canonical form")
    for kind in LEDGER_FILES:
        rows = _jsonl_or_problem(blobs.get(f"ledger/{kind}.jsonl", b""), f"ledger/{kind}.jsonl", v)
        if rows is None:
            continue
        expected = data[kind] if kind != "sources" else [data["sources"][k] for k in sorted(data["sources"])]
        if rows != expected:
            v.problems.append(f"ledger/{kind}.jsonl does not match the snapshot")
    results = [e.payload.get("artifact") for e in evs if e.type == "task.result_committed"]
    for d in results:
        if d and f"artifacts/{str(d).removeprefix('sha256:')}" not in listed:
            v.problems.append(f"task result {d} named in the event log is not listed")

    # 5. R-levels and support status recompute (T-BUN-2).
    allow: dict[str, str] = {}
    try:
        raw_allow = json.loads(blobs["ledger/allowlist.json"])
    except (KeyError, ValueError):
        v.problems.append("ledger/allowlist.json is missing or not JSON")
    else:
        if isinstance(raw_allow, dict) and all(isinstance(x, str) for x in raw_allow.values()):
            allow = raw_allow
        else:
            v.problems.append("ledger/allowlist.json is not a checker allowlist")
    for claim in snap.claims:
        if claim.status != "current":
            continue
        level = compute_level(claim, snap, allow)
        status = derive_support(claim, snap, allow)
        if level != claim.reproduction_level:
            v.problems.append(f"{claim.ref}: stored level {claim.reproduction_level}, recomputed {level}")
        if status != claim.support_status:
            v.problems.append(f"{claim.ref}: stored support {claim.support_status}, recomputed {status}")

    # 6. Every dependency of a current claim is accounted for.
    pins_by_digest = _lock_pins(blobs.get("lock.json"), v)
    listed_digests = {e["digest"] for e in listed.values()}
    packets = _packet_digests(blobs[p] for p in blobs if p.startswith("artifacts/"))
    prompts = {e["digest"] for p, e in listed.items() if p.startswith("prompts/")}
    for claim in snap.claims:
        if claim.status != "current":
            continue
        for dep in claim.depends_on:
            ok = {
                "source": dep.digest in listed_digests,
                "input": dep.digest in listed_digests,
                # a workflow package is pinned by the lock; a checker or extractor by the bundled allowlist
                "package": dep.digest in pins_by_digest or allow.get(dep.ref) == dep.digest,
                "prompt": dep.digest in prompts,
                "packet": dep.digest in packets,
            }.get(dep.kind)
            if ok is None:
                v.problems.append(f"{claim.ref}: unknown dependency kind {dep.kind!r}")
            elif not ok:
                v.problems.append(f"{claim.ref}: depends on {dep.kind} {dep.ref} {dep.digest}, absent from the bundle")

    # 7. The report, if present, is the export of this ledger and passes export.v1 again.
    if "report/brief.json" in blobs:
        _check_report(blobs, snap, allow, v)
    elif "report/brief.md" in blobs:
        v.problems.append("report/brief.md is present without report/brief.json, so it cannot be checked")

    # 9. Every summary field of bundle.json is recomputed from the events, the ledger and the attempts (review B2).
    attempts = _jsonl_or_problem(blobs.get("ledger/attempts.jsonl", b""), "ledger/attempts.jsonl", v)
    if attempts is not None:
        _check_attempts(attempts, evs, v)
        _check_summary(manifest, evs, snap, attempts, v)
    return v


def _check_attempts(rows: list[dict[str, Any]], evs: list[EventRecord], v: Verdict) -> None:
    """Each attempt row agrees with its events: same set of attempts, state, effect and reservation (review M3).

    Settled amounts are in no event, so they are checked only by the file's digest and, if signed, the signature."""
    reserved = {e.subject_id: e.payload for e in evs if e.type == "effect.reserved"}
    state: dict[str, str] = {}
    for e in evs:
        if e.type == "attempt.transition" and e.to_state:
            state[e.subject_id] = e.to_state
    ids = {str(r.get("attempt_id")) for r in rows}
    for missing in sorted(set(reserved) - ids):
        v.problems.append(f"attempt {missing} has events but no row in ledger/attempts.jsonl")
    for r in rows:
        aid = str(r.get("attempt_id"))
        if aid not in reserved:
            v.problems.append(f"ledger/attempts.jsonl: {aid} has no effect.reserved event")
            continue
        pay = reserved[aid]
        if r.get("effect_id") != pay.get("effect_id") or r.get("reservation_usd_micros") != pay.get(
            "reservation_usd_micros"
        ):
            v.problems.append(f"ledger/attempts.jsonl: {aid} does not match its effect.reserved event")
        if r.get("state") != state.get(aid, "RESERVED"):
            v.problems.append(f"ledger/attempts.jsonl: {aid} is {r.get('state')}, its events say {state.get(aid)}")


def _check_summary(
    m: dict[str, Any], evs: list[EventRecord], snap: LedgerSnapshot, attempts: list[dict[str, Any]], v: Verdict
) -> None:
    from .bundle import FINAL_STATES, spend_of

    def differ(name: str, stated: Any, actual: Any) -> None:
        if stated != actual:
            v.problems.append(f"bundle.json {name} is {stated!r}; the bundle's records give {actual!r}")

    created = next((e for e in evs if e.type == "run.created"), None)
    if created is not None:
        differ("mode", m["mode"], created.payload.get("mode"))
        differ("started_at", m["started_at"], created.at)
        differ("workflow", f"{m['workflow']['id']}@{m['workflow']['version']}", created.payload.get("workflow_id"))
    runs = [e for e in evs if e.type == "run.transition" and e.to_state]
    final = runs[-1] if runs else None
    differ("final_state", m["final_state"], final.to_state if final else None)
    if final is not None and final.to_state in FINAL_STATES:
        differ("ended_at", m.get("ended_at"), final.at)
    task_state: dict[str, str | None] = {}
    for e in evs:
        if e.type == "task.created" or (e.type == "task.transition" and e.to_state):
            task_state[e.subject_id] = e.to_state
    differ(
        "incomplete_tasks",
        m["incomplete_tasks"],
        sorted(t for t, st in task_state.items() if st not in ("COMPLETED", "SKIPPED")),
    )
    current = [c for c in snap.claims if c.status == "current"]
    levels: dict[str, int] = {}
    for c in current:
        levels[c.reproduction_level] = levels.get(c.reproduction_level, 0) + 1
    differ("claims_by_level", m["claims_by_level"], dict(sorted(levels.items())))
    differ("not_checked", m["not_checked"], sorted(c.ref for c in current if c.support_status == "not_checked"))
    differ("open_objections", m["open_objections"], sum(1 for o in snap.objections if o.status == "open"))
    differ("spend", m["spend"], spend_of(attempts))


def _lock_pins(lock: bytes | None, v: Verdict) -> set[str]:
    if lock is None:
        v.problems.append("lock.json is missing")
        return set()
    try:
        return {str(p["digest"]) for p in json.loads(lock)["packages"]}
    except (ValueError, KeyError, TypeError):
        v.problems.append("lock.json is not a lockfile")
        return set()


def _packet_digests(blobs: Iterable[bytes]) -> set[str]:
    out: set[str] = set()
    for blob in blobs:
        try:
            doc = json.loads(blob)
        except (ValueError, UnicodeDecodeError):
            continue
        res = doc.get("result") if isinstance(doc, dict) else None
        if isinstance(res, dict) and isinstance(res.get("packet"), dict):
            out.add(sha256_bytes(json.dumps(res["packet"], sort_keys=True, ensure_ascii=False).encode("utf-8")))
    return out


def _check_report(blobs: dict[str, bytes], snap: LedgerSnapshot, allow: dict[str, str], v: Verdict) -> None:
    try:
        doc = json.loads(blobs["report/brief.json"])
    except ValueError:
        v.problems.append("report/brief.json is not JSON")
        return
    if not isinstance(doc, dict):
        v.problems.append("report/brief.json is not a brief document")
        return
    v.problems += [f"report/brief.json: {p}" for p in report_problems(doc, snap, allow)]
