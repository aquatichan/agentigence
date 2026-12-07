"""The brief's worker host (ADR-029 §1, §3, §5).

One ``BriefWorker`` serves every node of ``claim-support-brief``. It loads the task's package by its pinned
digest, builds the role's packet from the ledger snapshot (read only), calls the routed model through the
broker port, validates the reply against the package's contract (one repair attempt), locates quotes in pinned
bytes, and returns a result envelope. It never writes the ledger: the binder does, at commit.

Deterministic steps that need the ledger (checks, rendering, the anchor check) run in the binder; their worker
step only returns an empty candidate.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from intelligence_harness.catalogue import Catalogue, Package
from intelligence_harness.control.envelope import ProposedObligation, TaskEnvelope
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot
from intelligence_harness.providers.pricing import PriceTable, load_prices
from intelligence_harness.providers.routing import Routing, load_routing
from intelligence_harness.store.artifacts import ArtifactReader

from . import models, packets, prompting, sourcelist, state
from . import text as tx

if TYPE_CHECKING:
    from intelligence_harness.broker.broker import EffectPort
    from intelligence_harness.ledger.store import Ledger

MAX_TOKENS = {
    "intake_analyst": 4000,
    "investigator": 1200,
    "evidence_auditor": 800,
    "counterexample_reviewer": 1500,
    "adjudicator": 2000,
}
MAX_CLAIMS = 40
SCOPE_LEVELS = ("global", "domain", "local", "hyperlocal")
OBJECTION_KINDS = ("counterexample", "scope_inflation", "arithmetic", "method", "missing_evidence", "other")


class _Failed(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _scope(raw: Any, fallback: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
    """A valid scope from a model's (or human's) partial one. Returns the scope and whether anything was filled."""
    raw = raw if isinstance(raw, dict) else {}
    filled = False
    level = raw.get("level")
    if level not in SCOPE_LEVELS:
        level = (fallback or {}).get("level", "domain")
        filled = True
    subject = raw.get("subject")
    if not isinstance(subject, str) or not subject.strip():
        subject = (fallback or {}).get("subject") or "unspecified"
        filled = True
    out: dict[str, Any] = {"level": level, "subject": subject.strip()}
    for key in ("time_window", "population"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    return out, filled


class BriefWorker:
    def __init__(
        self,
        ledger: Ledger,
        catalogue: Catalogue,
        *,
        routing: Routing | None = None,
        prices: PriceTable | None = None,
    ) -> None:
        self.ledger = ledger
        self.catalogue = catalogue
        self.routing = routing or load_routing()
        self.prices = prices or load_prices()

    # ------------------------------------------------------------------ entry

    def execute(self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None) -> dict[str, Any]:
        if env.kind == "join":
            return _envelope(env, "candidate", {})
        package = self.catalogue.verified(env.package_id, env.package_digest)
        handlers: dict[str, Callable[[TaskEnvelope, ArtifactReader, EffectPort | None, Package], dict[str, Any]]] = {
            "agentigence/source-check": self._snapshot,
            "agentigence/intake-analyst": self._intake,
            "agentigence/passage-locator": self._locate,
            "agentigence/support-reader": self._read,
            "agentigence/counterexample-reviewer": self._counter,
            "agentigence/adjudicator": self._adjudicate,
        }
        handler = handlers.get(env.package_id)
        if handler is None:  # locator-unit-check, report-writer, anchor-check: done by the binder at commit
            return _envelope(env, "candidate", {"deterministic": env.package_id})
        try:
            return handler(env, artifacts, effects, package)
        except _Failed as exc:
            return _envelope(env, "failure", {"reason": exc.reason}, notes=exc.reason[:500])

    # ------------------------------------------------------------------ helpers

    def _input(self, env: TaskEnvelope, artifacts: ArtifactReader, name: str) -> bytes:
        for ref in env.inputs:
            if ref.name == f"input:{name}":
                return artifacts.read(ref.digest)
        raise _Failed(f"input {name} is missing from the envelope")

    def _claim(self, env: TaskEnvelope, snap: LedgerSnapshot) -> ClaimRecord:
        if env.obligation is None:
            raise _Failed("this node needs an obligation")
        claim_id = state.claim_for(self.ledger.conn, str(env.obligation["obligation_id"]))
        if claim_id is None:
            raise _Failed("the obligation was not extracted from the draft; it has no claim (ADR-029 §6)")
        return snap.claim(claim_id)

    def _ask(
        self,
        env: TaskEnvelope,
        effects: EffectPort | None,
        package: Package,
        predicate: str,
        task: dict[str, Any],
    ) -> tuple[dict[str, Any], list[str], str | None]:
        """One model call plus at most one repair. Returns the reply object, attempt ids, the reported model.

        Before anything is sent, the first call and the largest possible repair are priced with the adapter's own
        rule; if both do not fit the task's allowance, nothing is sent (review M1)."""
        from intelligence_harness.broker.broker import Refused

        if effects is None:
            raise _Failed("no broker: model calls need an effect port")
        role = str(env.role_id)
        full = self._full_task(env, package, predicate, task)
        system = prompting.system_prompt(package.prompt)
        first_cost, repair_cost = self._costs(role, system, full)
        cap = int(env.max_cost_usd_micros)
        if first_cost + repair_cost > cap:
            raise _Failed(
                f"the packet does not fit the task budget: a call and its repair reserve"
                f" {first_cost + repair_cost} micro-USD, the task has {cap}"
            )
        schema = full["result_schema"]
        attempts: list[str] = []
        try:
            reply = models.call(
                effects,
                self.routing,
                role,
                system=system,
                user=prompting.user_message(full),
                max_tokens=MAX_TOKENS.get(role, 1000),
                max_cost_usd_micros=cap - repair_cost,
            )
            attempts.append(reply.attempt_id)
            obj, errors = prompting.check_reply(reply.text, schema) if reply.status == 200 else (None, ["HTTP error"])
            if obj is None and reply.status == 200:
                reply = models.call(
                    effects,
                    self.routing,
                    role,
                    system=system,
                    user=prompting.repair_message(full, reply.text, errors),
                    max_tokens=MAX_TOKENS.get(role, 1000),
                    max_cost_usd_micros=cap - reply.cost_usd_micros,
                )
                attempts.append(reply.attempt_id)
                obj, errors = prompting.check_reply(reply.text, schema)
        except (Refused, models.ModelUnavailable) as exc:
            raise _Failed(f"model call refused: {exc}") from None
        if obj is None:
            raise _Failed("reply invalid after one repair: " + "; ".join(errors)[:300])
        if obj.get("kind") == "failure":
            raise _Failed("model returned failure: " + str(obj.get("reason", ""))[:300])
        return obj, attempts, reply.model_returned

    def _full_task(self, env: TaskEnvelope, package: Package, predicate: str, task: dict[str, Any]) -> dict[str, Any]:
        schema = package.contract(predicate)["result_schema"]
        return {**task, "role_id": str(env.role_id), "predicate": predicate, "result_schema": schema}

    def _costs(self, role: str, system: str, full: dict[str, Any]) -> tuple[int, int]:
        """Reservations for the first call and for the largest repair it can lead to."""
        route = self.routing.resolve(role)
        if models.RECEIVERS.get(route.provider) is None:
            raise _Failed(f"the brief has no request builder for provider {route.provider} (ADR-029 §1)")
        max_tokens = MAX_TOKENS.get(role, 1000)
        first = models.anthropic_request(route, system, prompting.user_message(full), max_tokens)
        repair = models.anthropic_request(route, system, prompting.worst_repair(full), max_tokens)
        return models.exposure(self.prices, first), models.exposure(self.prices, repair)

    def _fit(
        self,
        env: TaskEnvelope,
        package: Package,
        predicate: str,
        build: Callable[[int], dict[str, Any]],
    ) -> dict[str, Any]:
        """The task with the most source bytes whose call and worst repair still fit the allowance. ``build(n)``
        makes the task with at most ``n`` bytes of source text. Returns ``build(0)`` if nothing fits."""
        role = str(env.role_id)
        system = prompting.system_prompt(package.prompt)
        cap = int(env.max_cost_usd_micros)

        def fits(n: int) -> bool:
            first, repair = self._costs(role, system, self._full_task(env, package, predicate, build(n)))
            return first + repair <= cap

        if fits(packets.MAX_PACKET_BYTES):
            return build(packets.MAX_PACKET_BYTES)
        lo, hi = 0, packets.MAX_PACKET_BYTES
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(mid):
                lo = mid
            else:
                hi = mid - 1
        return build(lo)

    # ------------------------------------------------------------------ snapshot_sources

    def _snapshot(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, _p: Package
    ) -> dict[str, Any]:
        from intelligence_harness.broker.broker import EffectRequest, Refused

        try:
            entries = sourcelist.parse(self._input(env, artifacts, "sources"))
        except sourcelist.SourceListError as exc:
            raise _Failed(f"source list: {exc}") from None
        fetched: dict[str, dict[str, Any]] = {}
        for e in entries:
            if e.url is None:
                continue
            if effects is None:
                fetched[e.key] = {"attempt_id": None, "error": "no broker: URLs cannot be fetched"}
                continue
            try:
                res = effects.call(
                    EffectRequest(
                        receiver="http.fetch",
                        effect="read_source",
                        request=json.dumps({"url": e.url}).encode("utf-8"),
                        max_cost_usd_micros=0,
                    )
                )
                fetched[e.key] = {"attempt_id": res.attempt_id, "status": res.status}
            except Refused as exc:
                fetched[e.key] = {"attempt_id": None, "error": f"refused: {exc}"[:300]}
        return _envelope(env, "candidate", {"fetched": fetched})

    # ------------------------------------------------------------------ extract_claims

    def _intake(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, pkg: Package
    ) -> dict[str, Any]:
        draft = self._input(env, artifacts, "draft").decode("utf-8", "replace")
        bound = state.bound_sources(self.ledger.conn, env.run_id)  # written by snapshot_sources, a dependency
        keys = set(bound)
        task = {
            "objective": "List every material claim in the draft (claim-support-brief).",
            "draft": tx.wrap(draft),
            "sources": [{"source_id": b.key, "title": b.title, "edition": b.edition} for b in bound.values()],
        }
        obj, attempts, model = self._ask(env, effects, pkg, "extract_material_claims", task)
        accepted: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in obj.get("claims") or []:
            text = str(item.get("claim_text", "")).strip()
            span = tx.verbatim_in(draft, text)
            norm = tx.normalise_ws(text)
            if span is None:
                dropped.append({"claim_text": text[:300], "reason": "not verbatim in the draft"})
                continue
            if norm in seen:
                dropped.append({"claim_text": text[:300], "reason": "duplicate"})
                continue
            if len(accepted) >= MAX_CLAIMS:
                dropped.append({"claim_text": text[:300], "reason": f"over the cap of {MAX_CLAIMS} claims"})
                continue
            seen.add(norm)
            scope, filled = _scope(item.get("claimed_scope"))
            cited = [str(k) for k in item.get("cited_source_ids") or [] if str(k) in keys]
            reason = item.get("not_checkable_reason")
            accepted.append(
                {
                    "claim_text": draft[span[0] : span[1]],
                    "draft_span": [span[0], span[1]],
                    "claim_type": item.get("claim_type", "observation"),
                    "claimed_scope": scope,
                    "scope_filled_by_host": filled,
                    "cited_source_ids": cited,
                    "not_checkable_reason": str(reason)[:300] if reason else None,
                }
            )
        proposals = [
            ProposedObligation(
                predicate="passage_supports_claim",
                parameters={
                    "claim_text": c["claim_text"],
                    "claimed_scope": c["claimed_scope"],
                    "source_ids": c["cited_source_ids"],
                    "claim_type": c["claim_type"],
                    "draft_span": c["draft_span"],
                    "not_checkable_reason": c["not_checkable_reason"],
                },
                scope=c["claimed_scope"],
            ).model_dump(mode="json")
            for c in accepted
        ]
        result = {
            "claims": accepted,
            "dropped": dropped,
            "questions": [str(q)[:500] for q in obj.get("questions") or []][:10],
            "attempts": attempts,
            "model": model,
        }
        return _envelope(env, "candidate", result, proposed_obligations=proposals)

    # ------------------------------------------------------------------ locate_passages

    def _locate(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, pkg: Package
    ) -> dict[str, Any]:
        snap = self.ledger.snapshot(env.run_id)
        claim = self._claim(env, snap)
        params = dict((env.obligation or {}).get("parameters") or {})
        keys = [str(k) for k in params.get("source_ids") or []]
        bound = state.bound_sources(self.ledger.conn, env.run_id)
        base = {"claim_ref": claim.ref, "source_ids": keys}
        if not keys:
            return _envelope(env, "missing_input", {**base, "reason": "the draft cites no source for this claim"})
        _all, missing = packets.source_texts(keys, bound, snap, artifacts.read, 0)
        if len(missing) == len(keys):
            notes = {k: (bound[k].note if k in bound else "not in the source list") for k in keys}
            return _envelope(
                env, "missing_input", {**base, "reason": "no cited source could be read", "sources": notes}
            )

        def build(limit: int) -> dict[str, Any]:
            texts, gone = packets.source_texts(keys, bound, snap, artifacts.read, limit)
            return {
                "objective": "Locate the decisive passage for this claim in its cited sources.",
                "claim": packets.claim_view(claim),
                "authorized_sources": texts,
                "unavailable_sources": gone,
            }

        task = self._fit(env, pkg, "passage_supports_claim", build)
        texts = task["authorized_sources"]
        if all(t["text"] == tx.wrap("") for t in texts):
            return _envelope(
                env, "missing_input", {**base, "reason": "no source text fits this task's budget", "sources": {}}
            )
        obj, attempts, model = self._ask(env, effects, pkg, "passage_supports_claim", task)
        kind = str(obj["kind"])
        locators, quotes = self._locate_quotes(
            obj.get("quotes") or [], [t["source_id"] for t in texts], bound, snap, artifacts
        )
        scope, filled = _scope(obj.get("evidence_scope"), claim.claimed_scope.to_json())
        note = None
        if kind in ("candidate", "contrary_evidence") and not locators:
            note = "no quote could be found in the authorized sources (locator does not match source bytes)"
            kind = "abstain"
        cut = [str(t["source_id"]) for t in texts if t.get("truncated")]
        if cut and kind not in ("candidate", "contrary_evidence"):
            note = (note + "; " if note else "") + (
                f"only the start of {', '.join(cut)} fit this task's budget,"
                " so the passage may be in the part not shown"
            )
        result = {
            **base,
            "quotes": quotes,
            "evidence_scope": scope,
            "evidence_scope_filled_by_host": filled,
            "scope_note": obj.get("scope_note"),
            "reason": str(obj.get("reason") or "")[:600],
            "host_note": note,
            "attempts": attempts,
            "model": model,
        }
        props = _proposals(obj.get("proposed_obligations"))
        return _envelope(env, kind, result, locators=locators, proposed_obligations=props)

    def _locate_quotes(
        self,
        raw: list[Any],
        allowed: list[str],
        bound: Mapping[str, state.BoundSource],
        snap: LedgerSnapshot,
        artifacts: ArtifactReader,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        locators: list[dict[str, Any]] = []
        quotes: list[dict[str, Any]] = []
        for q in raw[:5]:
            if not isinstance(q, dict):
                continue
            key, quote = str(q.get("source_id", "")), str(q.get("quote", ""))
            entry: dict[str, Any] = {"source_id": key, "quote": quote[:1000], "located": False}
            b = bound.get(key)
            src = snap.sources.get(b.text_source_id) if b and b.text_source_id else None
            if key not in allowed or src is None:
                entry["why"] = "source not authorized for this task"
                quotes.append(entry)
                continue
            data = artifacts.read(src.content_digest)
            try:
                span = tx.find_quote(data, quote)
            except tx.AmbiguousQuote:
                entry["why"] = "quote occurs more than once in the pinned bytes; quote more of the passage"
                quotes.append(entry)
                continue
            if span is None:
                entry["why"] = "quote not found in the pinned bytes"
                quotes.append(entry)
                continue
            loc = {
                "source_id": src.source_id,
                "content_digest": src.content_digest,
                "kind": "byte_range",
                "start": span.start,
                "end": span.end,
                "quote_digest": sha256_bytes(data[span.start : span.end]),
            }
            entry.update(located=True, locator=loc)
            locators.append(loc)
            quotes.append(entry)
        return locators, quotes

    # ------------------------------------------------------------------ semantic_support

    def _read(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, pkg: Package
    ) -> dict[str, Any]:
        snap = self.ledger.snapshot(env.run_id)
        claim = self._claim(env, snap)
        bound = state.bound_sources(self.ledger.conn, env.run_id)
        key_of = {b.text_source_id: k for k, b in bound.items() if b.text_source_id}
        packet = packets.reader_packet(claim, snap, artifacts.read, self.ledger.allow, key_of)
        base = {"claim_ref": claim.ref, "packet_digest": packets.digest(packet)}
        if not packet["passages"]:
            return _envelope(env, "abstain", {**base, "reason": "no located passage to read"})
        obj, attempts, model = self._ask(env, effects, pkg, "passage_supports_claim", packet)
        result = {
            **base,
            "packet": packet,
            "support_status": obj.get("support_status"),
            "scope_relation": obj.get("scope_relation"),
            "reason": str(obj.get("reason") or "")[:600],
            "attempts": attempts,
            "model": model,
        }
        return _envelope(env, str(obj["kind"]), result)

    # ------------------------------------------------------------------ counterexamples

    def _counter(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, pkg: Package
    ) -> dict[str, Any]:
        snap = self.ledger.snapshot(env.run_id)
        claim = self._claim(env, snap)
        bound = state.bound_sources(self.ledger.conn, env.run_id)
        key_of = {b.text_source_id: k for k, b in bound.items() if b.text_source_id}
        passages = [p for loc in claim.support_locators() if (p := packets.passage(loc, snap, artifacts.read, key_of))]
        others = [tx.wrap(c.text) for c in snap.claims if c.claim_id != claim.claim_id][:60]
        keys = sorted(bound)

        def build(limit: int) -> dict[str, Any]:
            texts, _gone = packets.source_texts(keys, bound, snap, artifacts.read, limit)
            return {
                "objective": "Find the strongest specific reason this claim could be wrong or overstated.",
                "claim": packets.claim_view(claim),
                "passages": passages,
                "granted_sources": texts,
                "other_claims_for_context": others,
            }

        task = self._fit(env, pkg, "find_counterexample", build)
        obj, attempts, model = self._ask(env, effects, pkg, "find_counterexample", task)
        kept: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        for o in (obj.get("objections") or [])[:3]:
            kind = o.get("kind") if o.get("kind") in OBJECTION_KINDS else "other"
            statement = str(o.get("statement") or "").strip()[:600]
            quote = o.get("quote") if isinstance(o.get("quote"), dict) else None
            locs, quotes = self._locate_quotes([quote] if quote else [], keys, bound, snap, artifacts)
            if not statement:
                dropped.append({"why": "empty statement"})
            elif tx.normalise_ws(statement).lower() == tx.normalise_ws(claim.text).lower():
                dropped.append({"statement": statement, "why": "restates the claim"})
            elif not locs and kind != "missing_evidence":
                dropped.append({"statement": statement, "why": "objection without a locatable quote", "quotes": quotes})
            else:
                kept.append(
                    {
                        "kind": kind,
                        "statement": statement,
                        "locators": locs,
                        "quotes": quotes,
                        # The reviewer has no search grant, so a missing_evidence objection rests on the granted
                        # sources alone; any "search" the model reports is not recorded (review minor 7).
                        "basis": "granted sources only" if kind == "missing_evidence" and not locs else "quote",
                    }
                )
        result = {
            "claim_ref": claim.ref,
            "objections": kept,
            "dropped": dropped,
            "attempts": attempts,
            "model": model,
        }
        return _envelope(env, "candidate", result)

    # ------------------------------------------------------------------ propose_resolutions

    def _adjudicate(
        self, env: TaskEnvelope, artifacts: ArtifactReader, effects: EffectPort | None, pkg: Package
    ) -> dict[str, Any]:
        snap = self.ledger.snapshot(env.run_id)
        bound = state.bound_sources(self.ledger.conn, env.run_id)
        key_of = {b.text_source_id: k for k, b in bound.items() if b.text_source_id}
        open_objections = [o for o in snap.objections if o.status == "open"]
        if not open_objections:
            return _envelope(env, "candidate", {"proposals": [], "reason": "no open objections"})
        by_id = {c.claim_id: c for c in snap.claims}
        items = []
        for o in sorted(open_objections, key=lambda o: o.objection_id)[:30]:
            claims = [by_id[c] for c in o.claim_ids if c in by_id]
            items.append(
                {
                    "objection_id": o.objection_id,
                    "kind": o.kind,
                    "raised_by": o.raised_by,
                    "statement": tx.wrap(o.statement),
                    "evidence": [p for loc in o.evidence if (p := packets.passage(loc, snap, artifacts.read, key_of))],
                    "claims": [{**packets.claim_view(c), "support_status": c.support_status} for c in claims],
                    "claim_evidence": [
                        p
                        for c in claims
                        for loc in c.support_locators()
                        if (p := packets.passage(loc, snap, artifacts.read, key_of))
                    ],
                }
            )

        def build(limit: int) -> dict[str, Any]:
            chosen, used = [], 0
            for item in items:  # whole objections only, in id order, while they fit
                size = len(json.dumps(item, ensure_ascii=False).encode("utf-8"))
                if used + size > limit:
                    break
                chosen.append(item)
                used += size
            out: dict[str, Any] = {
                "objective": "Propose one resolution per open objection. Nothing you propose is applied.",
                "objections": chosen,
            }
            if len(chosen) < len(items):
                out["omitted"] = f"{len(items) - len(chosen)} more open objection(s) did not fit this task's budget"
            return out

        task = self._fit(env, pkg, "propose_resolution", build)
        if not task["objections"]:
            return _envelope(env, "candidate", {"proposals": [], "reason": "no open objection fits the budget"})
        obj, attempts, model = self._ask(env, effects, pkg, "propose_resolution", task)
        known = {i["objection_id"] for i in task["objections"]}
        kept, dropped = [], []
        for p in obj.get("proposals") or []:
            oid = str(p.get("objection_id", ""))
            if oid not in known:
                dropped.append({"objection_id": oid[:80], "why": "names no open objection"})
                continue
            entry = {k: p.get(k) for k in ("objection_id", "action", "replacement_text", "replacement_scope", "reason")}
            if p.get("action") == "reject_with_evidence":
                quote = p.get("quote") if isinstance(p.get("quote"), dict) else None
                locs, quotes = self._locate_quotes([quote] if quote else [], sorted(bound), bound, snap, artifacts)
                if not locs:
                    dropped.append({"objection_id": oid, "why": "reject_with_evidence without a locatable quote"})
                    continue
                entry["locators"] = locs
                entry["quotes"] = quotes
            kept.append(entry)
        return _envelope(
            env, "candidate", {"proposals": kept, "dropped": dropped, "attempts": attempts, "model": model}
        )


def _proposals(raw: Any) -> list[dict[str, Any]]:
    """A model's proposed child obligations, passed on only if they parse; the controller queues them (I10)."""
    out: list[dict[str, Any]] = []
    for p in raw if isinstance(raw, list) else []:
        try:
            out.append(ProposedObligation.model_validate(p).model_dump(mode="json"))
        except ValueError:
            continue
    return out[:5]


def _envelope(
    env: TaskEnvelope,
    kind: str,
    result: dict[str, Any],
    *,
    locators: list[dict[str, Any]] | None = None,
    proposed_obligations: list[dict[str, Any]] | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "task_id": env.task_id,
        "lease_token": env.lease_token,
        "kind": kind,
        "result": result,
        "locators": locators or [],
        "proposed_obligations": proposed_obligations or [],
    }
    if notes:
        out["notes"] = notes
    return out
