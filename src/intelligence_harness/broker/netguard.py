"""Direct network I/O from worker code is refused (I4, T-INV-4).

Workers run in the controller's process in v0.1 (ADR-020). While a worker
executes, a context flag is set. An audit hook refuses socket connects and DNS
lookups under that flag unless the broker itself is dispatching. This is a
guard against mistakes and naive prompt-injected tool code, not a sandbox: code
that uses ctypes or spawns a process can get around an audit hook. ADR-020
records that limit and the trigger for moving to worker processes.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_IN_WORKER: ContextVar[str | None] = ContextVar("ih_in_worker", default=None)
_IN_BROKER: ContextVar[bool] = ContextVar("ih_in_broker", default=False)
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
_installed = False
_on_block: list[Callable[[str, str], None]] = []


class DirectNetworkRefused(PermissionError):
    """A worker tried to reach the network without the broker."""


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if event not in _EVENTS:
        return
    task_id = _IN_WORKER.get()
    if task_id is None or _IN_BROKER.get():
        return
    for cb in list(_on_block):
        cb(task_id, event)
    raise DirectNetworkRefused(f"task {task_id}: direct network access ({event}) is refused; use the broker")


def install() -> None:
    global _installed
    if not _installed:
        sys.addaudithook(_hook)  # cannot be removed; inert outside worker context
        _installed = True


@contextmanager
def worker_context(task_id: str, on_block: Callable[[str, str], None] | None = None) -> Iterator[None]:
    install()
    token = _IN_WORKER.set(task_id)
    if on_block is not None:
        _on_block.append(on_block)
    try:
        yield
    finally:
        if on_block is not None:
            _on_block.remove(on_block)
        _IN_WORKER.reset(token)


@contextmanager
def broker_dispatch() -> Iterator[None]:
    token = _IN_BROKER.set(True)
    try:
        yield
    finally:
        _IN_BROKER.reset(token)
