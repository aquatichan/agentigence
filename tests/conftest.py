"""Test-wide network guard.

A ``sys.addaudithook`` hook refuses every socket connect, sendto/sendmsg and
DNS lookup unless the current test is marked ``live`` and IH_LIVE=1 is set.
Audit hooks see the C-level socket calls, so raw ``_socket`` use, subclasses
and asyncio are all covered. Loopback is blocked too: in some environments the
HTTPS proxy listens on 127.0.0.1, so loopback is a path to the internet.
AF_UNIX sockets are allowed. Proxy variables are cleared for the session.

Child processes are not covered by the hook. On Linux, CI runs the whole suite
inside a network namespace with no route out; on macOS the hook is the only
guard (documented in CONTRIBUTING.md).
"""

from __future__ import annotations

import os
import socket
import sys
from collections.abc import Iterator
from typing import Any

import pytest

_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
_BLOCKED_EVENTS = {
    "socket.connect",
    "socket.sendto",
    "socket.sendmsg",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.getnameinfo",
}


class NetworkBlocked(RuntimeError):
    pass


_state = {"allow": False}


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if _state["allow"] or event not in _BLOCKED_EVENTS:
        return
    if event in {"socket.connect", "socket.sendto", "socket.sendmsg"} and args:
        sock = args[0]
        if getattr(sock, "family", None) == getattr(socket, "AF_UNIX", object()):
            return
    raise NetworkBlocked(f"network access attempted during an offline test ({event})")


sys.addaudithook(_hook)  # cannot be removed; toggled through _state


@pytest.fixture(scope="session", autouse=True)
def _clear_proxy_env() -> Iterator[None]:
    saved = {k: os.environ.pop(k) for k in _PROXY_VARS if k in os.environ}
    yield
    os.environ.update(saved)


@pytest.fixture(autouse=True)
def _no_network(request: pytest.FixtureRequest) -> Iterator[None]:
    live = bool(request.node.get_closest_marker("live")) and os.environ.get("IH_LIVE") == "1"
    _state["allow"] = live
    try:
        yield
    finally:
        _state["allow"] = False


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("IH_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="live test: set IH_LIVE=1 to run (spend capped at $1)")
    for item in items:
        if item.get_closest_marker("live"):
            item.add_marker(skip)


@pytest.fixture
def worker_guard_only() -> Iterator[None]:
    """Let the product's own worker network guard (broker/netguard.py) be the one that fires.

    The suite-wide hook runs first and would mask it. Tests using this fixture only ever
    target ``localhost``, so even a failing product guard cannot leave the machine.
    """
    _state["allow"] = True
    try:
        yield
    finally:
        _state["allow"] = False
