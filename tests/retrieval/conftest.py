from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.broker.support import OPEN as BROKER_OPEN
from tests.ledger.support import OPEN


@pytest.fixture(autouse=True)
def _close_controllers() -> Iterator[None]:
    yield
    for pool in (OPEN, BROKER_OPEN):
        while pool:
            pool.pop().close()


@pytest.fixture(autouse=True)
def _keys(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.node.get_closest_marker("live"):
        return  # live tests use the operator's real keys
    for name in ("TAVILY_API_KEY", "BRAVE_SEARCH_API_KEY", "OPENALEX_API_KEY", "IH_CROSSREF_MAILTO"):
        monkeypatch.delenv(name, raising=False)
