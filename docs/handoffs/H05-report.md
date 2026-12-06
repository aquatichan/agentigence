# H05 completion report (H05-slim)

- Commits: 98ea615 (broker), plus the review-fix commit that adds this report.
- Scope, per ROADMAP (ADR-019, ADR-021):
  - The effect broker implementing ADR-015/016/023 (gate G1).
  - Grants issued by the controller.
  - A worker network guard.
  - Mock receivers.
  - The fault subset K1–K6 on a receiver with no dedup and no lookup.
- Tests run: the whole suite (209), offline inside `unshare -rn`, Python 3.13. All pass. ruff, ruff format and mypy --strict (src and tests) are clean. Models are regenerated (attempt schema gains NOT_SENT). The spec self-check passes. CI results are linked from PROGRESS.md.

| Test id | Where | Result |
|---|---|---|
| T-FM-1/2/3 | `tests/faults/test_matrix.py::test_fault_cell[K1..K6,T]`, `test_fault_cell_with_fan_out_and_join[K2,K4,K6]` | pass |
| T-FM-5 | `test_t_fm_5_every_rule_is_load_bearing` (3 rules); `test_review_h05.py` (fence_lease, check_budget) | pass: every remaining rule is load-bearing |
| T-BUD-1/2/3 | `tests/broker/test_broker.py` | pass |
| T-INV-4 | `test_t_inv_4_worker_direct_network_is_refused_and_recorded`, `test_minor_netguard_covers_threads_started_by_the_worker` | pass |
| T-FLOW-1 | `test_t_flow_1_data_label_must_permit_the_destination`, `test_m6_any_local_only_input_keeps_the_whole_run_local` | pass |

- Tests not run, and why:
  - **T-FM-4** (publication): v0.1 ships no `external_mutation`.
  - **T-APR-1/2** (one-use approvals): they belong to publication.
  - **T-FLOW-2/3** (taint propagation): deferred to H13 (ASSESSMENT §4). Until then the broker applies the most restrictive input label to every task.
  - **T-SEAL-1/2**: the sealed lane is deferred.
  - **R-a/R-c cells**: no v0.1 receiver offers dedup or lookup, and the broker refuses such receivers until those paths are built.
  - **K7/K8**: K7 (join) is covered by the fan-out/join cells. K8 (export) belongs to H10-slim.
  - **The 32-cell report artifact**: replaced by the 7 + 3 cells above. With neither dedup nor lookup, the R-b and R-d columns are the same receiver.
- ADR-005 rule list, as measured by T-FM-5:

| Rule | Failing cell when removed |
|---|---|
| commit DISPATCHED before send | K4: one effect id delivered twice |
| replay settled calls | K6: 4 deliveries for 2 calls |
| a timeout is uncertain, not "not sent" | T: one effect id delivered twice |
| fence every admission | cancel during backoff: a call is sent after cancel |
| budget check | an over-budget call is dispatched |
| refuse re-dispatch of unresolved effects without approval | **no cell fails**, because the task state machine already blocks it. Kept as an always-on guard, not an ablatable rule. |

- Deviations, each recorded in ADR-023 and its amendment:
  - effect identity has `call_seq` and `epoch`;
  - 429/529 advance the epoch;
  - 4xx is returned to the worker;
  - the flow label is derived from run inputs;
  - REVIEW_REQUIRED → FAILED;
  - NEEDS_APPROVAL is reachable from PLANNING;
  - the Worker protocol gains an `effects` argument;
  - the attempt schema gains NOT_SENT, and the effect_id description changed.
- Review: [independent review](../reviews/2026-12-06-H05-review.md). It found 0 blockers, 7 majors and 6 minors, all fixed with regression tests.
- Measurements: about 480 new source lines (broker, providers, netguard) and 60 new tests. Spend: $0, because no real provider was called.
- Open risks:
  - The network guard is not a sandbox (ADR-020).
  - Real adapters (H07) must map library exceptions honestly: only "provably not sent" may raise `NotSent`.
  - The "only the second call crashes" pattern leaves crashes inside the NOT_SENT/429 paths untested.
