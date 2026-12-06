# ADR-023 Effect recovery and commit rules (gate G1)

- Context: The external review (B, C §1.1) found that the spec leaves the durable action after several crash states undefined. The gaps were RESERVED, ACKNOWLEDGED, and SETTLED before the task's result commit. Also undefined were how a retry reuses or re-reserves budget, what UNRESOLVABLE does to the task and run, and how commits are fenced. ADR-021 makes this table a precondition for H05 code. ADR-015, ADR-016 and ADR-018 settle part of it. This ADR completes it and amends ADR-015 (identity) and ADR-016 §3 (429/529).

## 1. Identity across fan-out, retries and re-dispatch (amends ADR-015)

`effect_id = sha256(canonical_json([run_id, task_id, input_revision, call_seq, epoch]))`.

- `task_id` separates fanned-out tasks. `call_seq` is the 0-based index of the call within one execution of the task.
- `epoch` starts at 0. It advances by one for a given `(task_id, input_revision, call_seq)` only when the latest attempt at the current epoch is one of these:
  - **(a)** SETTLED with a retryable status (HTTP 429 or 529, charge 0). The broker may advance on its own, with backoff.
  - **(b)** UNRESOLVABLE or ABANDONED, and a human approved re-dispatch (event `effect.redispatch_approved`, subject the old effect_id, with the approver). This is the only way an ambiguous effect is sent again, as I5 and T-FM-1 require.
- A NOT_SENT attempt does not advance the epoch. The retry inserts a new row with the same effect_id, which the ADR-016 unique index allows.
- When a task re-executes (after recovery, lease expiry or `retry_once`), the broker resolves each call to its current epoch.
  - If that epoch holds a SETTLED attempt with a response artifact and the same `request_digest`, the broker **replays** the recorded response. Nothing is dispatched and nothing is charged.
  - If the digest differs, the broker refuses with reason `request_changed_on_replay`, and the task goes to REVIEW_REQUIRED (ADR-015).

## 2. Reservation on retry

A retry never reuses the old reservation row. The old attempt reaches a terminal state that holds nothing:
- NOT_SENT: charge 0.
- SETTLED at 0 for 429/529.

In the **same transaction**, the new attempt reserves afresh. Held spend therefore never double-counts, and each row keeps its own history (I13). Before the new reservation, admission re-checks budget, grant uses and flow.

## 3. Recovery table

"Recovery" means `recover()` on controller start. The same rules apply when a lease expires. Kill points are those of docs/15 §3. R-b means no dedup; R-d means no lookup. v0.1 adapters are R-b/R-d. R-a and R-c rows are specified but only exercised by the mock receivers.

| Kill point | Attempt state found | Durable action | Charge | Task becomes | Test (E2 cell) |
|---|---|---|---|---|---|
| K1 before reserve | none | nothing to undo | 0 | READY (token bumped). On re-execution the call is admitted fresh. | K1 × R-b, R-d: receiver count 0 before, 1 after |
| K2 after reserve, before dispatch commit | RESERVED | RESERVED → NOT_SENT (ADR-016 amendment) | 0 | READY. Re-execution reserves and dispatches the same effect_id (new row). | K2 × R-b, R-d: count 1; ledger = receiver |
| K3 after dispatch commit, before send | DISPATCHED | → UNCERTAIN. R-c: lookup, then "not found" with `authoritative_lookup` → NOT_SENT (0). R-d: → UNRESOLVABLE. | R-d: the reservation | UNCERTAIN (see §4) | K3 × R-d: count 0, charge = reservation, no second dispatch without approval |
| K4 after send, before response | DISPATCHED | as K3. R-a: re-send with the same idempotency key is allowed, because the receiver dedups. | R-d: the reservation. R-a/R-c: actual. | R-a/R-c: READY. R-b/R-d: UNCERTAIN. | K4 × R-b, R-d: count 1, no duplicate |
| K5 after response, before settle | DISPATCHED (bytes were not yet persisted) | as K4. The broker persists the response artifact and SETTLED **in one transaction**, so no state "response persisted but unsettled" exists. ACKNOWLEDGED is reached only through a lookup (UNCERTAIN → ACKNOWLEDGED). | as K4 | as K4 | K5 × R-b, R-d |
| (lookup) | ACKNOWLEDGED | fetch the receiver's record, persist it, → SETTLED at the receiver-reported cost (or the reservation if none) | actual or reservation | READY; the call replays from the record | R-c cells |
| K6 after settle, before result commit | SETTLED + response artifact | none | already charged once | READY. Re-execution replays every settled call from the ledger (§1), so the receiver count is unchanged. | K6 × R-b, R-d: count stays 1; ledger = receiver |
| K7 at join | (controller only) | joins are recomputed from committed results; recovery is idempotent (H04 tests) | n/a | n/a | T-RUN-3 variant with a fan-out and join (owed, H05) |
| K8 during export | (export only) | specified in H10-slim (gate G2) | n/a | n/a | H10-slim |

## 4. What an UNCERTAIN or UNRESOLVABLE effect does to the task and run

- The task goes UNCERTAIN, and no new lease is issued for it. If an UNRESOLVABLE call's result is missing, nothing can be committed for that task.
- Other branches keep running. When no task can make progress and at least one is UNCERTAIN, the run goes **NEEDS_APPROVAL**. Its event lists each unresolvable effect, the amount already charged, and the reservation a re-dispatch would need.
- The human decides per task:
  - **Re-dispatch**: the effect's epoch advances (§1(b)), and the task goes UNCERTAIN → READY. Settled calls replay; only the unresolved call is sent again. Admission re-checks budget, so a run that cannot afford it refuses the call.
  - **Give up**: UNCERTAIN → FAILED. Downstream follows `on_failure`, as in H04.
- When every decision is made, the run returns RUNNING. An `external_mutation` in UNCERTAIN always suspends the branch and is never auto-advanced (v0.1 ships none).
- `retry_once` (ADR-018) now also accepts SETTLED attempts with a retryable status. The status is recorded in `usage_json.http_status`.

## 5. Commit and admission fencing

- **A result** is committed only if all of these hold:
  - the task is RUNNING;
  - the lease token is the live one;
  - the lease has not expired;
  - the run is not CANCELLED (cancellation bumps every token).

  This is already implemented and tested in H04.
- **An effect** is admitted only under the same conditions, plus one: the task's `input_revision` equals the revision in the request. Otherwise the refusal reason is `stale_lease` or `stale_revision`. A worker whose lease was reclaimed therefore cannot spend money.
- **H09 obligation**: any change of `input_revision` (COMPLETED → STALE → READY) must bump the lease token in the same transaction.

## 6. Receiver counters (T-FM-1/3)

The mock receivers count deliveries per effect_id and billed micros. Every H05 fault cell asserts both properties:
- **No duplicates.** count ≤ 1 per (effect_id) unless a human approved a re-dispatch. Epochs make re-dispatches distinct ids, so the check is "count ≤ 1 per effect_id".
- **Spend matches.** In cells with no UNRESOLVABLE attempt, ledger spend equals the receiver's billed total exactly. Otherwise |ledger − receiver| ≤ Σ UNRESOLVABLE reservations, because an unresolvable call is charged at its reservation whether or not it arrived.

- Alternatives considered:
  - Reusing the reservation row on retry. Rejected: it hides history (I13).
  - Allowing automatic re-dispatch of `billable_read` UNRESOLVABLE effects because they leave no external state. Rejected for v0.1: it is a silent second charge, and T-FM-1 requires human attribution. A run policy may relax this later, and that needs an ADR.
- Consequences:
  - The broker needs `call_seq` and `epoch` per request. They are part of the identity hash, so the attempt schema needs no new column.
  - `retry_once` accepts 429/529 settles.
  - H05 adds the fan-out and join crash test owed since the H04 review.
- Status: Accepted 2026-12-06 as the G1 gate (ADR-021). It amends ADR-015 and ADR-016, both still Proposed. The owner can object.

## Amendment (2026-12-06, after the H05 review)

- **Lease loss in flight.** When a lease is released (expiry or recovery), ambiguous attempts are settled at once: DISPATCHED → UNCERTAIN, then → UNRESOLVABLE where the receiver has no lookup. If an outcome arrives after that, it is recorded as `effect.late_outcome`. The ledger does not change, and the worker gets `Refused(stale_lease)`.
- **Any receiver exception** that is not `NotSent` counts as possibly delivered.
- **Grant uses** are refunded for NOT_SENT and for 429/529 settled at 0. On lease, the controller re-issues a grant when the task has no valid one (expired or out of uses).
- **Request digest** = `sha256([receiver, effect, sha256(request_bytes)])`.
- **4xx** (deviation from ADR-016 §3): the response settles, and its status is returned to the worker, which decides whether to fail. The ADR said the task fails. Returning the status lets a worker react, for example by shrinking an over-long prompt. Nothing is retried automatically either way.
- **Flow.** The data label is derived by the broker from the run's inputs (`create_run(input_destinations=...)`, default `local` only). Workers cannot supply it. A destination must be permitted by both the grant and that label.
- **ABANDONED** attempts stay charged at their reservation.
- **REVIEW_REQUIRED** gets a human exit: `decide_review(rerun|fail)`. The new task edge REVIEW_REQUIRED → FAILED supports `fail`.
