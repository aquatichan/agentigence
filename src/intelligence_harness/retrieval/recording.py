"""Record and replay retrieval responses (ADR-028 §5).

Every search response is kept, so that an experiment run can be replayed exactly. A :class:`Recording` is a
directory with content-addressed bodies (``bodies/<hex>``) and an append-only ``index.jsonl``. Each index line
holds the receiver, the request as a canonical JSON object (the query and every parameter), the request digest,
the time it was recorded, the HTTP status, the body digest, the usage the receiver reported and the fee charged.
API keys are never in a request object (receivers read them from the environment), so they never reach the index.

:class:`RecordingReceiver` wraps a live first-party receiver and records each response it returns.
:class:`ReplayReceiver` answers from a recording under the same receiver name and destination, at zero cost. For
each request digest it serves the recorded responses in the order they were recorded; a request with no recorded
response left is :class:`NotSent`, so a replay never reaches the network.
"""

from __future__ import annotations

import json
import os
import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from intelligence_harness.core.canonical import canonical_json, digest, sha256_bytes
from intelligence_harness.providers._common import request_object
from intelligence_harness.providers.base import NO_DEDUP, FirstPartyReceiver, NotSent, ReceiverDedup, Response
from intelligence_harness.store.events import utc_now

INDEX = "index.jsonl"


class RecordingError(RuntimeError):
    """The recording is damaged: a body is missing or does not match its digest."""


@dataclass(frozen=True)
class Entry:
    receiver: str
    request_digest: str
    request: dict[str, Any]
    recorded_at: str
    status: int
    body_digest: str
    usage: dict[str, Any]
    cost_usd_micros: int
    request_id: str | None = None

    def to_json(self) -> dict[str, Any]:
        return dict(self.__dict__)


def request_digest(request: bytes) -> str:
    """Digest of the request as a canonical JSON object, so key order and spacing do not matter."""
    return digest(request_object(request))


class Recording:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()

    @property
    def index_path(self) -> Path:
        return self.root / INDEX

    def _body_path(self, body_digest: str) -> Path:
        return self.root / "bodies" / body_digest.removeprefix("sha256:")

    def add(self, receiver: str, request: bytes, response: Response, *, recorded_at: str | None = None) -> Entry:
        obj = request_object(request)
        body_digest = sha256_bytes(response.body)
        entry = Entry(
            receiver=receiver,
            request_digest=digest(obj),
            request=obj,
            recorded_at=recorded_at or utc_now(),
            status=response.status,
            body_digest=body_digest,
            usage=dict(response.usage),
            cost_usd_micros=response.cost_usd_micros,
            request_id=response.request_id,
        )
        with self._lock:
            path = self._body_path(body_digest)
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(response.body)
                os.replace(tmp, path)
            with self.index_path.open("a", encoding="utf-8") as fh:
                fh.write(canonical_json(entry.to_json()).decode() + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        return entry

    def entries(self) -> Iterator[Entry]:
        if not self.index_path.exists():
            return
        with self.index_path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield Entry(**json.loads(line))

    def body(self, entry: Entry) -> bytes:
        path = self._body_path(entry.body_digest)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise RecordingError(f"recorded body {entry.body_digest} is missing") from None
        if sha256_bytes(data) != entry.body_digest:
            raise RecordingError(f"recorded body {entry.body_digest} does not match its digest")
        return data


class RecordingReceiver(FirstPartyReceiver):
    """A live receiver whose every response is recorded before it is returned to the broker."""

    def __init__(self, inner: Any, recording: Recording) -> None:
        if not isinstance(inner, FirstPartyReceiver):
            raise TypeError("only first-party receivers can be recorded")
        self.inner: Any = inner
        inner = self.inner
        self.recording = recording
        self.name: str = inner.name
        self.destination: str = inner.destination
        self.dedup: ReceiverDedup = inner.dedup

    def price(self, request: bytes) -> int:
        return int(self.inner.price(request))

    def invoke(self, effect_id: str, request: bytes) -> Response:
        response: Response = self.inner.invoke(effect_id, request)
        entry = self.recording.add(self.name, request, response)
        return Response(
            status=response.status,
            body=response.body,
            cost_usd_micros=response.cost_usd_micros,
            request_id=response.request_id,
            usage={**response.usage, "recorded_at": entry.recorded_at},
            model=response.model,
        )


class ReplayReceiver(FirstPartyReceiver):
    """Serves recorded responses for one receiver name. Costs nothing and never sends."""

    dedup: ReceiverDedup = NO_DEDUP

    def __init__(self, recording: Recording, name: str, destination: str) -> None:
        self.recording = recording
        self.name = name
        self.destination = destination
        self._queues: dict[str, list[Entry]] = defaultdict(list)
        for e in recording.entries():
            if e.receiver == name:
                self._queues[e.request_digest].append(e)
        self._lock = threading.Lock()

    @classmethod
    def like(cls, receiver: Any, recording: Recording) -> ReplayReceiver:
        """A replay with the same name and destination as ``receiver``, so the same grants apply."""
        return cls(recording, receiver.name, receiver.destination)

    def price(self, request: bytes) -> int:
        return 0

    def invoke(self, effect_id: str, request: bytes) -> Response:
        try:
            key = request_digest(request)
        except ValueError:
            raise NotSent("request refused before send: malformed") from None
        with self._lock:
            queue = self._queues.get(key)
            if not queue:
                raise NotSent(f"{self.name}: no recorded response left for this request")
            entry = queue.pop(0)
        return Response(
            status=entry.status,
            body=self.recording.body(entry),
            cost_usd_micros=0,
            request_id=entry.request_id,
            usage={**entry.usage, "recorded_at": entry.recorded_at, "replayed": True},
            model=None,
        )


def recorded(make: Callable[[], Any], recording: Recording | None) -> Any:
    """Build a receiver, wrapped for recording when a recording is given."""
    inner = make()
    return RecordingReceiver(inner, recording) if recording is not None else inner
