"""Wiring for one project: controller, ledger, binder, broker, worker host and gates for the brief (ADR-029).

Used by ``ih run`` and by the end-to-end tests, so both drive the same code.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from intelligence_harness.broker.broker import Broker
from intelligence_harness.catalogue import Catalogue
from intelligence_harness.control.compile import CompiledNode
from intelligence_harness.control.controller import Controller
from intelligence_harness.control.runner import run_local
from intelligence_harness.core.canonical import sha256_bytes
from intelligence_harness.ledger.store import Ledger
from intelligence_harness.providers.base import Receiver
from intelligence_harness.providers.pricing import PriceTable
from intelligence_harness.providers.routing import Routing, load_routing

from .binder import BriefBinder
from .gates import BriefGates
from .worker import BriefWorker

WORKFLOW = ("agentigence/claim-support-brief", "0.1.0")
USES = {"model_call": 2, "read_source": 100, "public_search": 20}  # a call plus its one repair; one fetch per source


class BriefRuntime:
    def __init__(
        self,
        project_dir: Path,
        receivers: Iterable[Receiver],
        *,
        catalogue: Catalogue | None = None,
        routing: Routing | None = None,
        prices: PriceTable | None = None,
    ) -> None:
        self.catalogue = catalogue or Catalogue()
        self.receivers = {r.name: r for r in receivers}
        self.ctrl = Controller(project_dir, concurrency=1, catalogue=self.catalogue, grant_templates=self._grants)
        self.ledger = Ledger(self.ctrl)
        self.binder = BriefBinder(self.ledger)
        self.ctrl.result_binder = self.binder
        self.ctrl.gate_evaluator = BriefGates(self.binder)
        self.broker = Broker(self.ctrl, self.receivers.values())
        self.routing = routing or load_routing()
        self.worker = BriefWorker(self.ledger, self.catalogue, routing=self.routing, prices=prices)

    def close(self) -> None:
        self.ctrl.close()

    def __enter__(self) -> BriefRuntime:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _grants(self, node: CompiledNode) -> list[dict[str, Any]]:
        """Grant templates from the node's package manifest, capped by the node's budget (docs/12 §3)."""
        if node.kind not in ("obligation", "deterministic"):
            return []
        pkg = self.catalogue.verified(node.package_id, node.package_digest)
        out: list[dict[str, Any]] = []
        for g in pkg.grants():
            receiver = self.receivers.get(str(g["audience"]))
            if receiver is None:
                continue  # no such receiver in this runtime: calls to it are refused for want of a grant
            out.append(
                {
                    "audience": receiver.name,
                    "effect": g["effect"],
                    "destinations": [receiver.destination],
                    "cost_cap_usd_micros": node.budget_usd_micros,
                    "uses": USES.get(str(g["effect"]), 1),
                }
            )
        return out

    def destinations(self, sources: bytes) -> list[str]:
        """Where this run would send data: the routed model providers, and the public web if a source is a URL."""
        from . import sourcelist

        out = {self.receivers[r].destination for r in ("anthropic.messages",) if r in self.receivers}
        if any(e.url for e in sourcelist.parse(sources)) and "http.fetch" in self.receivers:
            out.add(self.receivers["http.fetch"].destination)
        return sorted(out)

    def create(
        self,
        draft: bytes,
        sources: bytes,
        *,
        send_to: Iterable[str],
        budget_usd: float | None = None,
        mode: str = "fresh_live",
    ) -> str:
        wf = self.catalogue.workflow_bytes(*WORKFLOW)
        allowed = sorted(set(send_to))
        run_id = self.ctrl.create_run(
            wf,
            self.catalogue.lock_bytes,
            {"draft": draft, "sources": sources},
            budget_usd=budget_usd,
            mode=mode,  # type: ignore[arg-type]
            input_destinations={"draft": allowed, "sources": allowed},
        )
        self.ctrl.start(run_id)
        return run_id

    def advance(self, run_id: str) -> str:
        return run_local(self.ctrl, run_id, self.worker, broker=self.broker, holder="ih-run")

    def never_export(self, run_id: str) -> set[str]:
        """Digests of the source-list entries marked ``never_export``, and of the ledger sources bound to them."""
        from . import sourcelist, state

        digest = state.run_input(self.ctrl.conn, run_id, "sources")
        if digest is None:
            return set()
        entries = [e for e in sourcelist.parse(self.ctrl.artifacts.read(digest)) if e.retention == "never_export"]
        out = {sha256_bytes(e.data) for e in entries if e.data is not None}
        bound = state.bound_sources(self.ctrl.conn, run_id)
        ids = {i for e in entries if e.key in bound for i in (bound[e.key].source_id, bound[e.key].text_source_id) if i}
        conn = self.ctrl.conn
        for sid in sorted(ids):
            row = conn.execute("SELECT content_digest FROM sources WHERE source_id = ?", (sid,)).fetchone()
            if row is not None:
                out.add(str(row["content_digest"]))
        # A source registered but never bound (refused at binding, or the run stopped first) is found by its
        # identifier (review M5).
        names = {e.identifier for e in entries}
        for row in conn.execute("SELECT identifier, content_digest FROM sources WHERE run_id = ?", (run_id,)):
            if row["identifier"] in names:
                out.add(str(row["content_digest"]))
        if any(e.url for e in entries):
            # A fetch whose bytes never became a source record names no identifier we can read (request bodies
            # are not stored). Fail closed: every fetched response that is not a known other source is withheld.
            others = {
                str(r["content_digest"])
                for r in conn.execute("SELECT identifier, content_digest FROM sources WHERE run_id = ?", (run_id,))
                if r["identifier"] not in names
            }
            for r in conn.execute(
                "SELECT a.response_artifact FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
                " JOIN grants g ON g.grant_id = a.grant_id WHERE t.run_id = ? AND g.effect != 'model_call'"
                " AND a.response_artifact IS NOT NULL",
                (run_id,),
            ):
                if r["response_artifact"] not in others:
                    out.add(str(r["response_artifact"]))
        return out

    def export(self, run_id: str, out: Path, *, include_sources: bool = False, signing_key: Path | None = None) -> Any:
        """``ih bundle export`` for a brief run (ADR-030)."""
        from intelligence_harness.export.bundle import export_bundle

        from .prompting import PREAMBLE

        def report(rid: str) -> tuple[dict[str, Any] | None, str | None]:
            return self.binder.document(rid), self.binder.markdown(rid)

        return export_bundle(
            self.ctrl,
            self.ledger,
            run_id,
            out,
            report=report,
            never_export=self.never_export(run_id),
            include_sources=include_sources,
            extra_files={"prompts/preamble.txt": PREAMBLE.encode("utf-8")},
            signing_key=signing_key,
        )

    def summary(self, run_id: str) -> Mapping[str, Any]:
        snap = self.ledger.snapshot(run_id)
        spent = self.ctrl.conn.execute(
            "SELECT COALESCE(SUM(a.settled_usd_micros),0) AS s FROM attempts a JOIN tasks t ON t.task_id = a.task_id"
            " WHERE t.run_id = ?",
            (run_id,),
        ).fetchone()["s"]
        return {
            "run_id": run_id,
            "state": self.ctrl.run_state(run_id),
            "claims": len(snap.claims),
            "spent_usd": int(spent) / 1e6,
        }
