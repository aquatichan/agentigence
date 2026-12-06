from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from intelligence_harness.cli import doctor
from intelligence_harness.cli.main import app

runner = CliRunner()


def test_init_creates_project_and_is_idempotent(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert (tmp_path / ".ih" / "project.json").is_file()
    assert (tmp_path / ".ih" / "runs").is_dir()
    again = runner.invoke(app, ["init", str(tmp_path)])
    assert again.exit_code == 0
    assert "already initialised" in again.output


def test_doctor_passes_here_and_never_prints_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-test-SHOULD-NEVER-APPEAR-1234567890"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    result = runner.invoke(app, ["doctor", str(tmp_path), "--json"])
    assert result.exit_code == 0, result.output
    assert secret not in result.output
    checks = {c["name"]: c for c in json.loads(result.output)}
    assert checks["sqlite"]["status"] == "ok"
    assert "ANTHROPIC_API_KEY" in checks["providers"]["detail"]
    assert checks["lockfile"]["status"] == "warn"


def test_doctor_fails_on_unsupported_python() -> None:
    assert doctor.check_python((3, 11)).status == "fail"
    assert doctor.check_python((3, 13)).status == "ok"


def test_offline_flag_parsing() -> None:
    assert doctor.offline_requested({"IH_OFFLINE": "1"})
    assert not doctor.offline_requested({})


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0 and result.output.startswith("ih ")
