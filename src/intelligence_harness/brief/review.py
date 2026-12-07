"""``ih obligations review``: plain-language rows a person can edit before anything is checked (docs/06 §3).

Rows show the claim, its scope, its sources and "will check: yes / no (reason)". The same rows are written to
an editable JSON file. Applying the file edits obligations and their ledger claims as the named human, approves
the rows marked to check and rejects the rest, all in one transaction (ADR-029 §6).
"""

from __future__ import annotations

import json
from typing import Any

from intelligence_harness.control.controller import Controller, ControllerError
from intelligence_harness.ledger.records import Scope
from intelligence_harness.ledger.store import Ledger

from . import state
from . import text as tx

FORMAT = "obligation-review.v1"


def rows(ctrl: Controller, run_id: str) -> list[dict[str, Any]]:
    bound = state.bound_sources(ctrl.conn, run_id)
    out: list[dict[str, Any]] = []
    for n, o in enumerate(ctrl.pending_obligations(run_id), start=1):
        params = o["parameters"]
        claim_id = state.claim_for(ctrl.conn, o["obligation_id"])
        reason = params.get("not_checkable_reason")
        keys = [str(k) for k in params.get("source_ids") or []]
        out.append(
            {
                "n": n,
                "obligation_id": o["obligation_id"],
                "origin": "extracted from the draft"
                if claim_id
                else "proposed by a worker from source content (tainted)",
                "claim_id": claim_id,
                "claim_text": str(params.get("claim_text", "")),
                "claim_type": params.get("claim_type"),
                "claimed_scope": params.get("claimed_scope") or o["scope"],
                "source_ids": keys,
                "sources": [
                    f"{k}: {bound[k].title} ({bound[k].existence})" if k in bound else f"{k}: unknown" for k in keys
                ],
                "will_check": claim_id is not None and not reason and bool(keys),
                "reason": reason or ("" if keys else "the draft cites no source") if claim_id else "not from the draft",
            }
        )
    return out


def _scope_text(s: dict[str, Any]) -> str:
    parts = [f"{s.get('level')}: {s.get('subject')}"]
    for k in ("time_window", "population"):
        if s.get(k):
            parts.append(f"{k.replace('_', ' ')} {s[k]}")
    return ", ".join(parts)


def _line(value: Any) -> str:
    """One terminal line: no control characters (ANSI escapes, newlines), so tainted text cannot fake a row
    or a "will check" line on the approval screen (review minor 4)."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in str(value)).split())


def table(items: list[dict[str, Any]]) -> str:
    if not items:
        return "No obligations are waiting for review."
    lines = []
    for r in items:
        check = "yes" if r["will_check"] else f"no ({_line(r['reason']) or 'reason not given'})"
        lines += [
            f"[{r['n']}] {_line(r['claim_text'])}",
            f"    scope: {_line(_scope_text(r['claimed_scope']))}",
            f"    sources: {_line(', '.join(r['sources'])) or 'none'}",
            f"    will check: {check}",
            f"    origin: {r['origin']} · {r['obligation_id']}",
            "",
        ]
    return "\n".join(lines).rstrip()


def edit_file(run_id: str, items: list[dict[str, Any]]) -> str:
    editable = [
        {k: r[k] for k in ("obligation_id", "claim_text", "claimed_scope", "source_ids", "will_check", "reason")}
        for r in items
    ]
    return json.dumps({"format": FORMAT, "run_id": run_id, "rows": editable}, indent=2, ensure_ascii=False) + "\n"


def apply(
    ctrl: Controller,
    ledger: Ledger,
    run_id: str,
    doc: dict[str, Any],
    approver: str,
    *,
    draft: str | None = None,
) -> dict[str, list[str]]:
    """Apply an edited review file. Raises ControllerError, and changes nothing, on any invalid row.

    A row may cite only sources bound to the run. When ``draft`` is given, an edited claim text that is no
    longer in the draft is accepted (the person may reword it) but reported under ``warnings``: its brief entry
    will not be anchored to a draft sentence (review minor 13).
    """
    if doc.get("format") != FORMAT or doc.get("run_id") != run_id:
        raise ControllerError(f"not an {FORMAT} file for run {run_id}")
    pending = {o["obligation_id"]: o for o in ctrl.pending_obligations(run_id)}
    approve: list[str] = []
    reject: list[str] = []
    edited: list[str] = []
    warnings: list[str] = []
    bound = state.bound_sources(ctrl.conn, run_id)
    with ctrl._txn():
        for row in doc.get("rows") or []:
            oid = str(row.get("obligation_id"))
            if oid not in pending:
                raise ControllerError(f"{oid} is not pending in {run_id}")
            o = pending[oid]
            params = dict(o["parameters"])
            new_params = {
                **params,
                "claim_text": str(row.get("claim_text", params.get("claim_text", ""))).strip(),
                "claimed_scope": row.get("claimed_scope", o["scope"]),
                "source_ids": [str(k) for k in row.get("source_ids", params.get("source_ids") or [])],
            }
            scope = new_params["claimed_scope"]
            if not new_params["claim_text"]:
                raise ControllerError(f"{oid}: claim text cannot be empty")
            unknown = [k for k in new_params["source_ids"] if k not in bound]
            if unknown:
                raise ControllerError(f"{oid}: sources {unknown} are not bound to run {run_id}")
            changed_text = new_params["claim_text"] != str(params.get("claim_text", "")).strip()
            if draft is not None and changed_text and tx.verbatim_in(draft, new_params["claim_text"]) is None:
                warnings.append(f"{oid}: the edited claim text is not in the draft; its entry will not be anchored")
            if new_params != params:
                ctrl.edit_obligation(run_id, oid, approver, parameters=new_params, scope=scope)
                edited.append(oid)
                claim_id = state.claim_for(ctrl.conn, oid)
                if claim_id is not None:
                    s = Scope.from_json(scope)
                    ledger.revise_claim(
                        claim_id,
                        actor=f"human:{approver}",
                        reason="edited at obligation review",
                        text=new_params["claim_text"],
                        claimed_scope=s,
                        evidence_scope=s,
                    )
            (approve if row.get("will_check") else reject).append(oid)
        ctrl.approve_obligations(run_id, approve, approver, reject=reject)
    return {"approved": approve, "rejected": reject, "edited": edited, "warnings": warnings}
