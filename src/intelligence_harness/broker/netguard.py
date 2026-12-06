"""Direct network I/O from worker code is refused (I4, T-INV-4).

Workers run in the controller's process, one at a time (ADR-020). While a worker
executes, a process-wide flag is set, so threads and executors the worker starts
are covered too. An audit hook refuses socket connects and DNS lookups under that
flag unless the broker itself is dispatching.

Limits, stated plainly: this is a guard against mistakes and naive injected tool
code, not a sandbox. Code that uses ctypes, spawns a process, or deliberately
reaches into this module can get around it. While the broker dispatches, a thread
the worker left running could connect too. ADR-020 records these limits and the
trigger for moving to worker processes (executable third-party packages).
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

_EVENTS = frozenset(
    {
        "socket.connect",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "socket.getnameinfo",
    }
)
_lock = threading.Lock()
_state: dict[str, Any] = {"worker": None, "broker_depth": 0, "on_block": None, "installed": False}


class DirectNetworkRefused(PermissionError):
    """A worker tried to reach the network without the broker."""


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if event not in _EVENTS:
        return
    task_id = _state["worker"]
    if task_id is None or _state["broker_depth"] > 0:
        return
    cb: Callable[[str, str], None] | None = _state["on_block"]
    if cb is not None:
        cb(task_id, event)
    raise DirectNetworkRefused(f"task {task_id}: direct network access ({event}) is refused; use the broker")


def worker_active() -> bool:
    return _state["worker"] is not None


@contextmanager
def worker_context(task_id: str, on_block: Callable[[str, str], None] | None = None) -> Iterator[None]:
    with _lock:
        if not _state["installed"]:
            sys.addaudithook(_hook)  # cannot be removed; inert outside a worker context
            _state["installed"] = True
        if _state["worker"] is not None:
            raise RuntimeError("workers run one at a time in v0.1 (ADR-020)")
        _state["worker"], _state["on_block"] = task_id, on_block
    try:
        yield
    finally:
        with _lock:
            _state["worker"], _state["on_block"] = None, None


@contextmanager
def _broker_dispatch() -> Iterator[None]:
    with _lock:
        _state["broker_depth"] += 1
    try:
        yield
    finally:
        with _lock:
            _state["broker_depth"] -= 1
