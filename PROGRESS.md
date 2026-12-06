# Implementation progress

Persistent record of what exists, what was verified and what is blocked. Update it in the same commit as the work. Never record a test result that was not run.

Last updated: 2026-12-06.

## Handoff status

| Handoff | Status | Evidence | Notes |
|---|---|---|---|
| H01 Skeleton, models, CI | Done (local) | [report](docs/handoffs/H01-report.md) | CI not yet run: no repository |
| H02 Event store | Done (local) | [report](docs/handoffs/H02-report.md) | Independent review findings fixed |
| Review gate before H04 | Partly met | [same-family review](docs/reviews/2026-12-06-architecture-same-family.md) | The cross-family review (docs/19 §8) needs the owner |
| Spec patch (ADR-015..018) | Proposed | [ADRs](docs/adr/README.md) | Adopted in H04/H05 unless the owner objects |
| H03 Task pack | Not started | | Needs a second human labeller (20% spot check) |
| H04 Controller | Not started | | Waiting on the owner's decision on the gate and scope (ADR-019) |
| H05–H13 | Not started | | Order per the [roadmap](docs/ROADMAP.md) once ADR-019 is decided |

## Last verified test run

Run 2026-12-06, after commit b5389c8, Python 3.13, inside `unshare -rn` (no network):

- `pytest`: 73 passed
- ruff check, ruff format --check, mypy --strict: clean
- `tools/gen_models.py --check`: up to date
- `spec/tools/validate_repo.py`: PASS
- Branch coverage: 98% overall; `store/events.py` 100%

The independent reviewer reproduced the earlier 63-test run on Python 3.12 and 3.13.

## Open decisions for the owner

1. ADR-019: product-first order. Proceed past H04 before the cross-family review?
2. Where the code lives: a GitHub repository (none exists yet).
3. The E1 decision rule: the current one cannot be reached at feasible sample sizes (ASSESSMENT D9).

## Next steps

1. H04 controller: compile against the lockfile, state machines, leases, scheduler with `budget_class`, recovery.
2. H05-slim broker with mock receivers.
3. H06 ledger, deterministic checks, R0–R2, gate engine.
