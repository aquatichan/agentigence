"""Run bundles (H10-slim, ADR-030): T-BUN-1..4, T-SWAP-2, T-REP-1/2 at export, and the signature limits.

The run is the scripted scenario from test_brief.py. ``_reseal`` plays a forger who edits a bundle and then
recomputes every hash and digest it can: an unsigned bundle cannot tell that apart from a real one (stated in
NOTICE.md), a signed one can.
"""

from __future__ import annotations

import base64
import dataclasses
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from intelligence_harness.brief import review
from intelligence_harness.brief.prompting import PREAMBLE
from intelligence_harness.brief.runtime import BriefRuntime
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.export import signing
from intelligence_harness.export.bundle import PRIVATE, ExportError, export_bundle
from intelligence_harness.export.verify import verify_bundle
from intelligence_harness.ledger.levels import compute_level
from intelligence_harness.ledger.records import LedgerSnapshot
from intelligence_harness.store.events import EventRecord, compute_hash

from . import scenario


def _finish(rt: BriefRuntime, sources: bytes) -> str:
    run_id = rt.create(scenario.DRAFT.encode(), sources, send_to=["provider:mock"], budget_usd=5)
    assert rt.advance(run_id) == "AWAITING_OBLIGATION_APPROVAL"
    review.apply(rt.ctrl, rt.ledger, run_id, json.loads(review.edit_file(run_id, review.rows(rt.ctrl, run_id))), "t")
    assert rt.advance(run_id) == "COMPLETED"
    return run_id


@pytest.fixture
def done(tmp_path: Path) -> Iterator[tuple[BriefRuntime, str]]:
    with BriefRuntime(tmp_path / "project", [scenario.mock()]) as rt:
        yield rt, _finish(rt, scenario.sources())


@pytest.fixture
def bundle(done: tuple[BriefRuntime, str], tmp_path: Path) -> Path:
    rt, run_id = done
    rt.export(run_id, tmp_path / "bundle")
    return tmp_path / "bundle"


def _manifest(root: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    return data


def _write_manifest(root: Path, m: dict[str, Any]) -> None:
    (root / "bundle.json").write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")


def _reseal(root: Path, key: Path | None = None) -> None:
    """Recompute the event chain, every file digest and event_log_head; re-sign with ``key`` if given."""
    prev: str | None = None
    lines = []
    for raw in (root / "events.jsonl").read_bytes().splitlines():
        if not raw.strip():
            continue
        rec = dataclasses.replace(EventRecord(**json.loads(raw)), prev_hash=prev)
        rec = dataclasses.replace(rec, hash=compute_hash(prev, rec.hashed_fields()))
        prev = rec.hash
        lines.append(canonical_json(rec.to_json()))
    (root / "events.jsonl").write_bytes(b"".join(x + b"\n" for x in lines))
    m = _manifest(root)
    for e in m["files"]:
        if e["export"] == "included" and not e["path"].startswith("artifacts/"):
            e["digest"] = sha256_bytes((root / e["path"]).read_bytes())
    m["event_log_head"] = prev
    m["checkpoint_signature"] = None
    if key:
        m["checkpoint_signature"] = signing.sign(signing.load_private(key), signing.checkpoint(m))
    _write_manifest(root, m)


def _edit_snapshot(root: Path, edit: Any) -> None:
    """Change the ledger snapshot, its jsonl views and the pin event, as a careful forger would."""
    data = json.loads((root / "ledger/snapshot.json").read_bytes())
    edit(data)
    snap_bytes = canonical_json(data)
    (root / "ledger/snapshot.json").write_bytes(snap_bytes)
    (root / "ledger/claims.jsonl").write_bytes(b"".join(canonical_json(c) + b"\n" for c in data["claims"]))
    events = [json.loads(x) for x in (root / "events.jsonl").read_bytes().splitlines()]
    for ev in events:
        if ev["type"] == "bundle.ledger_pinned":
            ev["payload"]["snapshot_digest"] = sha256_bytes(snap_bytes)
    (root / "events.jsonl").write_bytes(b"".join(canonical_json(e) + b"\n" for e in events))


# ---------------------------------------------------------------- T-BUN-1, T-SWAP-2: offline, no credentials


def test_export_then_verify_passes(bundle: Path) -> None:
    v = verify_bundle(bundle)
    assert v.ok, v.problems
    m = _manifest(bundle)
    assert m["final_state"] == "COMPLETED" and m["checkpoint_signature"] is None
    paths = {e["path"] for e in m["files"]}
    assert {"report/brief.md", "report/brief.json", "events.jsonl", "ledger/snapshot.json", "lock.json"} <= paths
    assert {"prompts/preamble.txt", "workflow.json", "NOTICE.md", "ledger/allowlist.json"} <= paths
    notice = (bundle / "NOTICE.md").read_text(encoding="utf-8")
    assert "brokered inputs only" in notice and "not signed" in notice


def test_verify_in_a_child_with_no_credentials_and_no_network(bundle: Path, tmp_path: Path) -> None:
    """T-BUN-1 / T-SWAP-2: a recipient's machine. Empty HOME and cwd, no API keys; every socket call is counted."""
    home = tmp_path / "home"
    work = tmp_path / "work"
    home.mkdir()
    work.mkdir()
    code = (
        "import sys\n"
        "calls = []\n"
        "sys.addaudithook(lambda ev, args: calls.append(ev) if ev.startswith('socket.') else None)\n"
        "from intelligence_harness.cli.main import app\n"
        "try:\n"
        "    app(['bundle', 'verify', sys.argv[1]])\n"
        "except SystemExit as e:\n"
        "    print('exit', e.code, 'socket_calls', len(calls))\n"
    )
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "PYTHONNOUSERSITE": "1"}
    out = subprocess.run(
        [sys.executable, "-c", code, str(bundle)], cwd=work, env=env, capture_output=True, text=True, timeout=120
    )
    assert "verifies" in out.stdout, out.stdout + out.stderr
    assert "exit 0 socket_calls 0" in out.stdout
    assert list(work.iterdir()) == [] and list(home.iterdir()) == []  # opened no project, wrote nothing


def test_changed_artifact_fails(bundle: Path) -> None:
    """T-SWAP-2 and the H10 failure condition: a changed artifact must not verify."""
    m = _manifest(bundle)
    target = next(e for e in m["files"] if e["path"].startswith("artifacts/") and e["export"] == "included")
    path = bundle / target["path"]
    path.write_bytes(path.read_bytes().replace(b"percent", b"per cent", 1) + b" ")
    v = verify_bundle(bundle)
    assert not v.ok and any("does not match its digest" in p for p in v.problems)
    # relisting it under its new digest breaks the link from the events, which name artifacts by digest
    target["digest"] = sha256_bytes(path.read_bytes())
    _write_manifest(bundle, m)
    assert any("another artifact's digest" in p for p in verify_bundle(bundle).problems)


@pytest.mark.parametrize(
    "victim", ["events.jsonl", "ledger/claims.jsonl", "report/brief.md", "lock.json", "workflow.json"]
)
def test_changed_file_fails(bundle: Path, victim: str) -> None:
    p = bundle / victim
    p.write_bytes(p.read_bytes() + b"\n")
    assert not verify_bundle(bundle).ok
    _reseal(bundle)  # file digests recomputed: what still ties the file to the run?
    problems = verify_bundle(bundle).problems
    if victim == "lock.json":
        assert any("lock_digest" in x for x in problems)
    elif victim == "report/brief.md":
        assert problems == []  # the markdown is checked by digest (and signature) only; brief.json is re-checked


def test_unlisted_and_withheld_files_are_caught(bundle: Path) -> None:
    (bundle / "artifacts" / "extra").write_bytes(b"x")
    m = _manifest(bundle)
    withheld = next(e for e in m["files"] if e["export"] != "included")
    (bundle / withheld["path"]).write_bytes(b"leaked")
    problems = verify_bundle(bundle).problems
    assert any("not listed" in p for p in problems)
    assert any("bytes are present" in p for p in problems)


def test_event_edit_fails_even_with_chain_relinked(bundle: Path) -> None:
    lines = (bundle / "events.jsonl").read_bytes().splitlines()
    ev = json.loads(lines[3])
    ev["reason"] = "edited"
    lines[3] = canonical_json(ev)
    (bundle / "events.jsonl").write_bytes(b"".join(x + b"\n" for x in lines))
    m = _manifest(bundle)
    next(e for e in m["files"] if e["path"] == "events.jsonl")["digest"] = sha256_bytes(
        (bundle / "events.jsonl").read_bytes()
    )
    _write_manifest(bundle, m)
    assert any("chain breaks" in p for p in verify_bundle(bundle).problems)


# ---------------------------------------------------------------- T-BUN-2: R-levels recompute


def test_levels_recompute_from_the_bundle(bundle: Path) -> None:
    """T-BUN-2: the R-level of every current claim, recomputed from the bundle alone, equals the stored one."""
    snap = LedgerSnapshot.from_json(json.loads((bundle / "ledger/snapshot.json").read_bytes()))
    allow = json.loads((bundle / "ledger/allowlist.json").read_bytes())
    current = [c for c in snap.claims if c.status == "current"]
    assert len(current) == 3
    assert {c.reproduction_level for c in current} == {"R0", "R2"}
    for c in current:
        assert compute_level(c, snap, allow) == c.reproduction_level


def test_inflated_level_is_caught_after_a_careful_forgery(bundle: Path) -> None:
    def inflate(data: dict[str, Any]) -> None:
        for c in data["claims"]:
            if c["reproduction_level"] == "R0":
                c["reproduction_level"] = "R2"

    _edit_snapshot(bundle, inflate)
    _reseal(bundle)
    problems = verify_bundle(bundle).problems
    assert any("recomputed R0" in p for p in problems), problems
    assert all("recomputed R0" in p or "report" in p or "claims_by_level" in p for p in problems), problems


def test_ledger_not_matching_the_pin_fails(bundle: Path) -> None:
    data = json.loads((bundle / "ledger/snapshot.json").read_bytes())
    data["claims"][0]["text"] = "something else"
    (bundle / "ledger/snapshot.json").write_bytes(canonical_json(data))
    _reseal(bundle)  # digests fixed, but the pin event still names the old snapshot
    assert any("not the snapshot pinned" in p for p in verify_bundle(bundle).problems)


# ---------------------------------------------------------------- T-BUN-3: signed checkpoint


def test_signed_bundle_and_edit_after_checkpoint(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    """T-BUN-3: edit an event after a signed checkpoint; verify fails even when the forger reseals everything."""
    rt, run_id = done
    key = tmp_path / "key.pem"
    pub = signing.generate(key)
    assert oct(key.stat().st_mode & 0o777) == "0o600"
    res = rt.export(run_id, tmp_path / "b", signing_key=key)
    assert res.signed_by == pub
    root = tmp_path / "b"
    v = verify_bundle(root, trust=pub)
    assert v.ok and v.signer == pub, v.problems
    assert "signed" in (root / "NOTICE.md").read_text(encoding="utf-8")

    other = tmp_path / "other.pem"
    other_pub = signing.generate(other)
    assert any("not by the trusted key" in p for p in verify_bundle(root, trust=other_pub).problems)

    lines = (root / "events.jsonl").read_bytes().splitlines()
    ev = json.loads(lines[2])
    ev["reason"] = "rewritten history"
    lines[2] = canonical_json(ev)
    (root / "events.jsonl").write_bytes(b"".join(x + b"\n" for x in lines))
    _reseal(root)  # unsigned now: consistent, but no longer from the trusted key
    assert verify_bundle(root).ok  # the stated limit: an unsigned rebuild is internally consistent
    assert any("not signed" in p for p in verify_bundle(root, trust=pub).problems)
    m = _manifest(root)
    m["checkpoint_signature"] = _signature_for_old(pub)
    _write_manifest(root, m)
    assert any("does not verify" in p for p in verify_bundle(root, trust=pub).problems)
    _reseal(root, other)  # re-signed, by a key the recipient does not trust
    assert any("not by the trusted key" in p for p in verify_bundle(root, trust=pub).problems)


def _signature_for_old(pub: str) -> str:
    """A signature by ``pub`` over some other checkpoint: right key, wrong message."""
    return f"ed25519:{pub}:{base64.b64encode(b'x' * 64).decode()}"


def test_key_generate_refuses_to_overwrite(tmp_path: Path) -> None:
    key = tmp_path / "k.pem"
    signing.generate(key)
    with pytest.raises(FileExistsError):
        signing.generate(key)


# ---------------------------------------------------------------- T-BUN-4: never_export


SECRET_C = (
    'Board minute (confidential): the "ZEBRAQUOKKA" line of 7731 thousand was approved on "Tuesday",\n'
    "not Monday, after the vote of the finance committee.\n"
)


def _sources_with(never_key: str | None, extra_secret: bool = True) -> bytes:
    """The scenario's sources, plus an uncited file source C; ``never_key`` is marked never_export."""
    doc = json.loads(scenario.sources())
    if extra_secret:
        doc["sources"].append(
            {
                "key": "C",
                "title": "Board minute",
                "file": {
                    "name": "minute.txt",
                    "media_type": "text/plain",
                    "content_b64": base64.b64encode(SECRET_C.encode()).decode(),
                },
            }
        )
    for src in doc["sources"]:
        if src["key"] == never_key:
            src["retention"] = "never_export"
    return json.dumps(doc).encode()


def _all_bytes(root: Path) -> list[tuple[Path, bytes]]:
    return [(f, f.read_bytes()) for f in root.rglob("*") if f.is_file()]


def test_never_export_source_is_absent(tmp_path: Path) -> None:
    """T-BUN-4: a never_export source, and everything that may quote it, leaves only as a private reference."""
    with BriefRuntime(tmp_path / "p", [scenario.mock()]) as rt:
        run_id = _finish(rt, _sources_with("C"))
        never = rt.never_export(run_id)
        assert sha256_bytes(SECRET_C.encode()) in never
        res = rt.export(run_id, tmp_path / "b", include_sources=True)  # even when sources are asked for
    root = tmp_path / "b"
    assert not res.report_included and any("never_export" in r for r in res.reasons)
    listed = {e["path"]: e for e in _manifest(root)["files"]}
    for d in never:
        entry = listed[f"artifacts/{d.removeprefix('sha256:')}"]
        assert entry["export"] == PRIVATE and not (root / entry["path"]).exists()
    for f, blob in _all_bytes(root):
        # "7731" alone can occur in a hex digest or a ULID by chance (CI run 48147906478); search with its unit.
        for token in (b"ZEBRAQUOKKA", b"7731 thousand", b"finance committee", b"Board minute (confidential)"):
            assert token not in blob, (f, token)
    v = verify_bundle(root)
    assert v.ok, v.problems
    assert "report/brief.md" not in listed


def test_cited_never_export_source_refuses_the_export(tmp_path: Path) -> None:
    """Review B1: checks, objections and reviews summarise a cited never_export source (its numbers, its quotes).
    v0.1 has no redacted ledger view, so the export is refused, and the run is left as it was."""
    with BriefRuntime(tmp_path / "p", [scenario.mock()]) as rt:
        run_id = _finish(rt, _sources_with("A", extra_secret=False))
        before = len(rt.ctrl.conn.execute("SELECT seq FROM events WHERE run_id = ?", (run_id,)).fetchall())
        with pytest.raises(ExportError, match="derived from a never_export source"):
            rt.export(run_id, tmp_path / "b")
        after = len(rt.ctrl.conn.execute("SELECT seq FROM events WHERE run_id = ?", (run_id,)).fetchall())
    assert after == before and not (tmp_path / "b").exists()


@pytest.mark.parametrize("as_json", [False, True])
def test_never_export_quote_refuses_the_export(tmp_path: Path, as_json: bool) -> None:
    """The safety net: a file that would still quote never_export text, raw or JSON-escaped, stops the export.
    Nothing is written, not even the pin event (review m6, m7)."""
    with BriefRuntime(tmp_path / "p", [scenario.mock()]) as rt:
        run_id = _finish(rt, _sources_with("C"))
        never = rt.never_export(run_id)
        quote = SECRET_C[20:110]  # crosses the quotes and the newline
        extra = json.dumps({"note": quote}).encode() if as_json else quote.encode()
        n = len(rt.ctrl.conn.execute("SELECT seq FROM events WHERE run_id = ?", (run_id,)).fetchall())
        with pytest.raises(ExportError, match="quotes a never_export source"):
            export_bundle(
                rt.ctrl,
                rt.ledger,
                run_id,
                tmp_path / "b",
                never_export=never,
                extra_files={"notes.json" if as_json else "notes.txt": extra},
            )
        assert len(rt.ctrl.conn.execute("SELECT seq FROM events WHERE run_id = ?", (run_id,)).fetchall()) == n
    assert not (tmp_path / "b").exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".b-")]


def test_no_prompt_secret_in_bundle(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    """ADR-030 §8: request bodies (prompts and their secrets) are never stored, so they cannot be exported."""
    rt, run_id = done
    rt.export(run_id, tmp_path / "b", include_sources=True)
    for f in (tmp_path / "b").rglob("*"):
        if f.is_file():
            blob = f.read_bytes()
            assert b"x-api-key" not in blob.lower() and b"authorization:" not in blob.lower()
            assert b'"max_tokens"' not in blob and b'"messages":' not in blob  # no request body


# ---------------------------------------------------------------- T-REP-1, T-REP-2 at export


def test_unanchored_sentence_keeps_the_report_out(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    """T-REP-1: a brief sentence without a claim anchor; the report is refused, the audit bundle still verifies."""
    rt, run_id = done
    doc = rt.binder.document(run_id)
    assert doc is not None
    body = next(s for s in doc["sections"] if s["kind"] == "unresolved")
    body["sentences"].append({"text": "Ridership doubled.", "factual": True, "anchors": []})
    res = export_bundle(
        rt.ctrl,
        rt.ledger,
        run_id,
        tmp_path / "b",
        report=lambda _r: (doc, rt.binder.markdown(run_id)),
        extra_files={"prompts/preamble.txt": PREAMBLE.encode()},
    )
    assert not res.report_included
    assert any("exactly one anchor" in r for r in res.reasons)
    assert not (tmp_path / "b" / "report").exists()
    assert "exactly one anchor" in (tmp_path / "b" / "NOTICE.md").read_text(encoding="utf-8")
    assert verify_bundle(tmp_path / "b").ok


def test_forged_report_fails_verify(bundle: Path) -> None:
    """T-REP-1 at the recipient: an unanchored sentence slipped into a bundled report is caught."""
    doc = json.loads((bundle / "report/brief.json").read_bytes())
    next(s for s in doc["sections"] if s["kind"] == "unresolved")["sentences"].append(
        {"text": "Ridership doubled.", "factual": True, "anchors": []}
    )
    (bundle / "report/brief.json").write_bytes(canonical_json(doc))
    _reseal(bundle)
    assert any("exactly one anchor" in p for p in verify_bundle(bundle).problems)


def test_stale_claim_keeps_the_report_out(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    """T-REP-2: a claim goes stale after the brief was rendered; the brief still shows it as current."""
    rt, run_id = done
    claim = next(c for c in rt.ledger.snapshot(run_id).claims if c.reproduction_level == "R2")
    rt.ledger.set_status(claim.claim_id, "stale", actor="test", reason="its source changed")
    res = rt.export(run_id, tmp_path / "b")
    assert not res.report_included
    assert any("not rendered from this ledger" in r or "STALE" in r for r in res.reasons), res.reasons
    assert verify_bundle(tmp_path / "b").ok


# ---------------------------------------------------------------- refusals


def test_unfinished_run_and_existing_target_are_refused(tmp_path: Path) -> None:
    with BriefRuntime(tmp_path / "p", [scenario.mock()]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        rt.advance(run_id)
        with pytest.raises(ExportError, match="only a finished run"):
            rt.export(run_id, tmp_path / "b")
    (tmp_path / "exists").mkdir()
    with BriefRuntime(tmp_path / "p", []) as rt, pytest.raises(ExportError, match="already exists"):
        rt.export(run_id, tmp_path / "exists")


def test_claim_show_matches_the_brief(done: tuple[BriefRuntime, str]) -> None:
    rt, run_id = done
    md = rt.binder.markdown(run_id) or ""
    for c in rt.ledger.snapshot(run_id).claims:
        if c.status == "current":
            view = rt.binder.claim_view(run_id, c.claim_id)
            assert view.splitlines()[0] in md and f"`{c.ref}`" in view
    with pytest.raises(KeyError):
        rt.binder.claim_view(run_id, "claim_nope")


def test_bundle_copy_verifies_elsewhere(bundle: Path, tmp_path: Path) -> None:
    """The bundle does not depend on where it was written."""
    copy = tmp_path / "elsewhere" / "copy"
    shutil.copytree(bundle, copy)
    assert verify_bundle(copy).ok


def test_committed_example_bundle_verifies() -> None:
    """examples/bundles: the shipped example still verifies against its published key."""
    root = Path(__file__).resolve().parents[2] / "examples" / "bundles"
    pub = (root / "claim-support-brief-scripted.pub").read_text(encoding="utf-8").strip()
    v = verify_bundle(root / "claim-support-brief-scripted", trust=pub)
    assert v.ok, v.problems
    assert pub in (root / "README.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- review B2, M3, m8: summary fields and attempts


@pytest.mark.parametrize(
    "field,value",
    [
        ("final_state", "PARTIAL"),
        ("claims_by_level", {"R2": 3}),
        ("not_checked", []),
        ("open_objections", 0),
        ("spend", {"settled_usd": 0.0, "held_usd": 0.0, "unresolvable_charged_usd": 0.0}),
        ("incomplete_tasks", ["task_x"]),
        ("mode", "replay"),
        ("started_at", "2020-01-01T00:00:00Z"),
        ("ended_at", "2020-01-01T00:00:00Z"),
        ("workflow", {"id": "someone/else", "version": "9.9.9", "digest": None}),
    ],
)
def test_forged_summary_field_fails(bundle: Path, field: str, value: Any) -> None:
    m = _manifest(bundle)
    if field == "workflow":
        value = {**value, "digest": m["workflow"]["digest"]}
    m[field] = value
    _write_manifest(bundle, m)
    problems = verify_bundle(bundle).problems
    assert problems, field


def test_signature_covers_the_whole_manifest(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    rt, run_id = done
    key = tmp_path / "k.pem"
    pub = signing.generate(key)
    rt.export(run_id, tmp_path / "b", signing_key=key)
    m = _manifest(tmp_path / "b")
    m["spend"]["settled_usd"] = 0.0  # a field no event records; only the signature protects it
    _write_manifest(tmp_path / "b", m)
    problems = verify_bundle(tmp_path / "b", trust=pub).problems
    assert any("signature does not verify" in p for p in problems)


def test_attempt_rows_are_tied_to_events(bundle: Path) -> None:
    path = bundle / "ledger/attempts.jsonl"
    rows = [json.loads(x) for x in path.read_bytes().splitlines()]
    rows[0]["state"] = "UNRESOLVABLE"
    rows[1]["reservation_usd_micros"] = 1
    path.write_bytes(b"".join(canonical_json(r) + b"\n" for r in rows))
    _reseal(bundle)
    problems = verify_bundle(bundle).problems
    assert any("its events say" in p for p in problems)
    assert any("does not match its effect.reserved" in p for p in problems)


@pytest.mark.parametrize("victim", ["events.jsonl", "ledger/claims.jsonl", "ledger/attempts.jsonl"])
def test_malformed_jsonl_is_reported_not_raised(bundle: Path, victim: str) -> None:
    p = bundle / victim
    p.write_bytes(p.read_bytes() + b"{not json\n")
    _reseal(bundle) if victim != "events.jsonl" else None
    m = _manifest(bundle)
    next(e for e in m["files"] if e["path"] == victim)["digest"] = sha256_bytes(p.read_bytes())
    _write_manifest(bundle, m)
    v = verify_bundle(bundle)
    assert any("is not JSON" in x for x in v.problems), v.problems


def test_a_second_export_does_not_break_the_first(done: tuple[BriefRuntime, str], tmp_path: Path) -> None:
    rt, run_id = done
    rt.export(run_id, tmp_path / "one")
    rt.export(run_id, tmp_path / "two")
    assert verify_bundle(tmp_path / "one").ok and verify_bundle(tmp_path / "two").ok


def test_unbound_fetch_of_a_never_export_url_is_withheld(tmp_path: Path) -> None:
    """Review M5: bytes fetched for a never_export URL that never became a bound source (refused at binding, or
    the run stopped first) are still withheld. Simulated by adding a fetch attempt with a response to the run."""
    with BriefRuntime(tmp_path / "p", [scenario.mock()]) as rt:
        run_id = _finish(rt, _sources_with("B", extra_secret=False))
        conn = rt.ctrl.conn
        model = conn.execute(
            "SELECT a.* FROM attempts a JOIN tasks t ON t.task_id = a.task_id WHERE t.run_id = ? LIMIT 1", (run_id,)
        ).fetchone()
        grant = conn.execute("SELECT * FROM grants WHERE grant_id = ?", (model["grant_id"],)).fetchone()
        fetched = b"Budget note (fetched): spending rose by 7731 thousand, the QUOKKAZEBRA line.\n" * 3
        with rt.ctrl._txn() as tx:
            digest = rt.ctrl.artifacts.put(tx, fetched, media_type="text/plain")
            g = {k: grant[k] for k in grant.keys()}  # noqa: SIM118 (sqlite3.Row)
            g.update(grant_id="grant_fetch_sim", effect="read_source")
            tx.execute(f"INSERT INTO grants ({', '.join(g)}) VALUES ({', '.join('?' for _ in g)})", tuple(g.values()))
            row = {k: model[k] for k in model.keys()}  # noqa: SIM118 (sqlite3.Row)
            row.update(
                attempt_id="attempt_fetch_sim",
                grant_id="grant_fetch_sim",
                response_artifact=digest,
                effect_id="sha256:" + "f" * 64,
            )
            cols = ", ".join(row)
            tx.execute(f"INSERT INTO attempts ({cols}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()))
        assert digest in rt.never_export(run_id)
        rt.export(run_id, tmp_path / "b", include_sources=True)
    for f, blob in _all_bytes(tmp_path / "b"):
        assert b"QUOKKAZEBRA" not in blob, f
