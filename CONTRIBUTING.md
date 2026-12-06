# Contributing

## Setup

```bash
uv sync --locked          # installs runtime and dev tools from the lockfile
uv run pytest -q          # the network is blocked inside tests
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Rules that keep the project trustworthy

1. **Schemas are the interface.** Edit `spec/schemas/*.json`, then run `uv run python tools/gen_models.py`. Never edit `src/intelligence_harness/core/models/` by hand; CI checks for drift.
2. **Tests run offline.** An audit hook in `tests/conftest.py` refuses sockets and DNS, loopback included. Tests that need a real provider are marked `@pytest.mark.live`, run only with `IH_LIVE=1`, and must cap spend at $1. On Linux, CI also runs the suite in a network namespace. On macOS the hook is the only guard, and it does not cover child processes.
3. **Only the controller writes run.db.** Other code reads through `store.db.open_reader`.
4. **No SDK retries.** Every provider client is built with `max_retries=0`. Do not add retry loops outside the broker.
5. **Never log prompt, response or source text, or secrets.**
6. **Report what ran.** A completion report lists tests run, with results, and tests not run, with reasons. Do not mark something passed, reproduced or independent without the record the spec requires.
7. **Architectural changes need an ADR** in `docs/adr/`. Changes to `spec/schemas` or `spec/docs/13` go to the maintainer with options before code.

## Where to start

`PROGRESS.md` lists the next handoff. `spec/handoffs/` holds self-contained task descriptions. `docs/ASSESSMENT.md` lists known spec defects; fixing one of those is a good first contribution.
