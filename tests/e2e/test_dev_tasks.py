"""The H08 development tasks are well-formed: their source lists build and the synthetic ones say so."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from intelligence_harness.brief import sourcelist

DEV = Path(__file__).resolve().parents[2] / "evals" / "dev"
TASKS = ["commute-synthetic", "clinic-synthetic", "rfc8259"]


@pytest.mark.parametrize("task", TASKS)
def test_dev_task_builds(task: str) -> None:
    d = DEV / task
    entries = sourcelist.parse(sourcelist.build(json.loads((d / "sources.json").read_text()), d))
    draft = (d / "draft.md").read_text()
    assert (d / "EXPECTED.md").is_file()
    for e in entries:
        assert f"[{e.key}]" in draft  # every source is cited by the draft
        if e.data is not None:
            assert b"SYNTHETIC DOCUMENT FOR TESTING" in e.data
            assert "(synthetic)" in e.title
