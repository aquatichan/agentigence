"""``ih obligations review``, ``ih run status``, ``ih brief`` and ``ih pkg`` on a project made offline."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from intelligence_harness.brief.runtime import BriefRuntime
from intelligence_harness.cli.main import app
from intelligence_harness.core.paths import catalogue_dir

from . import scenario

runner = CliRunner()


def _awaiting(tmp_path: Path) -> str:
    with BriefRuntime(tmp_path, [scenario.mock()]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        assert rt.advance(run_id) == "AWAITING_OBLIGATION_APPROVAL"
    return run_id


def test_obligations_review_shows_and_applies_rows(tmp_path: Path) -> None:
    run_id = _awaiting(tmp_path)
    res = runner.invoke(app, ["obligations", "review", run_id, "--project", str(tmp_path)])
    assert res.exit_code == 0, res.output
    assert "[1] " + scenario.CLAIM_1 in res.output and "will check: yes" in res.output
    edit = tmp_path / f"review-{run_id}.json"
    doc = json.loads(edit.read_text())
    doc["rows"][2]["will_check"] = False
    edit.write_text(json.dumps(doc))
    res = runner.invoke(app, ["obligations", "review", run_id, "--project", str(tmp_path), "--apply", str(edit)])
    assert res.exit_code != 0 and "--approver" in res.output
    res = runner.invoke(
        app,
        ["obligations", "review", run_id, "--project", str(tmp_path), "--apply", str(edit), "--approver", "luck"],
    )
    assert res.exit_code == 0, res.output
    assert json.loads(res.output.split("\nContinue")[0])["rejected"] == [doc["rows"][2]["obligation_id"]]
    # finish offline, then read status and the brief through the CLI
    with BriefRuntime(tmp_path, [scenario.mock()]) as rt:
        assert rt.advance(run_id) == "COMPLETED"
    res = runner.invoke(app, ["run", "status", run_id, "--project", str(tmp_path)])
    assert res.exit_code == 0 and json.loads(res.output)["state"] == "COMPLETED"
    res = runner.invoke(app, ["brief", run_id, "--project", str(tmp_path), "--out", str(tmp_path / "b.md")])
    assert res.exit_code == 0, res.output
    assert "## Not checked" in (tmp_path / "b.md").read_text()


def test_pkg_commands() -> None:
    res = runner.invoke(app, ["pkg", "lock", "--check"])
    assert res.exit_code == 0, res.output
    res = runner.invoke(app, ["pkg", "validate", str(catalogue_dir() / "agentigence" / "support-reader")])
    assert res.exit_code == 0 and "schema-valid agentigence/support-reader@0.1.0" in res.output
    res = runner.invoke(app, ["pkg", "conform", str(catalogue_dir() / "agentigence" / "passage-locator")])
    assert res.exit_code == 0, res.output


def test_bundle_key_and_claim_commands(tmp_path: Path) -> None:
    """``ih key generate``, ``ih bundle export --sign``, ``ih bundle verify --trust`` and ``ih claim show``."""
    from intelligence_harness.brief import review

    project = tmp_path / "p"
    with BriefRuntime(project, [scenario.mock()]) as rt:
        run_id = rt.create(scenario.DRAFT.encode(), scenario.sources(), send_to=["provider:mock"], budget_usd=5)
        rt.advance(run_id)
        review.apply(
            rt.ctrl, rt.ledger, run_id, json.loads(review.edit_file(run_id, review.rows(rt.ctrl, run_id))), "t"
        )
        assert rt.advance(run_id) == "COMPLETED"
        claim = next(c for c in rt.ledger.snapshot(run_id).claims if c.text == scenario.CLAIM_1)
    key = tmp_path / "key.pem"
    res = runner.invoke(app, ["key", "generate", "--out", str(key)])
    assert res.exit_code == 0, res.output
    pub = res.output.split("public key: ")[1].strip()
    assert runner.invoke(app, ["key", "generate", "--out", str(key)]).exit_code == 2
    out = tmp_path / "bundle"
    res = runner.invoke(
        app, ["bundle", "export", run_id, "--out", str(out), "--project", str(project), "--sign", str(key)]
    )
    assert res.exit_code == 0 and "report included" in res.output and pub in res.output, res.output
    res = runner.invoke(app, ["bundle", "verify", str(out), "--trust", pub])
    assert res.exit_code == 0 and "verifies" in res.output, res.output
    (out / "NOTICE.md").write_text("changed")
    res = runner.invoke(app, ["bundle", "verify", str(out), "--trust", pub])
    assert res.exit_code == 6 and "FAIL: NOTICE.md does not match its digest" in res.output
    res = runner.invoke(app, ["bundle", "export", run_id, "--out", str(out), "--project", str(project)])
    assert res.exit_code == 3 and "already exists" in res.output
    res = runner.invoke(app, ["claim", "show", run_id, claim.claim_id, "--project", str(project)])
    assert res.exit_code == 0 and scenario.CLAIM_1 in res.output and "reproduction level: **R2**" in res.output
    assert runner.invoke(app, ["claim", "show", run_id, "claim_x", "--project", str(project)]).exit_code == 2
