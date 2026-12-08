"""Regenerate examples/bundles/claim-support-brief-scripted (H10-slim, ADR-030).

Runs the synthetic scenario from tests/e2e/scenario.py with the scripted model (no network, no credentials, no
spend), exports the run, signs the checkpoint with a key made for this one export and then thrown away, and checks
the result with ``verify_bundle``. Usage: ``.venv/bin/python tools/make_example_bundle.py``.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples" / "bundles" / "claim-support-brief-scripted"
sys.path.insert(0, str(ROOT))


def main() -> None:
    from intelligence_harness.brief import review
    from intelligence_harness.brief.runtime import BriefRuntime
    from intelligence_harness.export import signing
    from intelligence_harness.export.verify import verify_bundle
    from tests.e2e import scenario

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        key = work / "throwaway.pem"
        pub = signing.generate(key)
        with BriefRuntime(work / "project", [scenario.mock()]) as rt:
            run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
            rt.advance(run_id)
            rows = json.loads(review.edit_file(run_id, review.rows(rt.ctrl, run_id)))
            review.apply(rt.ctrl, rt.ledger, run_id, rows, "example")
            state = rt.advance(run_id)
            if state != "COMPLETED":
                raise SystemExit(f"scenario ended {state}")
            res = rt.export(run_id, work / "bundle", signing_key=key)
        verdict = verify_bundle(work / "bundle", trust=pub)
        if not verdict.ok:
            raise SystemExit("example bundle does not verify: " + "; ".join(verdict.problems))
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(work / "bundle", OUT)
    (OUT.parent / "claim-support-brief-scripted.pub").write_text(pub + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({res.files} files, {res.withheld} withheld), signed by {pub}")


if __name__ == "__main__":
    main()
