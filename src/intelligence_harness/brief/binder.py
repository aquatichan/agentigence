"""The brief's ledger binder: the only path from a worker's result to the ledger (ADR-029 §1, §4).

``check`` re-verifies what the worker host claims, from records: attempt ownership, verbatim claim text,
locator bytes and digests, source authorization. It writes nothing. ``apply`` runs inside the controller's commit
transaction. A result the binder refuses leaves no trace in the ledger.
"""

from __future__ import annotations

import json
from typing import Any

from intelligence_harness.control.compile import CompiledNode
from intelligence_harness.control.envelope import ResultEnvelope
from intelligence_harness.core.canonical import canonical_json, sha256_bytes
from intelligence_harness.gates.engine import evaluate_brief, load_policy
from intelligence_harness.gates.export import evaluate_export
from intelligence_harness.ledger.records import Dependency, Evidence, Locator, Scope
from intelligence_harness.ledger.store import Ledger, LedgerError
from intelligence_harness.ledger.support import LOCATOR_CHECKER, NUMERIC_CHECKER, SEMANTIC_STATUSES
from intelligence_harness.retrieval.extract import ExtractionFailed
from intelligence_harness.store import events

from . import packets, render, sourcelist, state
from . import text as tx
from .prompting import PREAMBLE_DIGEST

TEXT_MEDIA = ("text/plain", "text/markdown")
RENDERED = "brief.rendered"
REVIEWER_DECLARED: dict[str, Any] = {
    "fresh_context": True,
    "saw_executor_conclusions": False,
    "independent_retrieval": False,
    "read_primary_artifacts": True,
    "recomputed": False,
    "shared_source_families": [],
    "shared_prompt_template_digest": PREAMBLE_DIGEST,
    "measured_catch_rate": None,
}


class BriefBinder:
    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        self.c = ledger.c

    # ------------------------------------------------------------------ helpers

    def _run_input(self, run_id: str, name: str) -> bytes:
        digest = state.run_input(self.c.conn, run_id, name)
        if digest is None:
            raise LedgerError(f"run {run_id} has no input {name}")
        return self.c.artifacts.read(digest)

    def draft_text(self, run_id: str) -> str:
        return self._run_input(run_id, "draft").decode("utf-8", "replace")

    def _event(self, run_id: str, type_: str, subject: str, reason: str, payload: dict[str, Any], actor: str) -> None:
        events.append(
            self.c.conn, run_id=run_id, type=type_, actor=actor, subject_id=subject, reason=reason, payload=payload
        )

    def _claim_id(self, task: Any) -> str | None:
        return state.claim_for(self.c.conn, task["obligation_id"]) if task["obligation_id"] else None

    def _locator_problems(self, run_id: str, raw: list[dict[str, Any]], allowed: set[str] | None) -> list[str]:
        """Each locator must point into a verified source of this run, with the quote digest of the bytes there."""
        problems: list[str] = []
        snap = self.ledger.snapshot(run_id)
        for loc in raw:
            src = snap.sources.get(str(loc.get("source_id")))
            if src is None:
                problems.append(f"locator names source {loc.get('source_id')!r}, not in this run")
                continue
            if allowed is not None and src.source_id not in allowed:
                problems.append(f"locator names {src.source_id}, which this task was not authorized to read")
                continue
            if src.existence_check != "verified" or src.content_digest != loc.get("content_digest"):
                problems.append(f"locator digest does not match verified source {src.source_id}")
                continue
            if loc.get("kind") != "byte_range":
                problems.append("only byte_range locators are produced by the brief host")
                continue
            data = self.c.artifacts.read(src.content_digest)
            start, end = int(loc["start"]), int(loc["end"])
            if not 0 <= start < end <= len(data) or sha256_bytes(data[start:end]) != loc.get("quote_digest"):
                problems.append(f"locator {start}-{end} does not match the bytes of {src.source_id}")
        return problems

    def _attempts_owned(self, task: Any, attempts: list[Any]) -> list[str]:
        return [
            f"attempt {a} is not this task's"
            for a in attempts
            if a is not None and state.attempt_task(self.c.conn, str(a)) != task["task_id"]
        ]

    # ------------------------------------------------------------------ check

    def check(self, task: Any, node: CompiledNode, env: ResultEnvelope) -> list[str]:
        run_id = task["run_id"]
        res = env.result
        pkg = task["package_id"]
        if pkg == "agentigence/source-check":
            return self._attempts_owned(task, [f.get("attempt_id") for f in (res.get("fetched") or {}).values()])
        if pkg == "agentigence/intake-analyst":
            draft = self._run_input(run_id, "draft").decode("utf-8", "replace")
            claims = res.get("claims") or []
            problems = self._attempts_owned(task, res.get("attempts") or [])
            if len(claims) != len(env.proposed_obligations):
                problems.append("claims and proposed obligations differ in number")
            for c, p in zip(claims, env.proposed_obligations, strict=False):
                text = str(c.get("claim_text", ""))
                if tx.verbatim_in(draft, text) is None:
                    problems.append(f"claim not verbatim in the draft: {text[:80]!r}")
                if p.parameters.get("claim_text") != text or p.predicate != "passage_supports_claim":
                    problems.append("a proposed obligation does not match its claim")
            return problems
        if pkg == "agentigence/passage-locator":
            cid = self._claim_id(task)
            if cid is None:
                return ["the obligation has no extracted claim (worker proposals are never mapped to one)"]
            keys = set((json.loads(self._obligation(task)["parameters_json"]).get("source_ids")) or [])
            allowed = {
                b.text_source_id
                for k, b in state.bound_sources(self.c.conn, run_id).items()
                if k in keys and b.text_source_id
            }
            locs = [loc.model_dump(mode="json") for loc in env.locators]
            return self._attempts_owned(task, res.get("attempts") or []) + self._locator_problems(run_id, locs, allowed)
        if pkg == "agentigence/support-reader":
            if self._claim_id(task) is None:
                return ["the obligation has no extracted claim"]
            problems = self._attempts_owned(task, res.get("attempts") or [])
            if env.kind == "candidate" and res.get("support_status") not in SEMANTIC_STATUSES:
                problems.append(f"support_status {res.get('support_status')!r} is not in the vocabulary")
            return problems
        if pkg == "agentigence/counterexample-reviewer":
            if self._claim_id(task) is None:
                return ["the obligation has no extracted claim"]
            locs = [loc for o in res.get("objections") or [] for loc in o.get("locators") or []]
            return self._attempts_owned(task, res.get("attempts") or []) + self._locator_problems(run_id, locs, None)
        if pkg == "agentigence/adjudicator":
            locs = [loc for p in res.get("proposals") or [] for loc in p.get("locators") or []]
            return self._attempts_owned(task, res.get("attempts") or []) + self._locator_problems(run_id, locs, None)
        if pkg == "agentigence/anchor-check":
            verdict, reasons = self._anchor(run_id)
            return [] if verdict == "PASS" else [f"anchor check {verdict}: " + "; ".join(reasons)[:400]]
        return []

    def _obligation(self, task: Any) -> Any:
        return self.c.conn.execute(
            "SELECT * FROM obligations WHERE obligation_id = ?", (task["obligation_id"],)
        ).fetchone()

    # ------------------------------------------------------------------ apply

    def apply(self, task: Any, node: CompiledNode, env: ResultEnvelope, artifact: str, proposed: list[str]) -> None:
        pkg = task["package_id"]
        handler = {
            "agentigence/source-check": self._apply_sources,
            "agentigence/intake-analyst": self._apply_claims,
            "agentigence/passage-locator": self._apply_located,
            "agentigence/locator-unit-check": self._apply_checks,
            "agentigence/support-reader": self._apply_reading,
            "agentigence/counterexample-reviewer": self._apply_objections,
            "agentigence/adjudicator": self._apply_proposals,
            "agentigence/report-writer": self._apply_render,
            "agentigence/anchor-check": self._apply_anchor,
        }.get(pkg)
        if handler is not None:
            handler(task, env, proposed)
        # Every task's result rests on its pinned package: index it, so a revoked package finds its results (M6).
        self.c.conn.execute(
            "INSERT INTO deps (dependent_kind, dependent_id, dep_kind, dep_ref, dep_digest) VALUES ('task',?,?,?,?)",
            (task["task_id"], "package", pkg, task["package_digest"]),
        )

    def _apply_sources(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        run_id = task["run_id"]
        entries = sourcelist.parse(self._run_input(run_id, "sources"))
        fetched = env.result.get("fetched") or {}
        lane = "snapshot_sources"
        bound: dict[str, dict[str, Any]] = {}
        for e in entries:
            meta = e.meta()
            note = ""
            media: str | None = e.media_type
            if e.data is not None:
                rec = self.ledger.ingest_source(run_id, e.data, lane=lane, **meta)
                note = "local file ingested"
            else:
                f = fetched.get(e.key) or {}
                if f.get("attempt_id"):
                    try:
                        rec = self.ledger.source_from_attempt(run_id, str(f["attempt_id"]), lane=lane, **meta)
                        note = f"fetched: HTTP {f.get('status')}"
                    except LedgerError as exc:
                        rec = self.ledger.unretrieved_source(run_id, lane=lane, **meta)
                        note = f"fetched but not bound: {exc}"
                    usage = self.c.conn.execute(
                        "SELECT usage_json FROM attempts WHERE attempt_id = ?", (f["attempt_id"],)
                    ).fetchone()
                    media = (json.loads(usage["usage_json"] or "{}") if usage else {}).get("content_type")
                else:
                    rec = self.ledger.unretrieved_source(run_id, lane=lane, **meta)
                    note = str(f.get("error") or "not fetched")
            text_id: str | None = None
            if rec.existence_check == "verified":
                if media and media.split(";")[0].strip().lower() in TEXT_MEDIA:
                    text_id = rec.source_id
                else:
                    try:
                        text_id = self.ledger.extract_source(run_id, rec.source_id, media_type=media).source_id
                    except (LedgerError, ExtractionFailed) as exc:
                        note += f"; text extraction failed: {exc}"[:300]
            bound[e.key] = {
                "title": e.title,
                "edition": e.edition,
                "source_id": rec.source_id,
                "text_source_id": text_id,
                "existence": rec.existence_check,
                "note": note[:400],
            }
        self._event(
            run_id, state.SOURCES_BOUND, run_id, f"{len(bound)} sources bound", {"sources": bound}, "controller"
        )

    def _apply_claims(self, task: Any, env: ResultEnvelope, proposed: list[str]) -> None:
        run_id = task["run_id"]
        claims = env.result.get("claims") or []
        draft_deps = [  # a claim exists because this package read this draft (review M6)
            Dependency("package", str(task["package_id"]), str(task["package_digest"])),
            Dependency("input", "draft", str(state.run_input(self.c.conn, run_id, "draft"))),
            Dependency("prompt", "preamble", PREAMBLE_DIGEST),
        ]
        for i, (c, oid) in enumerate(zip(claims, proposed, strict=True)):
            scope = Scope.from_json(c["claimed_scope"])
            claim = self.ledger.add_claim(
                run_id,
                text=str(c["claim_text"]),
                claim_type=str(c.get("claim_type") or "observation"),
                claimed_scope=scope,
                evidence_scope=scope,  # placeholder until a passage is located; support stays not_checked
                actor=f"task:{task['task_id']}",
                depends_on=draft_deps,
            )
            self.c.conn.execute(
                "INSERT INTO obligation_claims (obligation_id, run_id, claim_id, ordinal) VALUES (?,?,?,?)",
                (oid, run_id, claim.claim_id, i),
            )
        self._event(
            run_id,
            "brief.claims_extracted",
            task["task_id"],
            f"{len(claims)} claims extracted, {len(env.result.get('dropped') or [])} dropped",
            {"dropped": env.result.get("dropped") or [], "questions": env.result.get("questions") or []},
            f"task:{task['task_id']}",
        )

    def _deps(self, run_id: str, locs: list[Locator], package: tuple[str, str]) -> list[Dependency]:
        snap = self.ledger.snapshot(run_id)
        out: list[Dependency] = []
        for loc in locs:
            src = snap.sources[loc.source_id]
            out.append(Dependency("source", src.source_id, src.content_digest))
            ref = src.retrieval_ref
            if src.retrieval_kind == "extraction" and ref is not None and ref in snap.sources:
                parent = snap.sources[ref]
                out.append(Dependency("source", parent.source_id, parent.content_digest))
                if src.extractor_id and src.extractor_digest:
                    out.append(Dependency("package", src.extractor_id, src.extractor_digest))
        for checker in (LOCATOR_CHECKER, NUMERIC_CHECKER):
            out.append(Dependency("package", checker, self.ledger.allow[checker]))
        out.append(Dependency("package", package[0], package[1]))
        out.append(Dependency("prompt", "preamble", PREAMBLE_DIGEST))
        return list(dict.fromkeys(out))

    def _set_obligation(self, task: Any, status: str, reason: str) -> None:
        self.c.conn.execute(
            "UPDATE obligations SET status = ? WHERE obligation_id = ?", (status, task["obligation_id"])
        )
        self._event(task["run_id"], f"obligation.{status}", task["obligation_id"], reason[:300], {}, "controller")

    def _apply_located(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        run_id = task["run_id"]
        cid = self._claim_id(task)
        assert cid is not None  # check() refused otherwise
        res = env.result
        if env.kind not in ("candidate", "contrary_evidence"):
            why = res.get("host_note") or res.get("reason") or env.kind
            self._set_obligation(task, "unmet", f"{env.kind}: {why}")
            return
        locs = [Locator.from_json(loc.model_dump(mode="json", exclude_none=True)) for loc in env.locators]
        # The located passage is the cited passage the claim is checked against, so it is recorded as the claim's
        # support locator either way; whether it supports the claim is the support status (ADR-029 §6a). A
        # contrary passage also opens a counterexample objection, so the reader and the brief see it.
        claim = self.ledger.revise_claim(
            cid,
            actor=f"task:{task['task_id']}",
            reason=f"passage located ({env.kind})",
            evidence=[Evidence(loc, "supports") for loc in locs],
            evidence_scope=Scope.from_json(res["evidence_scope"]),
            depends_on=_merge(
                self.ledger.current(cid).depends_on,
                self._deps(run_id, locs, (task["package_id"], task["package_digest"])),
            ),
        )
        if env.kind == "contrary_evidence":
            self.ledger.add_objection(
                run_id,
                claim_ids=[claim.claim_id],
                raised_by="investigator",
                kind="counterexample",
                statement=str(res.get("reason") or "the cited source contradicts the claim")[:600],
                evidence=locs,
            )
        self._set_obligation(task, "discharged", f"{env.kind} with {len(locs)} locator(s)")

    def _apply_checks(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        cid = self._claim_id(task)
        if cid is not None:
            self.ledger.run_checks(task["run_id"], [cid])

    def _apply_reading(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        run_id = task["run_id"]
        cid = self._claim_id(task)
        assert cid is not None
        claim = self.ledger.current(cid)
        res = env.result
        # The host rebuilds the zero-context packet (review minors 8 and 9). Whether there was a passage to read
        # is decided here, not taken from the reply, so a model cannot suppress its own review by echoing the
        # host's "no passage" reason; and the packet the worker reports must be the one the host would build.
        bound = state.bound_sources(self.c.conn, run_id)
        key_of = {b.text_source_id: k for k, b in bound.items() if b.text_source_id}
        fresh = packets.reader_packet(
            claim, self.ledger.snapshot(run_id), self.c.artifacts.read, self.ledger.allow, key_of
        )
        if not fresh["passages"]:
            return  # nothing to review; the claim is not checked for want of a passage
        sent = res.get("packet")
        if not isinstance(sent, dict) or packets.digest(sent) != res.get("packet_digest"):
            raise LedgerError("the reader result does not carry the packet it reports")
        if sent.keys() != fresh.keys() or sent["claim"] != fresh["claim"] or sent["passages"] != fresh["passages"]:
            raise LedgerError("the reader packet is not the zero-context packet the host builds for this claim")
        attempts = [a for a in res.get("attempts") or [] if a]
        locate = self._executor_attempt(task)
        reviewed = env.kind == "candidate"
        self.ledger.add_review(
            run_id,
            audit_kind="entailment",
            verdict="PASS" if reviewed else "REVIEW_UNAVAILABLE",
            subject_ids=[claim.ref],
            subject_digests=[sha256_bytes(claim.text.encode("utf-8")), str(res.get("packet_digest"))],
            depends_on=[  # the reader's answer rests on its package, the preamble and the exact packet (docs/06 §2)
                Dependency("package", str(task["package_id"]), str(task["package_digest"])),
                Dependency("prompt", "preamble", PREAMBLE_DIGEST),
                Dependency("packet", str(task["task_id"]), str(res.get("packet_digest"))),
            ],
            independence=REVIEWER_DECLARED,
            per_claim=[
                {
                    "claim_id": claim.claim_id,
                    "support_status": str(res.get("support_status")) if reviewed else "not_checked",
                    "scope_relation": str(res.get("scope_relation") or ""),
                    "reason": str(res.get("reason") or "")[:600],
                }
            ],
            attempt_id=attempts[-1] if attempts else None,
            executor_attempt_id=locate,
        )

    def _executor_attempt(self, task: Any) -> str | None:
        """The investigator's last model attempt for this obligation (the executor of what is reviewed)."""
        row = self.c.conn.execute(
            "SELECT a.attempt_id FROM attempts a JOIN tasks t ON t.task_id = a.task_id JOIN grants g"
            " ON g.grant_id = a.grant_id WHERE t.run_id = ? AND t.node_id = 'locate_passages' AND t.obligation_id = ?"
            " AND g.effect = 'model_call' AND a.state = 'SETTLED'"
            " ORDER BY a.created_at DESC, a.attempt_id DESC LIMIT 1",
            (task["run_id"], task["obligation_id"]),
        ).fetchone()
        return str(row["attempt_id"]) if row else None

    def _apply_objections(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        cid = self._claim_id(task)
        assert cid is not None
        for o in env.result.get("objections") or []:
            statement = str(o["statement"])
            if o.get("basis") == "granted sources only":
                statement += " (no quote: the reviewer read only the sources granted to this task)"
            self.ledger.add_objection(
                task["run_id"],
                claim_ids=[cid],
                raised_by="counterexample_reviewer",
                kind=str(o["kind"]),
                statement=statement[:800],
                evidence=[Locator.from_json(loc) for loc in o.get("locators") or []],
            )

    def _apply_proposals(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        for p in env.result.get("proposals") or []:
            payload = json.loads(canonical_json(json.loads(json.dumps(p), parse_float=str)))
            self._event(
                task["run_id"],
                "resolution.proposed",
                str(p["objection_id"]),
                f"{p.get('action')} proposed by the adjudicator; not applied",
                payload,
                f"task:{task['task_id']}",
            )

    # ------------------------------------------------------------------ render and anchor check

    def _apply_render(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        run_id = task["run_id"]
        snap = self.ledger.refresh(run_id)
        evidence = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, self.ledger.allow)
        failed = [
            t["node_id"]
            for t in self.c.tasks(run_id)
            if t["state"] == "FAILED" or (t["state"] == "SKIPPED" and (t["skip_reason"] or "").startswith("upstream"))
        ]
        others = self.other_obligations(run_id)
        approved_unchecked = [o for o in others if o["status"] in ("open", "discharged", "unmet")]
        doc = render.document(snap, evidence, complete=not failed and not approved_unchecked, others=others)
        md = render.markdown(
            doc,
            snap,
            evidence,
            self.ledger.allow,
            self.c.artifacts.read,
            self.proposals(run_id),
            self.not_checked(run_id),
        )
        conn = self.c.conn
        doc_digest = self.c.artifacts.put(conn, canonical_json(doc), media_type="application/json")
        md_digest = self.c.artifacts.put(conn, md.encode("utf-8"), media_type="text/markdown")
        self._event(
            run_id,
            RENDERED,
            task["task_id"],
            f"brief rendered ({doc['completion']})",
            {
                "document": doc_digest,
                "markdown": md_digest,
                "ledger_digest": snap.digest,
                "failed_nodes": sorted(set(failed)),
            },
            "controller",
        )

    def _anchor(self, run_id: str) -> tuple[str, list[str]]:
        doc = self.document(run_id)
        snap = self.ledger.snapshot(run_id)
        evidence = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, self.ledger.allow)
        result = evaluate_export("export_gate", load_policy("export.v1"), snap, doc, evidence)
        return result.verdict, list(result.reasons)

    def _apply_anchor(self, task: Any, env: ResultEnvelope, _p: list[str]) -> None:
        verdict, reasons = self._anchor(task["run_id"])
        self._event(
            task["run_id"],
            "brief.anchor_checked",
            task["task_id"],
            f"export.v1 -> {verdict}",
            {"reasons": reasons},
            "controller",
        )

    # ------------------------------------------------------------------ reads for the gate and the CLI

    def rendered(self, run_id: str) -> dict[str, Any] | None:
        row = self.c.conn.execute(
            "SELECT payload_json FROM events WHERE run_id = ? AND type = ? ORDER BY seq DESC LIMIT 1",
            (run_id, RENDERED),
        ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def document(self, run_id: str) -> dict[str, Any] | None:
        r = self.rendered(run_id)
        if r is None:
            return None
        doc: dict[str, Any] = json.loads(self.c.artifacts.read(r["document"]))
        return doc

    def markdown(self, run_id: str) -> str | None:
        r = self.rendered(run_id)
        return self.c.artifacts.read(r["markdown"]).decode("utf-8") if r else None

    def claim_view(self, run_id: str, claim: str) -> str:
        """One claim as the brief renders it (``ih claim show``): the same renderer, over the current ledger.

        ``claim`` is a claim id or a ``claim_id@revision`` ref. Raises KeyError when the run has no such claim."""
        snap = self.ledger.snapshot(run_id)
        found = next((c for c in snap.claims if claim in (c.claim_id, c.ref) and c.status == "current"), None)
        found = found or next((c for c in snap.claims if c.ref == claim), None)
        if found is None:
            raise KeyError(claim)
        evidence = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, self.ledger.allow)
        lines = render._claim_block(
            found,
            snap,
            evidence,
            self.ledger.allow,
            self.c.artifacts.read,
            self.proposals(run_id),
            self.not_checked(run_id),
        )
        if found.status != "current":
            lines.insert(1, f"- This revision is {found.status}; it is not in the brief.")
        return "\n".join(lines)

    def proposals(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.c.conn.execute(
            "SELECT payload_json FROM events WHERE run_id = ? AND type = 'resolution.proposed' ORDER BY seq", (run_id,)
        ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows]

    def not_checked(self, run_id: str) -> dict[str, str]:
        """Why each extracted claim was not checked, from its obligation's record (shown in the brief)."""
        out: dict[str, str] = {}
        rows = self.c.conn.execute(
            "SELECT oc.claim_id, o.obligation_id, o.status, o.parameters_json FROM obligation_claims oc"
            " JOIN obligations o ON o.obligation_id = oc.obligation_id WHERE oc.run_id = ?",
            (run_id,),
        ).fetchall()
        for r in rows:
            params = json.loads(r["parameters_json"])
            if r["status"] == "rejected":
                out[r["claim_id"]] = "excluded at obligation review" + (
                    f" ({params['not_checkable_reason']})" if params.get("not_checkable_reason") else ""
                )
            elif r["status"] == "proposed_pending_approval":
                out[r["claim_id"]] = "never approved for checking"
            elif r["status"] == "unmet":
                ev = self.c.conn.execute(
                    "SELECT reason FROM events WHERE subject_id = ? AND type = 'obligation.unmet'"
                    " ORDER BY seq DESC LIMIT 1",
                    (r["obligation_id"],),
                ).fetchone()
                out[r["claim_id"]] = ev["reason"] if ev else "unmet"
            elif r["status"] == "open":  # approved, but its check did not finish (review minor 6)
                failed = self.c.conn.execute(
                    "SELECT e.reason FROM events e JOIN tasks t ON t.task_id = e.subject_id"
                    " WHERE t.obligation_id = ? AND e.to_state IN ('FAILED', 'SKIPPED', 'CANCELLED')"
                    " ORDER BY e.seq DESC LIMIT 1",
                    (r["obligation_id"],),
                ).fetchone()
                out[r["claim_id"]] = f"the check did not finish: {failed['reason']}" if failed else "not run"
        return out

    def other_obligations(self, run_id: str) -> list[dict[str, Any]]:
        """Obligations with no claim from the draft: worker proposals in any state, and capability gaps. The brief
        lists every one of them (docs/06 §4, review B1); the completion guard checks that it does."""
        rows = self.c.conn.execute(
            "SELECT o.obligation_id, o.predicate, o.status, o.parameters_json, g.reason AS gap FROM obligations o"
            " LEFT JOIN obligation_claims oc ON oc.obligation_id = o.obligation_id"
            " LEFT JOIN capability_gaps g ON g.obligation_id = o.obligation_id"
            " WHERE o.run_id = ? AND oc.claim_id IS NULL ORDER BY o.obligation_id",
            (run_id,),
        ).fetchall()
        out = []
        for r in rows:
            params = json.loads(r["parameters_json"])
            out.append(
                {
                    "obligation_id": r["obligation_id"],
                    "predicate": r["predicate"],
                    "status": r["status"],
                    "text": str(params.get("claim_text") or "")[:500],
                    "reason": r["gap"] or "",
                }
            )
        return out


def _merge(old: Any, new: list[Dependency]) -> list[Dependency]:
    """A revision keeps what the claim already rested on (the intake, the draft) and adds the new dependencies."""
    out: list[Dependency] = []
    for d in [*old, *new]:
        if d not in out:
            out.append(d)
    return out
