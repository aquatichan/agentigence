from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from ..ledger.support import OPEN, Env, new_env


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    yield new_env(tmp_path)
    while OPEN:
        OPEN.pop().close()
