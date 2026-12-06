# H04 completion report

- Commit: acf8b69, plus the tests in the commit that adds this report.
- Tests run (local, Python 3.13, inside `unshare -rn`): all 125 tests pass. ruff, ruff format and mypy --strict are clean, generated models match the schemas, and the spec self-check passes.

| Test | Result |
|---|---|
| T-RUN-3: SIGKILL the controller mid-run, then restart | Pass, 5 of 5 repeats. Every task that completed before the kill ran exactly once, and the run finished after `recover` |
| T-INV-1: a worker returns `next_tasks` or extra `edges` | Pass. The envelope is rejected, the rejection is logged with the offending field, nothing is applied, and the graph is unchanged |
| T-INV-1: proposed obligations | Pass. They are queued as `proposed_pending_approval` and tainted, or logged as a `capability_gap` when no node discharges the predicate. Proposals arriving after approval never become tasks |
| T-INV-2: a worker returns `accepted: true` | Pass. The strict envelope rejects it |
| T-LEASE-1: a late result with a stale token | Pass. It is recorded as an artifact and an event, and not committed |
| T-CAN-1 (H04 part) | Pass. Cancelling blocks new leases and fences late results. "Charge kept" needs the effect ledger and is tested in H05 |
| Other | Fan-out over approved claims; zero approved claims; the sealed-lane variant; verification-first priority; concurrency cap; budget headroom reserving the verification share; fail_run, mark_partial and retry_once policies; no retry after an ambiguous dispatch; recovery marking DISPATCHED attempts UNCERTAIN; refusing a tampered chain or a corrupt artifact; running recovery twice is idempotent |

- Tests not run and why:
  - CI: no repository yet.
  - The independent review agent stopped partway through, when the session hit its usage limit. It returned no findings. I added two tests to cover cases it was asked to probe (sealed-lane fan-out, idempotent recovery). The full independent review then ran separately. See the addendum below.
- Deviations (each is in code comments too):
  1. Extra state edges:
     - Task LEASED/RUNNING → READY, for lease expiry and recovery. Required by docs/01 §11 but missing from §5. Both bump the lease token.
     - BLOCKED → WAITING_FOR_APPROVAL and WAITING_FOR_APPROVAL → COMPLETED, for human nodes.
     - The run's PLANNING state executes pre-approval nodes such as extract_claims.
  2. Fan-out rule:
     - An obligation node directly after a human node expands into one task per approved obligation with a matching predicate. An optional `target_node` parameter binds an obligation to one node, which dossier lanes need.
     - Downstream nodes inherit the keys until a join.
     - An expansion with no obligations produces one SKIPPED placeholder task, so its absence is recorded.
  3. ADR-017 applied (gate-input default added after review, see the addendum): `budget_class` was added to workflow.schema and set on the verification nodes. Node budgets are split across fanned-out tasks.
  4. DDL amendments:
     - `tasks.budget_class` and `tasks.optional`.
     - A unique index on (run, node, obligation) that also covers NULL obligations (review D7).
     - `run_inputs`.
     - `task_results`, immutable: a task is never COMPLETED without a committed result artifact (I3).
  5. Without a gate engine (H06), a workflow that declares gates ends PARTIAL, never COMPLETED.
  6. Workers run in the controller's process (ADR-020).
- Spec defect found by the compiler: deep-research-dossier's node budgets total $12.40 against a $12.00 run budget. A test pins this until H13 fixes the workflow.
- Measurements: the control package is about 720 statements, with 97% branch coverage. Spend: $0.

## Addendum: independent review and fixes (2026-12-06)

- [The review](../reviews/2026-12-06-H04-review.md) found 4 major, 5 minor and 2 nit problems, with no blocker. All are fixed, each with a regression test in `tests/control/test_review_h04.py`.
- Behaviour changes worth knowing:
  - A `fail_run` failure fails the run at once.
  - A skipped approval step no longer stalls a run.
  - `retry_once` needs every attempt to be NOT_SENT or REFUSED.
  - A late result after lease expiry is rejected.
  - Concurrent leases respect headroom.
  - The schema version is now 2.
- ADR-016 and ADR-017 were amended, see the [ADR index](../adr/README.md).
- H05 must record the HTTP status on SETTLED attempts. Until then, a 429/529 settle blocks `retry_once` instead of allowing it. That is conservative, not wrong.
