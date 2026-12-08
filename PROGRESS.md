# Implementation progress

Persistent record of what exists, what was verified and what is blocked. Update it in the same commit as the work. Never record a test result that was not run.

Last updated: 2026-12-08.

## Handoff status (order per ADR-019, accepted 2026-12-06)

| Handoff | Status | Evidence | Notes |
|---|---|---|---|
| H01 Skeleton, models, CI | Done | [report](docs/handoffs/H01-report.md) | CI green on GitHub (Linux 3.12/3.13 offline, macOS 15) |
| H02 Event store | Done | [report](docs/handoffs/H02-report.md) | Findings from the independent review fixed |
| Review gate before H04 | Met | [same-family](docs/reviews/2026-12-06-architecture-same-family.md), [external triage](docs/reviews/2026-12-06-cross-family-triage.md) | External cross-family review 2026-12-06: no FATAL. D kept, gates G1–G5 added (ADR-021); spec contradictions fixed (ADR-022) |
| Spec patch ADR-015..018 | 017 and 018 applied in H04 | [ADRs](docs/adr/README.md) | 015 and 016 apply in H05 |
| H04 Controller | Done, reviewed | [report](docs/handoffs/H04-report.md), [review](docs/reviews/2026-12-06-H04-review.md) | 11 findings fixed with regression tests; review was same-family |
| G1 effect-recovery spec | Done | [ADR-023](docs/adr/ADR-023-effect-recovery-table.md) | Crash table K1–K8, identity epochs, UNRESOLVABLE → NEEDS_APPROVAL |
| H05-slim Broker | Done, reviewed | [report](docs/handoffs/H05-report.md), [review](docs/reviews/2026-12-06-H05-review.md) | Fault subset K1–K6 + timeout + branch/join; every kept broker rule shown load-bearing |
| G2/G3 H06 parts | Specified | [ADR-024](docs/adr/ADR-024-assurance-predicates-r0-r2.md), [ADR-025](docs/adr/ADR-025-gates-export-scope.md) | R0–R2 predicates and revocation; gate aggregation, export path, PARTIAL rendering, scope order |
| H06 Ledger, checks, gates (R0–R2) | Done, reviewed | [report](docs/handoffs/H06-report.md), [review](docs/reviews/2026-12-06-H06-review.md) | 2 blockers + 8 majors found and fixed with regression tests; T-EV-4 waits for H08 |
| H07 Provider adapters and routing | Done, reviewed | [report](docs/handoffs/H07-report.md), [review](docs/reviews/2026-12-07-H07-review.md), [ADR-027](docs/adr/ADR-027-provider-adapters-pricing-pins.md) | Review: 1 blocker + 7 majors, fixed with regression tests (M7 documented: pin enforcement lands with H11). Live test not run: no credentials here |
| H07b Retrieval | Done, reviewed | [report](docs/handoffs/H07b-report.md), [review](docs/reviews/2026-12-07-H07b-review.md), [ADR-028](docs/adr/ADR-028-retrieval-identity-extraction-freshness.md) | Review: 1 blocker (fetch SSRF via numeric hosts) + 4 majors + 12 minors, fixed with regression tests. Live tests not run: no network or keys here |
| H08 Launch roles and the claim-support brief | Done offline, reviewed; live run pending (owner) | [ADR-029](docs/adr/ADR-029-brief-roles-bindings-reviewer-packet.md), [review](docs/reviews/2026-12-07-H08-review.md), [report](docs/handoffs/H08-report.md) | 10 packages (5 prompt packages with 54 meaning fixtures; 3 deterministic checkers with 34 graded fixtures), `ih run`/`ih obligations review`/`ih brief`/`ih pkg`, full brief on a scripted model. Review: 1 blocker + 7 majors fixed with regression tests, M8 (digest coverage) deferred to H10-slim. Live dev run (3 tasks, ≤ $5) and `ih pkg conform --live` are for the owner to run |
| H10-slim Render, bundle, verify | Done, reviewed | [report](docs/handoffs/H10-report.md), [review](docs/reviews/2026-12-08-H10-review.md), [ADR-030](docs/adr/ADR-030-bundle-export-verify.md) | `ih bundle export/verify`, `ih key generate`, `ih claim show`; export classes; signed manifest. Review: 2 blockers (never_export text derived into the ledger; unchecked summary fields) + 3 majors fixed with regression tests. M8 closed except `Ledger.run_checks` |
| H13-lite | Not started | | Next, per ADR-019. See the [roadmap](docs/ROADMAP.md) |
| H03 Task pack | Not started | | Needs a second human labeller |

## Last verified test run

Run 2026-12-08 after the H10-slim review fixes, Python 3.13, inside `unshare -rn` (no network): 841 passed, 5 skipped (the opt-in live tests). ruff, ruff format and mypy --strict are clean; models are up to date, the lockfile is current, and the spec self-check passes. No model was called. CI is green on 18ef74d ([run 48149848248](https://github.com/aquatichan/agentigence/actions/runs/48149848248)). The run for f59fb68 (48147906478) failed one job on a test-only flake: the test searched for the bare digits "7731", which matched a hex digest by chance; 18ef74d searches for the figure with its unit.

Earlier:

Run 2026-12-07 after the H08 review fixes, Python 3.13, inside `unshare -rn` (no network): 788 passed, 5 skipped (the opt-in live tests). ruff, ruff format and mypy --strict (src, tests, tools) are clean. Models are up to date, the lockfile is current, the prompt copies match the spec, and the spec self-check passes. No model was called: every brief test uses a scripted model, priced like the real adapter. CI is green on 8130ea3 ([run 47905083256](https://github.com/aquatichan/agentigence/actions/runs/47905083256)); the run for f6fbd2b ended in a GitHub `startup_failure` with no jobs.

Earlier:

Run 2026-12-07 after the H07b review fixes, Python 3.13, inside `unshare -rn` (no network): 702 passed, 5 skipped (the opt-in live tests). ruff, ruff format and mypy --strict (src and tests) are clean. Models are up to date. The spec self-check passes. GitHub Actions on d8718bf: [run 47845690828](https://github.com/aquatichan/agentigence/actions/runs/47845690828), all three jobs passed (Linux 3.12/3.13 offline, macOS 15 3.13).

## Live runs

- 2026-12-07, owner's Mac, Python 3.13: `IH_LIVE=1` on `tests/providers/test_live.py` and `tests/retrieval/test_live_retrieval.py`.
  - First run: the Claude Haiku 5.5 call passed. All four retrieval tests failed with DecodingError: compressed bodies were decoded twice. Fixed in a5d5426, with a regression test.
  - Second run: all 5 passed (Claude, Crossref with replay, arXiv + OpenAlex, page fetch, Tavily basic search). An unclosed Anthropic connection raised a ResourceWarning at exit. Fixed in the next commit: adapters and receivers can be closed, and the live tests close them.

## What changed after the external review (2026-12-06)

- Decision report: PROVISIONAL → accepted, cross-family reviewed (ADR-021).
- Spec fixes (ADR-022): severity S3/S4, the impossible power-table cell, and the 4xx wording.
- New gates G1–G5 block H05, H06, H07b, H08, H09, H10-slim, H11 and H13-lite until each area is specified.
- Milestones now state the claims they license. The brief (M2) is infrastructure conformance only.
- Dossier-lite gains a human-approved follow-up slot, tested against a frozen plan in the E8 pilot.
- Novelty addendum: Palinode (verified), Clouseau, Gundersen and Kjensmo, Ding et al. (partly verified).

## Open owner items

1. ~~Cross-family review~~: done 2026-12-06. The exact model name was not recorded; add it to `spec/docs/00-decision/record/external-review/README.md` if known.
2. Licence: Apache-2.0, confirmed by the owner 2026-12-06.
3. E1 rule: two tiers, decided 2026-12-06 (ADR-026). Δ = 20 points with a pack of about 210 claims, chosen by the owner. Still open: the rest of G4 (E3, E5, E8) before H11.
4. ~~Does M6 gate the first release?~~ Decided 2026-12-06: claim gate only (ADR-026).

## Next steps

1. H13-lite next (ADR-019 order: H13-lite, then H03/H11, then H09). H08 live run (owner, parked until there is API credit): `ih pkg conform --live` per prompt package, then the three tasks in `evals/dev/` with `--budget 1.6` each. Deferred with reasons in ADR-029 §11: extraction outside the write lock (H10-slim), the 30-day freshness limit (H13-lite).
2. First live run (owner, after H07 + H07b): `ant auth login` (or `ANTHROPIC_API_KEY`), optional `TAVILY_API_KEY`, `OPENALEX_API_KEY`, `IH_CROSSREF_MAILTO`, then `IH_LIVE=1 uv run pytest tests/providers/test_live.py tests/retrieval/test_live_retrieval.py`. Then replace the synthetic fixtures with redacted recordings and measure tool and schema overheads (ADR-027).
3. H11 must enforce the pin rule (`Routing.check_evaluation`, `row_usable`).
