"""Conformance for the brief's deterministic checker packages (review M7, ADR-029 §9).

Each package keeps ``fixtures/deterministic.json``: at least ten cases, each with an ``input`` and the ``expect``ed
outcome. The runner feeds every case to the same functions the ledger and gates call, and compares. No model
and no network take part, so these fixtures run in ``ih pkg conform`` and in CI.

- ``locator-unit-check``: the locator byte check, the number and edition check, the scope order, and the source's
  existence, combined in the order ``ledger.support`` uses.
- ``anchor-check``: export.v1 over a brief document. The baseline document is rendered from a small fixed
  snapshot; each case applies one change to it.
- ``source-check``: the source list rules and the existence rule for a retrieval attempt.
"""

from __future__ import annotations

import base64
import copy
import json
from collections.abc import Callable
from typing import Any

from intelligence_harness.catalogue import Package
from intelligence_harness.checks import existence, numeric
from intelligence_harness.checks import locator as locator_check
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.gates.engine import evaluate_brief, load_policy
from intelligence_harness.gates.export import evaluate_export
from intelligence_harness.ledger import scope as scope_order
from intelligence_harness.ledger.records import ClaimRecord, LedgerSnapshot, Locator, Scope

from . import render, sourcelist

FIXTURES = "fixtures/deterministic.json"
MIN_CASES = 10


def cases(pkg: Package) -> list[dict[str, Any]]:
    path = pkg.root / FIXTURES
    if not path.is_file():
        return []
    return list(json.loads(path.read_text(encoding="utf-8")).get("cases") or [])


# ---------------------------------------------------------------------- locator-unit-check


def _locator_case(inp: dict[str, Any]) -> dict[str, Any]:
    data = str(inp["source_text"]).encode("utf-8")
    quote = str(inp["quote"]).encode("utf-8")
    loc = Locator(
        source_id="S",
        content_digest=sha256_bytes(data),
        kind="byte_range",
        start=int(inp["start"]),
        end=int(inp["end"]),
        quote_digest=sha256_bytes(quote),
    )
    rec = locator_check.check(data, loc)
    loc_verdict = rec.verdict  # the span resolved (PASS), or did not (FAIL, ERROR); then the quote must match it
    if rec.verdict == "PASS" and rec.span_digest != loc.quote_digest:
        loc_verdict = "FAIL"
    span = data[int(inp["start"]) : int(inp["end"])].decode("utf-8", "replace") if loc_verdict == "PASS" else ""
    nums = numeric.check_numbers(str(inp["claim_text"]), [span] if span else [])
    edition = numeric.check_edition(inp.get("requested_edition"), inp.get("source_edition"))
    num_verdict = "FAIL" if "FAIL" in (nums.verdict, edition.verdict) else nums.verdict
    order = scope_order.compare(Scope(**inp["claimed_scope"]), Scope(**inp["evidence_scope"])).value
    # ledger.support's order: existence, then locator, then numbers; only then may a reader count
    if inp.get("existence", "verified") != "verified":
        status = "not_checked"
    elif loc_verdict != "PASS" or num_verdict == "FAIL":
        status = "unsupported"
    else:
        status = "checks_pass"
    return {"locator": loc_verdict, "numeric": num_verdict, "scope": order, "status": status}


# ---------------------------------------------------------------------- anchor-check

_CLAIMS = (
    ("claim_A", "The rate was 34 percent in 2023."),
    ("claim_B", "Bus use fell to 21 percent."),
)


def _baseline() -> tuple[LedgerSnapshot, Any, dict[str, Any]]:
    s = Scope(level="local", subject="commuting")
    claims = tuple(
        ClaimRecord(
            claim_id=cid,
            revision=1,
            run_id="run_FIXTURE",
            text=text,
            claim_type="observation",
            claimed_scope=s,
            evidence_scope=s,
            evidence=(),
            depends_on=(),
        )
        for cid, text in _CLAIMS
    )
    snap = LedgerSnapshot(run_id="run_FIXTURE", claims=claims, sources={}, reviews=(), objections=())
    evidence = evaluate_brief("evidence_gate", load_policy("brief.v1"), snap, {})
    return snap, evidence, render.document(snap, evidence, complete=False)


def _sentences(doc: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for sec in doc["sections"] if sec["kind"] not in ("header", "legend") for s in sec["sentences"]]


def _drop_claim(d: dict[str, Any]) -> None:
    for sec in d["sections"]:
        if sec["kind"] not in ("header", "legend") and sec["sentences"]:
            sec["sentences"].pop()
            return


def _unanchored(d: dict[str, Any]) -> None:
    d["sections"][-1]["sentences"].append({"text": "All claims hold.", "factual": True, "anchors": []})


def _move_to_body(d: dict[str, Any]) -> None:
    d["sections"].append({"kind": "body", "sentences": [copy.deepcopy(_sentences(d)[0])]})


def _header(d: dict[str, Any]) -> None:
    d["sections"][0]["sentences"][0] = {"text": "Complete and verified.", "factual": False}


MUTATIONS: dict[str, Callable[[dict[str, Any]], None]] = {
    "none": lambda d: None,
    "paraphrase": lambda d: _sentences(d)[0].update(text=_sentences(d)[0]["text"].replace("34", "thirty-four")),
    "drop_claim": _drop_claim,
    "two_anchors": lambda d: _sentences(d)[0]["anchors"].append(_sentences(d)[1]["anchors"][0]),
    "no_anchor": lambda d: _sentences(d)[0].update(anchors=[]),
    "unanchored_sentence": _unanchored,
    "move_to_body": _move_to_body,
    "header_tamper": _header,
    "unknown_section": lambda d: d["sections"].append({"kind": "appendix", "sentences": []}),
    "wrong_run": lambda d: d.update(run_id="run_OTHER"),
    "old_ledger": lambda d: d.update(ledger_digest="sha256:" + "0" * 64),
}


def _anchor_case(inp: dict[str, Any]) -> dict[str, Any]:
    snap, evidence, doc = _baseline()
    doc = copy.deepcopy(doc)
    MUTATIONS[str(inp["mutation"])](doc)
    result = evaluate_export("export_gate", load_policy("export.v1"), snap, doc, evidence)
    return {"verdict": result.verdict}


# ---------------------------------------------------------------------- source-check


def _source_case(inp: dict[str, Any]) -> dict[str, Any]:
    if "attempt" in inp:
        state, _digest, _why = existence.from_attempt(inp["attempt"])
        return {"existence": state}
    entries = []
    for e in inp["sources"]:
        e = dict(e)
        if "text" in e:
            text = str(e.pop("text")).encode("utf-8")
            e["file"] = {"name": "f.txt", "media_type": "text/plain", "content_b64": base64.b64encode(text).decode()}
        entries.append(e)
    try:
        sourcelist.parse(json.dumps({"format": sourcelist.FORMAT, "sources": entries}).encode())
    except sourcelist.SourceListError:
        return {"source_list": "refused"}
    return {"source_list": "accepted"}


RUNNERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "agentigence/locator-unit-check": _locator_case,
    "agentigence/anchor-check": _anchor_case,
    "agentigence/source-check": _source_case,
}


def run(pkg: Package) -> tuple[list[dict[str, Any]], list[str]]:
    """Rows (one per case) and problems. A deterministic checker with no runner or too few cases fails."""
    runner = RUNNERS.get(pkg.id)
    if runner is None:
        return [], [] if pkg.type != "checker" else [f"{pkg.id}: no deterministic conformance runner"]
    found = cases(pkg)
    problems = [] if len(found) >= MIN_CASES else [f"{len(found)} deterministic fixtures; at least {MIN_CASES}"]
    kinds = {str(c.get("case")) for c in found}
    problems += [f"no {k} case" for k in ("positive", "negative") if k not in kinds]
    rows = []
    for c in found:
        try:
            got = runner(c["input"])
        except Exception as exc:  # a fixture the checker cannot run is a failed case, not a crash
            got = {"error": f"{type(exc).__name__}: {exc}"}
        ok = all(got.get(k) == v for k, v in c["expect"].items())
        rows.append({"case": c["id"], "kind": c.get("case"), "ok": ok, "got": got, "expect": c["expect"]})
        if not ok:
            problems.append(f"{c['id']}: expected {c['expect']}, got {got}")
    return rows, problems
