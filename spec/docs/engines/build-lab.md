# Build Lab

Original: V4 §6.10 · Package type: workflow package · Release: **v0.3**

Purpose: Implementation, tests and reproducible prototypes inside the sandbox; shares the experiment bridge.

| Field | Value |
|---|---|
| Inputs | experiment plan or feature spec |
| Outputs | code, test receipts, environment manifests |
| Roles used | prototype_engineer; software_engineer (merged); experiment_operations_engineer (controller) |
| Entry criteria | v0.3 with computational-claim-check. |
| Evaluation | Repair-loop bound tests; T-INV-3. |

## Safeguards carried from the originals

- Sanity-first
- Bounded repair: 2 patches + 2 reimplementations
- Network off by default

Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented.
