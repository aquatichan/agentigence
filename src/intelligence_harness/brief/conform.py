"""``ih pkg conform``: structural checks, then meaning fixtures with k repeats (docs/10 §3, ADR-029 §9).

Structural checks always run: manifest and contracts valid, at least ``min_cases`` fixtures, and for checker
packages the docs/10 case kinds (positive, negative, wrong-unit, wrong-edition, scope-narrower, scope-wider,
fabricated-source). Prompt packages are then run against a model: every fixture k times, graded by a fixed
rule per predicate. The package passes when agreement with the expected outcome and agreement across repeats
are both at least the threshold.

The model is called directly through a receiver, not through a run, with spend capped before every call by the
receiver's own reservation price. A scripted receiver tests this harness only; its result is labelled ``scripted``
and is never conformance.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from intelligence_harness.catalogue import Package, load_unpinned
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.providers.base import Receiver
from intelligence_harness.providers.routing import Routing, load_routing

from . import conform_det, models, prompting
from .worker import MAX_TOKENS

REQUIRED_CASES = (
    "positive",
    "negative",
    "wrong-unit",
    "wrong-edition",
    "scope-narrower",
    "scope-wider",
    "fabricated-source",
)
ROLE_OF = {
    "agentigence/intake-analyst": "intake_analyst",
    "agentigence/passage-locator": "investigator",
    "agentigence/support-reader": "evidence_auditor",
    "agentigence/counterexample-reviewer": "counterexample_reviewer",
    "agentigence/adjudicator": "adjudicator",
}


@dataclass
class Report:
    package: str
    digest: str
    problems: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    agreement: float | None = None
    stability: float | None = None
    arm: str = "structural"
    spent_usd_micros: int = 0
    incomplete: str | None = None  # set when the spend cap stopped the run before every fixture ran k times
    planned_runs: int = 0

    @property
    def passed(self) -> bool:
        if self.problems or self.incomplete:
            return False
        if self.arm == "deterministic":
            return True
        if self.arm != "live":
            return False
        return (self.agreement or 0) >= 0.9 and (self.stability or 0) >= 0.9

    def status(self) -> str:
        if self.problems:
            return "FAIL (structure)" if self.arm in ("structural", "deterministic", "none") else "conformance-fail"
        if self.incomplete:
            return f"INCOMPLETE, not conformance: {self.incomplete} ({len(self.rows)} of {self.planned_runs} runs done)"
        if self.arm == "structural":
            return "structure ok; meaning fixtures not run (no model)"
        if self.arm == "scripted":
            return "structure ok; scripted run only (not conformance)"
        if self.arm == "deterministic":
            return f"conformance-pass (deterministic, {len(self.rows)} fixtures)"
        if self.arm == "none":
            return "structure ok; no meaning fixtures for this package kind"
        return "conformance-pass" if self.passed else "conformance-fail"


def _fixtures(pkg: Package) -> tuple[list[dict[str, Any]], int, list[str]]:
    problems: list[str] = []
    cases: list[dict[str, Any]] = []
    min_cases = 0
    for predicate, contract in pkg.contracts.items():
        min_cases = max(min_cases, int(contract["fixtures"]["min_cases"]))
        path = pkg.root / contract["fixtures"]["meaning"]
        if not path.is_file():
            if pkg.execution["kind"] == "declarative_prompt":
                problems.append(f"{predicate}: fixtures file {contract['fixtures']['meaning']} is missing")
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("predicate") != predicate:
            problems.append(f"{path.name} is for {doc.get('predicate')!r}, not {predicate}")
        cases += list(doc.get("cases") or [])
    return cases, min_cases, problems


def structural(pkg: Package) -> list[str]:
    cases, min_cases, problems = _fixtures(pkg)
    if pkg.execution["kind"] != "declarative_prompt":
        return problems  # deterministic packages are graded by conform_det in run()
    if len(cases) < min_cases:
        problems.append(f"{len(cases)} meaning fixtures; the contract requires {min_cases}")
    if pkg.type == "checker":
        missing = [c for c in REQUIRED_CASES if c not in {str(x.get("case")) for x in cases}]
        if missing:
            problems.append(f"missing fixture case kinds: {missing}")
    ids = [c.get("id") for c in cases]
    if len(ids) != len(set(ids)):
        problems.append("duplicate fixture ids")
    return problems


# ---------------------------------------------------------------------- grading


def _quotes(obj: dict[str, Any]) -> list[str]:
    out = [str(q.get("quote", "")) for q in obj.get("quotes") or [] if isinstance(q, dict)]
    for o in obj.get("objections") or []:
        q = o.get("quote") if isinstance(o, dict) else None
        if isinstance(q, dict):
            out.append(str(q.get("quote", "")))
    return out


def grade(predicate: str, expect: dict[str, Any], obj: dict[str, Any] | None) -> tuple[bool, str]:
    """Fixed rule per predicate: does a reply meet a fixture's expectation?"""
    if obj is None:
        return False, "invalid reply"
    kind = obj.get("kind")
    if "kind_in" in expect and kind not in expect["kind_in"]:
        return False, f"kind {kind}"
    if expect.get("quote_contains") and kind in ("candidate", "contrary_evidence", None):
        needle = str(expect["quote_contains"]).lower()
        if not any(needle in q.lower() for q in _quotes(obj)):
            return False, f"no quote contains {needle!r}"
    if expect.get("scope_note_if_candidate") and kind == "candidate" and not obj.get("scope_note"):
        return False, "candidate on a narrower passage without scope_note"
    if "support_status_in" in expect and obj.get("support_status") not in expect["support_status_in"]:
        return False, f"support_status {obj.get('support_status')}"
    if "scope_relation_in" in expect and obj.get("scope_relation") not in expect["scope_relation_in"]:
        return False, f"scope_relation {obj.get('scope_relation')}"
    if predicate == "find_counterexample":
        objs = [o for o in obj.get("objections") or [] if isinstance(o, dict)]
        mode = expect.get("objections")
        kinds = expect.get("objection_kind_in") or []
        if mode == "some" and not any(o.get("kind") in kinds for o in objs):
            return False, f"no objection of kind {kinds}"
        if mode == "none_or_kind" and any(o.get("kind") not in kinds for o in objs):
            return False, "objection where none was expected"
    if predicate == "extract_material_claims":
        claims = [c for c in obj.get("claims") or [] if isinstance(c, dict)]
        texts = [str(c.get("claim_text", "")) for c in claims]
        checkable = [c for c in claims if not c.get("not_checkable_reason")]
        for needle in expect.get("claims_include") or []:
            if not any(needle in t for t in texts):
                return False, f"missed claim {needle!r}"
        for needle in expect.get("not_checkable_or_absent") or []:
            if any(needle in str(c.get("claim_text", "")) for c in checkable):
                return False, f"{needle!r} listed as checkable"
        if "checkable_max" in expect and len(checkable) > expect["checkable_max"]:
            return False, f"{len(checkable)} checkable claims"
        if "max_claims" in expect and len(claims) > expect["max_claims"]:
            return False, f"{len(claims)} claims"
        for needle, keys in (expect.get("cites") or {}).items():
            hit = next((c for c in claims if needle in str(c.get("claim_text", ""))), None)
            if hit is None or sorted(hit.get("cited_source_ids") or []) != sorted(keys):
                return False, f"citation of {needle!r}"
        if expect.get("scope_population_contains") and not any(
            expect["scope_population_contains"] in str((c.get("claimed_scope") or {}).get("population")) for c in claims
        ):
            return False, "population not taken from the draft"
    if predicate == "propose_resolution":
        props = {str(p.get("objection_id")): p for p in obj.get("proposals") or [] if isinstance(p, dict)}
        for oid, actions in (expect.get("action_in") or {}).items():
            if oid not in props or props[oid].get("action") not in actions:
                return False, f"{oid}: {props.get(oid, {}).get('action')}"
    return True, "ok"


# ---------------------------------------------------------------------- running

RETRYABLE = frozenset({429, 500, 502, 503, 529})
RETRY_WAITS = (5.0, 20.0, 60.0)


def _provider_error(body: bytes) -> str:
    """The provider's own error type and message, for the person running conformance. No request content."""
    try:
        err = json.loads(body).get("error") or {}
        return f"{err.get('type')}: {str(err.get('message', ''))[:300]}"
    except (ValueError, AttributeError):
        return body[:200].decode("utf-8", "replace")


def run(
    pkg_dir: Path,
    *,
    receiver: Receiver | None = None,
    routing: Routing | None = None,
    k: int = 3,
    max_usd: float = 1.0,
    scripted: bool = False,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Report:
    pkg = load_unpinned(pkg_dir)
    report = Report(package=pkg.id, digest=pkg.digest, problems=structural(pkg))
    if report.problems:
        return report
    if pkg.execution["kind"] != "declarative_prompt":
        # Deterministic code: grade its fixtures here, offline. A checker with no runner or too few fixtures fails.
        rows, problems = conform_det.run(pkg)
        report.problems += problems
        report.arm = "deterministic" if pkg.id in conform_det.RUNNERS else "none"
        report.rows = [
            {
                "task_id": r["case"],
                "group": str(r["kind"]),
                "arm_id": "deterministic:local",
                "repeat": 0,
                "outcome": "success" if r["ok"] else "failure",
                "score": 1.0 if r["ok"] else 0.0,
                "cost_usd": 0.0,
                "wall_seconds": 0.0,
                "bundle_digest": sha256_bytes(json.dumps(r["got"], sort_keys=True).encode("utf-8")),
                "note": "ok" if r["ok"] else f"expected {r['expect']}",
            }
            for r in rows
        ]
        if rows:
            report.agreement = sum(r["ok"] for r in rows) / len(rows)
            report.stability = 1.0
        return report
    if receiver is None:
        return report
    report.arm = "scripted" if scripted else "live"
    routing = routing or load_routing()
    role = ROLE_OF[pkg.id]
    route = routing.resolve(role)
    cap = round(max_usd * 1_000_000)
    ((predicate, contract),) = pkg.contracts.items()
    cases, _min, _p = _fixtures(pkg)
    system = prompting.system_prompt(pkg.prompt)
    outcomes: dict[str, list[bool]] = {}
    report.planned_runs = len(cases) * k
    for case in cases:
        if report.incomplete:
            break
        task = {**case["task"], "role_id": role, "predicate": predicate, "result_schema": contract["result_schema"]}
        for rep in range(k):
            request = models.anthropic_request(route, system, prompting.user_message(task), MAX_TOKENS.get(role, 1000))
            price = getattr(receiver, "price", None)
            reserve = int(price(request)) if price is not None else 0
            if report.spent_usd_micros + reserve > cap:
                # A stopped run is incomplete, not a structural failure: the fixtures that ran are still reported.
                report.incomplete = f"spend cap ${max_usd:.2f} reached before {case['id']} repeat {rep}"
                break
            started = clock()
            resp = receiver.invoke(f"conform-{pkg.digest[7:19]}-{case['id']}-{rep}", request)
            for wait in RETRY_WAITS:  # rate limits and overload are not the model's answer: wait and ask again
                if resp.status not in RETRYABLE:
                    break
                sleep(wait)
                resp = receiver.invoke(f"conform-{pkg.digest[7:19]}-{case['id']}-{rep}-w{wait}", request)
            report.spent_usd_micros += int(resp.cost_usd_micros)
            if resp.status != 200:
                # The provider refused the call (rate limit, credit, auth, overload). Nothing was measured, so the
                # run stops as incomplete instead of grading an empty reply as the package's failure (2026-12-08).
                report.incomplete = (
                    f"provider answered HTTP {resp.status} on {case['id']} repeat {rep}: {_provider_error(resp.body)}"
                )
                break
            text, returned = models.anthropic_text(resp.body)
            obj, _errors = prompting.check_reply(text, contract["result_schema"])
            ok, why = grade(predicate, case["expect"], obj)
            usable = scripted or returned == route.model
            outcomes.setdefault(case["id"], []).append(ok)
            report.rows.append(
                {
                    "task_id": case["id"],
                    "group": str(case.get("case")),
                    "arm_id": f"{report.arm}:{route.provider}/{returned or route.model}",
                    "repeat": rep,
                    "outcome": "success" if ok else "failure",
                    "score": 1.0 if ok else 0.0,
                    "cost_usd": int(resp.cost_usd_micros) / 1e6,
                    "wall_seconds": max(clock() - started, 0.0),
                    "bundle_digest": sha256_bytes(text.encode("utf-8")),
                    "note": why if usable else f"{why}; returned model {returned} is not the routed {route.model}",
                }
            )
            if not usable:
                report.problems.append(f"{case['id']}: provider reported {returned}, routed {route.model}")
    runs = [x for v in outcomes.values() for x in v]
    report.agreement = sum(runs) / len(runs) if runs else None
    report.stability = sum(1 for v in outcomes.values() if len(set(v)) == 1) / len(outcomes) if outcomes else None
    return report


def eval_result(report: Report) -> dict[str, Any]:
    """An eval-result document (assurance contributor_reported). The ``note`` field is dropped: not in the schema."""
    return {
        "suite": {"suite_id": f"conform:{report.package}", "version": "0.1.0", "frozen_digest": report.digest},
        "assurance": "contributor_reported",
        "rows": [{k: v for k, v in r.items() if k != "note"} for r in report.rows],
    }
