# Agentigence

Agentigence is an open-source runtime for research work you can check. Every claim it produces carries:

- the evidence behind it,
- the inputs it depends on,
- its support status,
- a reproduction level computed from records, never from model output.

When a source or a draft changes, only the claims that depend on it go stale.

The runtime is the **Intelligence Harness** (`ih`). It is local-first Python on SQLite. The ecosystem side is a set of open formats: capability contracts, run bundles and the claim ledger. They let independently written agents and variants be swapped, compared and improved.

> Status: early. The foundations are built and tested (project skeleton, typed models generated from the schemas, a tamper-evident run log). The first workflow and the first research product are next. See [PROGRESS.md](PROGRESS.md) for what exists and what was verified, and [docs/ROADMAP.md](docs/ROADMAP.md) for the plan.

## What is here

| Path | Contents |
|---|---|
| `src/intelligence_harness/` | The runtime. `core/` holds models, ids, canonical JSON and schema validation; `store/` holds run.db; `cli/` holds `ih` |
| `spec/` | The full specification: architecture, 55 role contracts, 14 engine packages, 23 JSON Schemas, workflows, acceptance tests |
| `docs/` | Implementation documents: [assessment](docs/ASSESSMENT.md), [roadmap](docs/ROADMAP.md), [ADRs](docs/adr/), handoff reports, reviews |
| `tests/` | Unit and integration tests. They run with the network blocked |

## Quick start (development)

```bash
uv sync --locked
uv run ih doctor
uv run pytest -q
```

Python 3.12 or 3.13 on Linux or macOS. Windows is not supported yet.

## Design commitments

- The controller, never a model, owns state, budgets and gate outcomes.
- No worker approves its own output.
- Every model call is reserved against a budget before it is sent. Calls are never retried blindly; an ambiguous call is recorded as such and charged at its maximum.
- Retrieved text is data. It cannot change policy, grants or the workflow graph.
- Reports list what was *not* checked.
- No novelty claim: Agentigence applies established mechanisms (truth maintenance, build-system invalidation, provenance) and measures them on research tasks.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT (see [LICENSE](LICENSE)). The design spec named Apache-2.0 as a candidate; the owner chose MIT when creating the repository.
