"""The brief: a ``brief-document.v1`` object and the markdown a person reads (ADR-029 §7, ADR-025 §5).

Deterministic. Each claim's text goes, verbatim and anchored, into the one section ``export.plan`` gives it. The
markdown adds labelled fields taken from ledger records: support status, R-level, scopes, the decisive passage in
context with its source version, the checks run, objections with their author and status, and resolution
proposals marked as not applied. Text a model wrote is always attributed and quoted, never the brief's own.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from intelligence_harness.gates.engine import PASSING, GateResult
from intelligence_harness.gates.export import LEGEND_TEXT, plan
from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot
from intelligence_harness.ledger.support import OPEN_OBJECTION, locator_check, numeric_check, semantic_review

from . import text as tx

HEADINGS = {
    "body": "Supported claims",
    "unresolved": "Unresolved",
    "not_checked": "Not checked",
    "stale": "Stale",
    "narrowed": "Narrowed",
    "withdrawn": "Withdrawn",
}
ORDER = ("body", "unresolved", "not_checked", "stale", "narrowed", "withdrawn")
OTHER_STATUS = {
    "capability_gap": "no package in this workflow checks this predicate",
    "proposed_pending_approval": "never reviewed",
    "rejected": "rejected at review",
    "open": "approved at review, but the workflow had already run its checks",
    "discharged": "approved at review, but not a draft claim",
    "unmet": "approved at review, but not a draft claim",
}


def header_sentences(evidence: GateResult, complete: bool) -> list[str]:
    if complete:
        return ["Complete for brokered inputs only."]
    out = ["PARTIAL, not complete."]
    if evidence.verdict not in PASSING:
        out.append(f"Unresolved gate: {evidence.gate_id} is {evidence.verdict}.")
    return out


def document(
    snap: LedgerSnapshot,
    evidence: GateResult,
    *,
    complete: bool,
    others: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The object ``export.v1`` checks. ``complete`` is false when anything upstream failed.

    ``others`` are obligations that are not claims of the draft (worker proposals, capability gaps). They are
    listed outside ``sections``, because export.v1 anchors every section sentence to a claim."""
    sections = plan(snap, evidence)
    complete = complete and evidence.verdict in PASSING
    out: list[dict[str, Any]] = [
        {"kind": "header", "sentences": [{"text": t, "factual": False} for t in header_sentences(evidence, complete)]},
        {"kind": "legend", "sentences": [{"text": LEGEND_TEXT, "factual": False}]},
    ]
    for kind in ORDER:
        claims = sorted((c for c in snap.claims if sections[c.claim_id] == kind), key=lambda c: c.claim_id)
        if not claims:
            continue
        sentences = []
        for c in claims:
            s: dict[str, Any] = {"text": c.text, "factual": True, "anchors": [c.ref]}
            disclosed = [o.objection_id for o in snap.objections_for(c.claim_id) if o.status == "unresolved_disclosed"]
            if disclosed:
                s["discloses"] = disclosed
            sentences.append(s)
        out.append({"kind": kind, "sentences": sentences})
    return {
        "format": "brief-document.v1",
        "run_id": snap.run_id,
        "ledger_digest": snap.digest,
        "completion": "complete" if complete else "partial",
        "sections": out,
        "obligations_not_from_draft": [dict(o) for o in others],
    }


def _scope(s: Any) -> str:
    j = s.to_json()
    parts = [f"{j['level']}: {j['subject']}"]
    if j.get("time_window"):
        parts.append(f"time {j['time_window']}")
    if j.get("population"):
        parts.append(f"population {j['population']}")
    return ", ".join(parts)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+!|~])")


def _plain(text: str) -> str:
    """Source or model text made inert for markdown: no control characters, no links, images or emphasis
    (review minor 4: a reviewer's ``![](https://…)`` must not render as a remote image)."""
    text = "".join(ch if ch.isprintable() or ch in " \t\n" else " " for ch in tx.neutralise(text))
    return _MD_SPECIAL.sub(r"\\\1", " ".join(text.split()))


def _quote(text: str, limit: int = 400) -> str:
    text = _plain(text)
    return text if len(text) <= limit else text[:limit] + " …"


def _tail(text: str, limit: int) -> str:
    text = _plain(text)
    return text if len(text) <= limit else "… " + text[-limit:]


def markdown(
    doc: Mapping[str, Any],
    snap: LedgerSnapshot,
    evidence: GateResult,
    allow: Mapping[str, str],
    read: Callable[[str], bytes],
    proposals: Sequence[Mapping[str, Any]] = (),
    not_checked_reasons: Mapping[str, str] | None = None,
) -> str:
    claims = {c.ref: c for c in snap.claims}
    lines = ["# Claim-support brief", ""]
    for section in doc["sections"]:
        if section["kind"] == "header":
            lines += [" ".join(s["text"] for s in section["sentences"]), ""]
        elif section["kind"] == "legend":
            lines += [f"*{section['sentences'][0]['text']}*", ""]
    lines += [f"Run `{snap.run_id}` · ledger `{snap.digest}` · evidence gate {evidence.verdict}", ""]
    for section in doc["sections"]:
        kind = section["kind"]
        if kind not in HEADINGS:
            continue
        lines += [f"## {HEADINGS[kind]}", ""]
        for s in section["sentences"]:
            claim = claims[s["anchors"][0]]
            lines += _claim_block(claim, snap, evidence, allow, read, proposals, (not_checked_reasons or {}))
    others = doc.get("obligations_not_from_draft") or []
    if others:
        lines += ["## Not checked: obligations that are not claims of the draft", ""]
        lines.append("*Proposed by a model from source content (tainted), not by the draft. None was checked.*")
        lines.append("")
        for o in others:
            state = OTHER_STATUS.get(str(o["status"]), str(o["status"]))
            why = f"; {_quote(str(o['reason']))}" if o.get("reason") else ""
            head = f"- `{o['obligation_id']}` ({_quote(str(o['predicate']), 80)}, {state}{why})"
            lines.append(f"{head}: “{_quote(str(o['text']))}”")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _claim_block(
    claim: ClaimRecord,
    snap: LedgerSnapshot,
    evidence: GateResult,
    allow: Mapping[str, str],
    read: Callable[[str], bytes],
    proposals: Sequence[Mapping[str, Any]],
    reasons: Mapping[str, str],
) -> list[str]:
    out = [f"### {claim.text}", ""]
    out.append(f"- Claim `{claim.ref}` · type {claim.claim_type}")
    out.append(f"- Support status: **{claim.support_status}** · reproduction level: **{claim.reproduction_level}**")
    verdict = evidence.claim_verdict(claim.ref)
    if verdict is not None:
        out.append(f"- Evidence gate for this claim: {verdict}")
    out.append(f"- Claimed scope: {_scope(claim.claimed_scope)}")
    if claim.support_locators():
        out.append(f"- Evidence scope: {_scope(claim.evidence_scope)}")
    if claim.claim_id in reasons:
        out.append(f"- Why not checked: {reasons[claim.claim_id]}")
    for loc in claim.support_locators()[:2]:
        src = snap.sources.get(loc.source_id)
        if src is None or loc.kind != "byte_range":
            continue
        before, span, after = tx.context(read(loc.content_digest), tx.Span(int(loc.start), int(loc.end)), 200)
        version = f"edition {src.edition}" if src.edition else "no edition stated"
        out.append(
            f"- Decisive passage, {src.title} ({version}; `{src.content_digest[:19]}…`,"
            f" bytes {loc.start} to {loc.end}):"
        )
        out.append(f"  > {_tail(before, 160)} **{_quote(span)}** {_quote(after, 160)}")
    checks = []
    for loc in claim.support_locators():
        rec = locator_check(snap, loc, allow)
        checks.append(f"locator {rec.verdict if rec else 'not run'}")
    num = numeric_check(snap, claim, allow)
    if num is not None:
        checks.append(f"number/unit/edition {num.verdict}")
    review = semantic_review(snap, claim)
    if review is not None:
        entry = next((p for p in review.per_claim if p.get("claim_id") in (claim.claim_id, claim.ref)), {})
        who = (review.independence.get("reviewer") or {}).get("returned") or "unknown model"
        checks.append(f"semantic reader ({who}, second reader) {entry.get('support_status', review.verdict)}")
        if entry.get("reason"):
            out.append(f"- Reader's reason (model text): “{_quote(str(entry['reason']))}”")
    if checks:
        out.append("- Checks run: " + "; ".join(checks))
    objections = sorted(snap.objections_for(claim.claim_id), key=lambda o: (o.status != "open", o.objection_id))
    shown = [o for o in objections if o.status in OPEN_OBJECTION]  # every open one (T-REP-3, review M4)
    closed = [o for o in objections if o.status not in OPEN_OBJECTION]
    shown += closed[:3]
    if len(closed) > 3:
        out.append(f"- {len(closed) - 3} more closed objection(s) are in the ledger")
    for o in shown:
        out.append(f"- Objection `{o.objection_id}` ({o.kind}, by {o.raised_by}, {o.status}): “{_quote(o.statement)}”")
        for p in proposals:
            if p.get("objection_id") == o.objection_id:
                text = f" → “{_quote(str(p['replacement_text']))}”" if p.get("replacement_text") else ""
                out.append(f"  - Proposed resolution, not applied: {p.get('action')}{text}")
    out.append("")
    return out
