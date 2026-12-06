# ADR-020 Workers run in the controller's process in v0.1

- Context: docs/01 §3 has a worker host that spawns one process per task. In v0.1 every package is declarative (ADR-010), so there is no third-party code to isolate. Per-task processes would add IPC, serialisation and crash handling, with no security gain.
- Decision: workers implement a `Worker` protocol. Each one receives a `TaskEnvelope` plus a read-only `ArtifactReader`, and returns plain JSON that the controller validates. `control/runner.py` calls them in-process. Credentials stay with the broker (H05), not with workers.
- Consequence: a subprocess or WASI worker host can replace the runner without changing the controller. That replacement is required before executable outside packages are admitted (the ADR-010 entry criterion). T-INV-4 (direct I/O blocked) applies to the broker path in H05. In-process isolation is not claimed.
- Status: Accepted as part of the approved ADR-019 scope (it is listed under "deferred" in ROADMAP.md). Reversible.
