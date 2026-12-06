# Implementation progress

Persistent record of what exists, what was verified and what is blocked. Update it in the same commit as the work. Never record a test result that was not run.

Last updated: 2026-12-06.

## Handoff status (order per ADR-019, accepted 2026-12-06)

| Handoff | Status | Evidence | Notes |
|---|---|---|---|
| H01 Skeleton, models, CI | Done (local) | [report](docs/handoffs/H01-report.md) | CI not yet run: no repository |
| H02 Event store | Done (local) | [report](docs/handoffs/H02-report.md) | Findings from the independent review fixed |
| Review gate before H04 | Partly met | [same-family review](docs/reviews/2026-12-06-architecture-same-family.md) | The owner chose to proceed. The cross-family review is still owed by the owner; a FATAL finding pauses work |
| Spec patch ADR-015..018 | 017 and 018 applied in H04 | [ADRs](docs/adr/README.md) | 015 and 016 apply in H05 |
| H04 Controller | Done (local) | [report](docs/handoffs/H04-report.md) | **The independent review is incomplete** (usage limit); it reruns before H05 |
| H05-slim Broker | Next | | |
| H06 Ledger, checks, gates (R0–R2) | Not started | | Can run in parallel with H05 |
| H07, H07b, H08, H10-slim, H13-lite | Not started | | See the [roadmap](docs/ROADMAP.md) |
| H03 Task pack | Not started | | Needs a second human labeller |

## Last verified test run

Run 2026-12-06 after the H04 report commit, Python 3.13, inside `unshare -rn` (no network): 125 passed. ruff, ruff format and mypy --strict are clean. Models are up to date. The spec self-check passes. The SIGKILL recovery test passed 5 of 5 repeats.

## Open owner items

1. The cross-family review (paste `spec/docs/00-decision/cross-family-review-packet.md` into a non-Anthropic model, or give an API key for one).
2. The repository: the owner is creating one, and the code goes in with full history.
3. The E1 decision rule (ASSESSMENT D9): decide before pre-registration.

## Next steps

1. Independent review of H04, then fixes.
2. H05-slim: effect ledger with ADR-015/016, grants, mock receivers, and the fault subset K1–K6 × R-b/R-d.
3. H06: claim ledger, deterministic checks, R0–R2, gate engine (replaces the "gates not evaluated → PARTIAL" placeholder).
