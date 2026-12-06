"""Test-wide network guard.

Every test runs with outbound connections blocked unless it is marked ``live``
and IH_LIVE=1 is set. CI additionally runs the suite inside a network namespace
with no interfaces, so this guard is a second line, not the only one.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from typing import Any

import pytest


class NetworkBlocked(RuntimeError):
    pass


def _blocked(*_args: Any, **_kwargs: Any) -> None:
    raise NetworkBlocked("network access attempted during an offline test")


def _is_local(address: Any) -> bool:
    if isinstance(address, str | bytes):  # AF_UNIX path
        return True
    if isinstance(address, tuple) and address:
        host = address[0]
        return host in {"127.0.0.1", "::1", "localhost"}
    return False


@pytest.fixture(autouse=True)
def _no_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if request.node.get_closest_marker("live") and os.environ.get("IH_LIVE") == "1":
        yield
        return
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if _is_local(address):
            return real_connect(self, address)
        _blocked()

    def guarded_connect_ex(self: socket.socket, address: Any) -> Any:
        if _is_local(address):
            return real_connect_ex(self, address)
        _blocked()

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket, "getaddrinfo", _blocked)
    yield


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("IH_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="live test: set IH_LIVE=1 to run (spend capped at $1)")
    for item in items:
        if item.get_closest_marker("live"):
            item.add_marker(skip)
