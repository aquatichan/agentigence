"""The claim ledger over run.db (H06). The controller is the only writer.

Workers reach the ledger only through :meth:`Ledger.add_claim`, :meth:`Ledger.add_review` and
:meth:`Ledger.add_objection`, all of which the controller calls when it commits their results. Check records
are written only by :meth:`Ledger.run_checks`, which runs first-party checkers on stored bytes (ADR-024 §1).
A database trigger refuses a deterministic review without the controller as writer and a checker digest.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from intelligence_harness.checks import existence, first_party_allowlist, locator, numeric
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.core.ids import new_id
from intelligence_harness.store import events
from intelligence_harness.store.events import utc_now

from . import scope as scope_mod
from .levels import compute_level
from .records import (
    CheckerAllowlist,
    ClaimRecord,
    Dependency,
    Evidence,
    LedgerSnapshot,
    Locator,
    ObjectionRecord,
    ReviewRecord,
    Scope,
    SourceRecord,
)
from .support import SUPPORT_STATUSES, derive_support, locator_check, locator_verdict, numeric_check

if TYPE_CHECKING:
    from intelligence_harness.control.controller import Controller

EMPTY_DIGEST = sha256_bytes(b"")
CLAIM_STATUSES = frozenset({"current", "stale", "narrowed", "unresolved", "withdrawn"})
OBJECTION_RESOLUTIONS = frozenset(
    {"resolved_narrowed", "resolved_rejected_with_evidence", "accepted_withdrawn", "unresolved_disclosed"}
)


class LedgerError(ValueError):
    """A ledger write was refused."""


class Ledger:
    def __init__(self, controller: Controller, allowlist: CheckerAllowlist | None = None) -> None:
        self.c = controller
        self.allow: dict[str, str] = dict(allowlist if allowlist is not None else first_party_allowlist())

    # ------------------------------------------------------------------ helpers

    @property
    def conn(self) -> Any:
        return self.c.conn

    def _event(
        self,
        conn: Any,
        run_id: str,
        type_: str,
        subject: str,
        reason: str,
        payload: dict[str, Any],
        actor: str = "controller",
    ) -> str:
        return events.append(
            conn, run_id=run_id, type=type_, actor=actor, subject_id=subject, reason=reason, payload=payload
        ).event_id

    # ------------------------------------------------------------------ sources

    def _insert_source(self, conn: Any, run_id: str, rec: SourceRecord) -> None:
        conn.execute(
            "INSERT INTO sources (source_id, kind, title, identifier, retrieved_at, content_digest, edition,"
            " existence_check,"
            " source_family, quality, flow_label_json, run_id, retrieval_kind, retrieval_ref, retrieval_digest,"
            " requested_edition) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                rec.source_id,
                rec.kind,
                rec.title,
                rec.identifier,
                utc_now(),
                rec.content_digest,
                rec.edition,
                rec.existence_check,
                rec.source_family,
                rec.quality,
                json.dumps({"untrusted": True}),
                run_id,
                rec.retrieval_kind,
                rec.retrieval_ref,
                rec.retrieval_digest,
                rec.requested_edition,
            ),
        )

    def source_from_attempt(self, run_id: str, attempt_id: str, **meta: Any) -> SourceRecord:
        """Register a source retrieved through the broker. Existence comes from the attempt row only (T-EV-1)."""
        row = self.conn.execute(
            "SELECT a.*, t.run_id AS task_run, g.effect AS effect FROM attempts a"
            " JOIN tasks t ON t.task_id = a.task_id JOIN grants g ON g.grant_id = a.grant_id"
            " WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()
        if row is None or row["task_run"] != run_id:
            raise LedgerError(f"attempt {attempt_id} is not in run {run_id}")
        attempt = dict(row)
        attempt["usage"] = json.loads(row["usage_json"]) if row["usage_json"] else {}
        state, content, reason = existence.from_attempt(attempt)
        rec = SourceRecord(
            source_id=new_id("source"),
            content_digest=content or EMPTY_DIGEST,
            existence_check=state,  # type: ignore[arg-type]
            retrieval_kind="attempt" if content else None,
            retrieval_ref=attempt_id if content else None,
            retrieval_digest=content,
            **_source_meta(meta),
        )
        with self.c._txn() as conn:
            self._insert_source(conn, run_id, rec)
            self._event(
                conn,
                run_id,
                "source.registered",
                rec.source_id,
                reason,
                {"attempt_id": attempt_id, "existence_check": state, "content_digest": rec.content_digest},
            )
        return rec

    def ingest_source(self, run_id: str, data: bytes, *, actor: str = "controller", **meta: Any) -> SourceRecord:
        """A local file the person supplied. The ingestion event is the existence record."""
        with self.c._txn() as conn:
            content = self.c.artifacts.put(
                conn,
                data,
                media_type="application/octet-stream",
                flow_label={"untrusted": True, "destinations": ["local"]},
            )
            source_id = new_id("source")
            event_id = self._event(
                conn,
                run_id,
                "source.ingested",
                source_id,
                "local file ingested",
                {"content_digest": content, "bytes": len(data)},
                actor=actor,
            )
            rec = SourceRecord(
                source_id=source_id,
                content_digest=content,
                existence_check="verified",
                retrieval_kind="ingest",
                retrieval_ref=event_id,
                retrieval_digest=content,
                **_source_meta(meta),
            )
            self._insert_source(conn, run_id, rec)
        return rec

    def unretrieved_source(self, run_id: str, **meta: Any) -> SourceRecord:
        """A source named in the input that has not been retrieved. It stays unverified."""
        rec = SourceRecord(
            source_id=new_id("source"), content_digest=EMPTY_DIGEST, existence_check="unverified", **_source_meta(meta)
        )
        with self.c._txn() as conn:
            self._insert_source(conn, run_id, rec)
            self._event(
                conn,
                run_id,
                "source.registered",
                rec.source_id,
                "named in the input; not retrieved",
                {"existence_check": "unverified"},
            )
        return rec

    # ------------------------------------------------------------------ claims

    def _insert_claim(self, conn: Any, claim: ClaimRecord) -> None:
        conn.execute(
            "INSERT INTO claims (claim_id, revision, run_id, text, claim_type, claimed_scope_json, evidence_scope_json,"
            " support_status, reproduction_level, status, supersedes, date_sensitive, depends_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                claim.claim_id,
                claim.revision,
                claim.run_id,
                claim.text,
                claim.claim_type,
                json.dumps(claim.claimed_scope.to_json(), sort_keys=True),
                json.dumps(claim.evidence_scope.to_json(), sort_keys=True),
                claim.support_status,
                claim.reproduction_level,
                claim.status,
                claim.supersedes,
                int(claim.date_sensitive),
                json.dumps([d.to_json() for d in claim.depends_on], sort_keys=True),
            ),
        )
        for ev in claim.evidence:
            conn.execute(
                "INSERT INTO claim_evidence (claim_id, revision, locator_json, relation) VALUES (?,?,?,?)",
                (claim.claim_id, claim.revision, json.dumps(ev.locator.to_json(), sort_keys=True), ev.relation),
            )
        for dep in claim.depends_on:
            conn.execute(
                "INSERT INTO deps (dependent_kind, dependent_id, dep_kind, dep_ref, dep_digest)"
                " VALUES ('claim',?,?,?,?)",
                (claim.ref, dep.kind, dep.ref, dep.digest),
            )

    def add_claim(
        self,
        run_id: str,
        *,
        text: str,
        claim_type: str,
        claimed_scope: Scope,
        evidence_scope: Scope,
        evidence: Sequence[Evidence] = (),
        depends_on: Sequence[Dependency] = (),
        date_sensitive: bool = False,
        actor: str = "controller",
    ) -> ClaimRecord:
        """A new claim. Support and level always start at not_checked / R0, whatever the caller wants (I8)."""
        claim = ClaimRecord(
            claim_id=new_id("claim"),
            revision=1,
            run_id=run_id,
            text=text,
            claim_type=claim_type,
            claimed_scope=claimed_scope,
            evidence_scope=evidence_scope,
            evidence=tuple(evidence),
            depends_on=tuple(depends_on),
            date_sensitive=date_sensitive,
        )
        with self.c._txn() as conn:
            self._insert_claim(conn, claim)
            self._event(
                conn, run_id, "claim.added", claim.ref, "claim recorded", {"claim_type": claim_type}, actor=actor
            )
        return claim

    def current(self, claim_id: str) -> ClaimRecord:
        row = self.conn.execute(
            "SELECT * FROM claims WHERE claim_id = ? ORDER BY revision DESC LIMIT 1", (claim_id,)
        ).fetchone()
        if row is None:
            raise KeyError(claim_id)
        return self._claim(row)

    def _claim(self, row: Any) -> ClaimRecord:
        ev = self.conn.execute(
            "SELECT locator_json, relation FROM claim_evidence WHERE claim_id = ? AND revision = ? ORDER BY rowid",
            (row["claim_id"], row["revision"]),
        ).fetchall()
        return ClaimRecord(
            claim_id=row["claim_id"],
            revision=row["revision"],
            run_id=row["run_id"],
            text=row["text"],
            claim_type=row["claim_type"],
            claimed_scope=Scope.from_json(json.loads(row["claimed_scope_json"])),
            evidence_scope=Scope.from_json(json.loads(row["evidence_scope_json"])),
            evidence=tuple(Evidence(Locator.from_json(json.loads(e["locator_json"])), e["relation"]) for e in ev),
            depends_on=tuple(Dependency.from_json(d) for d in json.loads(row["depends_json"])),
            status=row["status"],
            support_status=row["support_status"],
            reproduction_level=row["reproduction_level"],
            supersedes=row["supersedes"],
            date_sensitive=bool(row["date_sensitive"]),
        )

    def revise_claim(
        self, claim_id: str, *, actor: str, reason: str, old_status: str = "stale", **changes: Any
    ) -> ClaimRecord:
        """A new revision; the old one keeps its row with ``old_status``. Support and level restart (I8)."""
        old = self.current(claim_id)
        if old_status not in CLAIM_STATUSES - {"current"}:
            raise LedgerError(f"old revision status {old_status!r}")
        allowed = {"text", "claim_type", "claimed_scope", "evidence_scope", "evidence", "depends_on", "date_sensitive"}
        if set(changes) - allowed:
            raise LedgerError(f"cannot change {sorted(set(changes) - allowed)}")
        fields = {**old.__dict__, **{k: tuple(v) if k in ("evidence", "depends_on") else v for k, v in changes.items()}}
        fields.update(
            revision=old.revision + 1,
            status="current",
            support_status="not_checked",
            reproduction_level="R0",
            supersedes=old.ref,
        )
        new = ClaimRecord(**fields)
        with self.c._txn() as conn:
            conn.execute(
                "UPDATE claims SET status = ? WHERE claim_id = ? AND revision = ?", (old_status, claim_id, old.revision)
            )
            self._insert_claim(conn, new)
            self._event(
                conn,
                old.run_id,
                "claim.revised",
                new.ref,
                reason,
                {"supersedes": old.ref, "old_status": old_status},
                actor=actor,
            )
        return new

    def narrow_claim(
        self, claim_id: str, claimed_scope: Scope, *, approver: str, text: str | None = None
    ) -> ClaimRecord:
        """``ih claim narrow``: a human narrows the claimed scope. Open scope objections close as resolved_narrowed."""
        if not approver.startswith("human:"):
            raise LedgerError("only a human may narrow a claim")
        changes: dict[str, Any] = {"claimed_scope": claimed_scope}
        if text is not None:
            changes["text"] = text
        new = self.revise_claim(
            claim_id, actor=approver, reason="narrowed by a human", old_status="narrowed", **changes
        )
        return new

    def set_status(self, claim_id: str, status: str, *, actor: str, reason: str) -> ClaimRecord:
        if status not in CLAIM_STATUSES:
            raise LedgerError(f"unknown claim status {status!r}")
        if status == "withdrawn" and not actor.startswith("human:"):
            raise LedgerError("only a human may withdraw a claim")
        claim = self.current(claim_id)
        with self.c._txn() as conn:
            conn.execute(
                "UPDATE claims SET status = ? WHERE claim_id = ? AND revision = ?", (status, claim_id, claim.revision)
            )
            self._event(
                conn,
                claim.run_id,
                "claim.status_changed",
                claim.ref,
                reason,
                {"from": claim.status, "to": status},
                actor=actor,
            )
        return self.current(claim_id)

    # ------------------------------------------------------------------ reviews and objections

    def add_review(
        self,
        run_id: str,
        *,
        audit_kind: str,
        verdict: str,
        subject_ids: Sequence[str],
        subject_digests: Sequence[str],
        independence: Mapping[str, Any],
        per_claim: Sequence[Mapping[str, str]] = (),
        deterministic: bool = False,
        attempt_id: str | None = None,
    ) -> str:
        """A worker's review (semantic reader, counterexample search). It can never be a check record (ADR-024 §1)."""
        if deterministic:
            raise PermissionError(
                "workers cannot write deterministic reviews; only first-party checkers can (ADR-024 §1)"
            )
        if not subject_digests:
            raise LedgerError("a review needs at least one subject digest")
        for entry in per_claim:
            if entry.get("support_status") not in SUPPORT_STATUSES:
                raise LedgerError(f"support_status {entry.get('support_status')!r} is not in the schema vocabulary")
        return self._insert_review(
            run_id,
            ReviewRecord(
                review_id=new_id("review"),
                audit_kind=audit_kind,
                verdict=verdict,
                deterministic=False,
                writer="worker",
                subject_ids=tuple(subject_ids),
                subject_digests=tuple(subject_digests),
                attempt_id=attempt_id,
                independence=self._attested_independence(run_id, independence, attempt_id),
                per_claim=tuple(dict(p) for p in per_claim),
            ),
            actor="worker",
        )

    def _attested_independence(
        self, run_id: str, declared: Mapping[str, Any], attempt_id: str | None
    ) -> dict[str, Any]:
        """Review M8: identity and catch rate never come from the caller.

        The reviewer's identity comes from its SETTLED attempt's recorded model, when there is one; otherwise it
        is ``caller-declared``. The executor's identity is not known to this call, so it is ``caller-declared``.
        ``measured_catch_rate`` comes only from evaluation records, which v0.1 does not have, so it is None and
        no review is labelled "independent" in v0.1 (I9).
        """
        out = dict(declared)
        reviewer: dict[str, Any] = {"requested": "unknown", "returned": None, "provider_family": None}
        reviewer["identity_source"] = "caller-declared"
        if attempt_id is not None:
            row = self.conn.execute(
                "SELECT a.state, a.model_json, t.run_id FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
                " WHERE a.attempt_id = ?",
                (attempt_id,),
            ).fetchone()
            if row is None or row["run_id"] != run_id or row["state"] != "SETTLED":
                raise LedgerError(f"attempt {attempt_id} is not a SETTLED attempt of run {run_id}")
            model = json.loads(row["model_json"]) if row["model_json"] else {}
            if model.get("returned"):
                reviewer = {
                    "requested": str(model.get("requested") or model["returned"]),
                    "returned": str(model["returned"]),
                    "provider_family": model.get("provider_family"),
                    "identity_source": "provider-reported",
                }
        executor = dict(declared.get("executor") or {"requested": "unknown", "returned": None, "provider_family": None})
        executor["identity_source"] = "caller-declared"
        out.update(reviewer=reviewer, executor=executor, measured_catch_rate=None)
        return out

    def _insert_review(self, run_id: str, r: ReviewRecord, *, actor: str) -> str:
        with self.c._txn() as conn:
            conn.execute(
                "INSERT INTO reviews (review_id, audit_kind, verdict, deterministic, independence_json, per_claim_json,"
                " attempt_id, stale, created_at, run_id, writer, checker_id, checker_digest, result_json)"
                " VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?,?)",
                (
                    r.review_id,
                    r.audit_kind,
                    r.verdict,
                    int(r.deterministic),
                    json.dumps(dict(r.independence), sort_keys=True),
                    json.dumps([dict(p) for p in r.per_claim], sort_keys=True),
                    r.attempt_id,
                    utc_now(),
                    run_id,
                    r.writer,
                    r.checker_id,
                    r.checker_digest,
                    json.dumps(dict(r.result), sort_keys=True),
                ),
            )
            for sid, sdig in zip(r.subject_ids, _pad(r.subject_digests, len(r.subject_ids)), strict=True):
                conn.execute(
                    "INSERT INTO review_subjects (review_id, subject_id, subject_digest) VALUES (?,?,?)",
                    (r.review_id, sid, sdig),
                )
            for extra in r.subject_digests[len(r.subject_ids) :]:
                conn.execute(
                    "INSERT INTO review_subjects (review_id, subject_id, subject_digest) VALUES (?,?,?)",
                    (r.review_id, None, extra),
                )
            self._event(
                conn,
                run_id,
                "check.recorded" if r.deterministic else "review.recorded",
                r.review_id,
                f"{r.audit_kind} {r.verdict}",
                {"checker_id": r.checker_id, "checker_digest": r.checker_digest},
                actor=actor,
            )
        return r.review_id

    def add_objection(
        self,
        run_id: str,
        *,
        claim_ids: Sequence[str],
        raised_by: str,
        kind: str,
        statement: str,
        evidence: Sequence[Locator] = (),
        status: str = "open",
    ) -> str:
        """A worker's or a human's objection. Only ``open`` or ``unresolved_disclosed``; never as the controller."""
        if raised_by == "controller":
            raise LedgerError("raised_by 'controller' is reserved for the controller's own rules")
        if status not in ("open", "unresolved_disclosed"):
            raise LedgerError(f"a new objection cannot start as {status!r}")
        return self._open_objection(run_id, claim_ids, raised_by, kind, statement, evidence, status)

    def _open_objection(
        self,
        run_id: str,
        claim_ids: Sequence[str],
        raised_by: str,
        kind: str,
        statement: str,
        evidence: Sequence[Locator] = (),
        status: str = "open",
    ) -> str:
        oid = new_id("objection")
        with self.c._txn() as conn:
            conn.execute(
                "INSERT INTO objections (objection_id, raised_by, kind, statement, evidence_json, status, run_id)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    oid,
                    raised_by,
                    kind,
                    statement,
                    json.dumps([e.to_json() for e in evidence], sort_keys=True),
                    status,
                    run_id,
                ),
            )
            for cid in claim_ids:
                conn.execute("INSERT INTO objection_claims (objection_id, claim_id) VALUES (?,?)", (oid, cid))
            self._event(
                conn,
                run_id,
                "objection.opened",
                oid,
                statement[:200],
                {"kind": kind, "claim_ids": list(claim_ids), "status": status},
                actor=raised_by,
            )
        return oid

    def resolve_objection(self, objection_id: str, status: str, *, actor: str, note: str) -> None:
        if status not in OBJECTION_RESOLUTIONS:
            raise LedgerError(f"unknown resolution {status!r}")
        if not actor.startswith("human:") and actor != "controller":
            raise LedgerError("objections are resolved by a human or by the controller's own scope rule")
        row = self.conn.execute(
            "SELECT run_id, status FROM objections WHERE objection_id = ?", (objection_id,)
        ).fetchone()
        if row is None:
            raise KeyError(objection_id)
        with self.c._txn() as conn:
            conn.execute(
                "UPDATE objections SET status = ?, resolution_note = ? WHERE objection_id = ?",
                (status, note, objection_id),
            )
            self._event(
                conn,
                row["run_id"],
                "objection.resolved",
                objection_id,
                note,
                {"from": row["status"], "to": status},
                actor=actor,
            )

    def link_scope(self, run_id: str, child: str, parent: str, *, approver: str) -> None:
        """A human-approved registry link: ``child`` is narrower than ``parent`` (ADR-025 §6)."""
        if not approver.startswith("human:"):
            raise LedgerError("scope links need a human approver; a model may only propose them")
        with self.c._txn() as conn:
            conn.execute(
                "INSERT INTO scope_links (run_id, child, parent, approved_by) VALUES (?,?,?,?)",
                (run_id, scope_mod.normalise(child), scope_mod.normalise(parent), approver),
            )
            self._event(
                conn, run_id, "scope.linked", child, f"{child} is within {parent}", {"parent": parent}, actor=approver
            )

    # ------------------------------------------------------------------ snapshot

    def snapshot(self, run_id: str) -> LedgerSnapshot:
        rows = self.conn.execute(
            "SELECT c.* FROM claims c WHERE c.run_id = ? AND c.revision ="
            " (SELECT MAX(revision) FROM claims c2 WHERE c2.claim_id = c.claim_id) ORDER BY c.claim_id",
            (run_id,),
        ).fetchall()
        claims = tuple(self._claim(r) for r in rows)
        sources = {
            r["source_id"]: SourceRecord(
                source_id=r["source_id"],
                kind=r["kind"],
                title=r["title"],
                identifier=r["identifier"],
                content_digest=r["content_digest"],
                existence_check=r["existence_check"],
                source_family=r["source_family"],
                quality=r["quality"],
                edition=r["edition"],
                requested_edition=r["requested_edition"],
                retrieval_kind=r["retrieval_kind"],
                retrieval_ref=r["retrieval_ref"],
                retrieval_digest=r["retrieval_digest"],
            )
            for r in self.conn.execute("SELECT * FROM sources WHERE run_id = ?", (run_id,))
        }
        reviews = []
        for r in self.conn.execute("SELECT * FROM reviews WHERE run_id = ? ORDER BY review_id", (run_id,)):
            subs = self.conn.execute(
                "SELECT subject_id, subject_digest FROM review_subjects WHERE review_id = ? ORDER BY rowid",
                (r["review_id"],),
            ).fetchall()
            reviews.append(
                ReviewRecord(
                    review_id=r["review_id"],
                    audit_kind=r["audit_kind"],
                    verdict=r["verdict"],
                    deterministic=bool(r["deterministic"]),
                    writer=r["writer"],
                    subject_ids=tuple(s["subject_id"] for s in subs if s["subject_id"] is not None),
                    subject_digests=tuple(s["subject_digest"] for s in subs if s["subject_digest"] is not None),
                    checker_id=r["checker_id"],
                    checker_digest=r["checker_digest"],
                    attempt_id=r["attempt_id"],
                    independence=json.loads(r["independence_json"]),
                    per_claim=tuple(json.loads(r["per_claim_json"])),
                    result=json.loads(r["result_json"]),
                    stale=bool(r["stale"]),
                )
            )
        objections = []
        for o in self.conn.execute("SELECT * FROM objections WHERE run_id = ? ORDER BY objection_id", (run_id,)):
            cids = [
                x["claim_id"]
                for x in self.conn.execute(
                    "SELECT claim_id FROM objection_claims WHERE objection_id = ? ORDER BY rowid", (o["objection_id"],)
                )
            ]
            objections.append(
                ObjectionRecord(
                    objection_id=o["objection_id"],
                    claim_ids=tuple(cids),
                    raised_by=o["raised_by"],
                    kind=o["kind"],
                    statement=o["statement"],
                    evidence=tuple(Locator.from_json(e) for e in json.loads(o["evidence_json"])),
                    status=o["status"],
                    resolution_note=o["resolution_note"],
                )
            )
        registry = {
            r["child"]: r["parent"]
            for r in self.conn.execute("SELECT child, parent FROM scope_links WHERE run_id = ?", (run_id,))
        }
        return LedgerSnapshot(run_id, claims, sources, tuple(reviews), tuple(objections), registry)

    # ------------------------------------------------------------------ deterministic checks

    def _check_review(
        self,
        run_id: str,
        *,
        audit_kind: str,
        checker_id: str,
        verdict: str,
        subject_ids: Sequence[str],
        subject_digests: Sequence[str],
        result: Mapping[str, Any],
    ) -> str:
        return self._insert_review(
            run_id,
            ReviewRecord(
                review_id=new_id("review"),
                audit_kind=audit_kind,
                verdict=verdict,
                deterministic=True,
                writer="controller",
                subject_ids=tuple(subject_ids),
                subject_digests=tuple(subject_digests),
                checker_id=checker_id,
                checker_digest=self.allow[checker_id],
                independence={"executor": None, "reviewer": None},
                result=dict(result),
            ),
            actor="controller",
        )

    def run_checks(self, run_id: str, claim_ids: Iterable[str] | None = None) -> None:
        """Run the locator and number/unit/edition checkers for current claims, reusing existing check records.

        Each claim is checked in one transaction, so a check record and the objection it implies commit
        together (review m1). Objections are opened for every claim that cites a failing span, including when
        the failing check is reused (review M4).
        """
        wanted = set(claim_ids) if claim_ids is not None else None
        for claim_id in [c.claim_id for c in self.snapshot(run_id).claims]:
            if wanted is not None and claim_id not in wanted:
                continue
            with self.c._txn():
                self._check_claim(run_id, claim_id)

    def _check_claim(self, run_id: str, claim_id: str) -> None:
        snap = self.snapshot(run_id)
        claim = snap.claim(claim_id)
        if claim.status != "current":
            return
        spans: list[str] = []
        for loc in claim.support_locators():
            src = snap.sources.get(loc.source_id)
            if src is None or src.existence_check != "verified" or src.content_digest != loc.content_digest:
                continue  # support derivation reports these as not_checked; there are no bytes to check
            if locator_check(snap, loc, self.allow) is None:
                res = locator.check(self.c.artifacts.read(loc.content_digest), loc)
                self._check_review(
                    run_id,
                    audit_kind="locator_match",
                    checker_id=locator.CHECKER_ID,
                    verdict=res.verdict,
                    subject_ids=[loc.source_id],
                    subject_digests=[loc.content_digest],
                    result={"locator_key": loc.key, "span_digest": res.span_digest, "reason": res.reason},
                )
                snap = self.snapshot(run_id)
            verdict = locator_verdict(snap, loc, self.allow)
            if verdict == "FAIL":
                self._ensure_objection(run_id, snap, claim, "citation", "cited span does not match quote_digest", loc)
            elif verdict == "PASS":
                spans.append(
                    locator.slice_span(self.c.artifacts.read(loc.content_digest), loc).decode("utf-8", "replace")
                )
        if not spans or numeric_check(snap, claim, self.allow) is not None:
            return
        nums = numeric.check_numbers(claim.text, spans)
        editions = [
            numeric.check_edition(snap.sources[loc.source_id].requested_edition, snap.sources[loc.source_id].edition)
            for loc in claim.support_locators()
            if loc.source_id in snap.sources
        ]
        verdicts = [nums.verdict, *(e.verdict for e in editions)]
        verdict = next((v for v in ("FAIL", "ERROR", "PASS") if v in verdicts), "NOT_APPLICABLE")
        self._check_review(
            run_id,
            audit_kind="numeric_recompute",
            checker_id=numeric.CHECKER_ID,
            verdict=verdict,
            subject_ids=[claim.ref],
            subject_digests=[sha256_bytes(claim.text.encode("utf-8"))],
            result={
                "numbers": nums.reason,
                "mismatches": list(nums.mismatches),
                "editions": [e.reason for e in editions],
            },
        )
        if verdict == "FAIL":
            detail = "; ".join([*nums.mismatches, *(e.reason for e in editions if e.verdict == "FAIL")])
            self._ensure_objection(run_id, snap, claim, "arithmetic", f"number/unit/edition mismatch: {detail}")

    def _ensure_objection(
        self,
        run_id: str,
        snap: LedgerSnapshot,
        claim: ClaimRecord,
        kind: str,
        statement: str,
        loc: Locator | None = None,
    ) -> None:
        for o in snap.objections_for(claim.claim_id):
            if (
                o.raised_by == "controller"
                and o.kind == kind
                and o.status == "open"
                and (loc is None or loc in o.evidence)
            ):
                return
        self._open_objection(run_id, [claim.claim_id], "controller", kind, statement, [loc] if loc else [], "open")

    # ------------------------------------------------------------------ assessment

    def refresh(self, run_id: str) -> LedgerSnapshot:
        """Recompute support status and level for every current claim, and keep the controller's objections in step.

        One write transaction from the first read to the last update, so no commit lands in between (review m1).
        """
        with self.c._txn() as conn:
            snap = self.snapshot(run_id)
            for claim in snap.claims:
                if claim.status == "current":
                    self._sync_scope_objections(run_id, snap, claim)
                    self._sync_check_objections(snap, claim)
            snap = self.snapshot(run_id)
            for claim in snap.claims:
                status = derive_support(claim, snap, self.allow)
                level = compute_level(claim, snap, self.allow)
                if (status, level) != (claim.support_status, claim.reproduction_level):
                    conn.execute(
                        "UPDATE claims SET support_status = ?, reproduction_level = ?"
                        " WHERE claim_id = ? AND revision = ?",
                        (status, level, claim.claim_id, claim.revision),
                    )
                    self._event(
                        conn,
                        run_id,
                        "claim.assessed",
                        claim.ref,
                        "recomputed from records",
                        {"support_status": status, "reproduction_level": level},
                    )
            return self.snapshot(run_id)

    def _sync_check_objections(self, snap: LedgerSnapshot, claim: ClaimRecord) -> None:
        """Review m7: close the controller's citation/arithmetic objections that no longer apply to this revision."""
        failing = [loc for loc in claim.support_locators() if locator_verdict(snap, loc, self.allow) == "FAIL"]
        numeric_rec = numeric_check(snap, claim, self.allow)
        for o in snap.objections_for(claim.claim_id):
            if o.raised_by != "controller" or o.status != "open":
                continue
            if o.kind == "citation" and not any(loc in o.evidence for loc in failing):
                self.resolve_objection(
                    o.objection_id,
                    "resolved_narrowed",
                    actor="controller",
                    note=f"{claim.ref} no longer cites the failing span",
                )
            if o.kind == "arithmetic" and numeric_rec is not None and numeric_rec.verdict != "FAIL":
                self.resolve_objection(
                    o.objection_id, "resolved_narrowed", actor="controller", note=f"{claim.ref} passes the number check"
                )

    def _sync_scope_objections(self, run_id: str, snap: LedgerSnapshot, claim: ClaimRecord) -> None:
        if claim.claim_type in ("assumption", "forecast", "abstention"):
            return
        order = scope_mod.compare(claim.claimed_scope, claim.evidence_scope, snap.scope_registry)
        want = (
            "scope_inflation"
            if order is scope_mod.Order.WIDER
            else (
                "scope_unverified"
                if order in (scope_mod.Order.OVERLAPPING, scope_mod.Order.INCOMPARABLE, scope_mod.Order.UNKNOWN)
                else None
            )
        )
        mine = [
            o
            for o in snap.objections_for(claim.claim_id)
            if o.raised_by == "controller"
            and o.kind in ("scope_inflation", "scope_unverified")
            and o.status in ("open", "unresolved_disclosed")
        ]
        for o in mine:
            if o.kind != want:
                self.resolve_objection(
                    o.objection_id, "resolved_narrowed", actor="controller", note=f"scope is now {order.value}"
                )
        if want and not any(o.kind == want for o in mine):
            self._open_objection(
                run_id,
                [claim.claim_id],
                "controller",
                want,
                f"claimed scope vs evidence scope: {order.value}",
                (),
                "open" if want == "scope_inflation" else "unresolved_disclosed",
            )


def _source_meta(meta: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {"kind", "title", "identifier", "source_family", "quality", "edition", "requested_edition"}
    extra = set(meta) - allowed
    if extra:
        raise LedgerError(f"unknown source fields {sorted(extra)}")
    missing = {"kind", "title", "identifier", "source_family", "quality"} - set(meta)
    if missing:
        raise LedgerError(f"missing source fields {sorted(missing)}")
    return dict(meta)


def _pad(digests: Sequence[str], n: int) -> list[str | None]:
    out: list[str | None] = list(digests[:n])
    out.extend([None] * (n - len(out)))
    return out
