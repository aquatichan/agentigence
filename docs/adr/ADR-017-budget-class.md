# ADR-017 Nodes declare a budget_class; node budgets are per task

- Context: the budget invariant (docs/13 §1) gives verification tasks the reserved fraction, but no schema field marks a task as verification. Whether a node's `budget.max_cost_usd` applies per node or per fanned-out task is unspecified.
- Decision:
  - Workflow nodes gain an optional `budget_class: "work" | "verification"`. It defaults by node: `verification` for gate inputs and for nodes with `context_policy: zero_context`, otherwise `work`. Tasks copy it.
  - `budget.max_cost_usd` is a per-node total, split across that node's tasks at compile time. If fan-out makes the split smaller than the per-call maximum exposure, compile fails with a clear message ("node locate_passages: $1.00 across 20 tasks is below the $0.08 minimum per call").
  - Human approval waits do not count toward run `max_wall_seconds`.
- Alternatives: classify by role. Rejected: roles are reusable across both classes.
- Consequences: An additive change to workflow.schema and task rows (a new column `budget_class` in `tasks`, as a v0.1 DDL amendment).
- Evidence: independent review D3 and D5.
- Status: Proposed. Adopted in H04 unless the owner objects.

## Amendment (2026-12-06, H04 review m5)

- Gate inputs (the nodes named in a gate's `after`) now default to `verification`, as decided above. H04 had only defaulted `zero_context` nodes.
- The "split below the per-call minimum" check cannot run at compile time: an expanding node's task count is only known once a human approves obligations. The split happens when tasks are created. The per-call minimum is a broker concept, so H05 admission refuses a call whose maximum exposure exceeds the task's remaining allowance. That refusal is the enforcement point.
