# Experiment bridge (V4 §7.2)

Original: V4 §7.2 · Package type: workflow package · Release: **v0.3**

Purpose: Plan → smallest runnable spine → review → sanity run → integrity pre-check → approved full run → result-to-claim.

| Field | Value |
|---|---|
| Inputs | sealed experiment contract |
| Outputs | results, receipts, R-levels |
| Roles used | experimental_designer; prototype_engineer; methodology_auditor; independent_replication_engineer; evidence_auditor |
| Entry criteria | v0.3. |
| Evaluation | computational-claim-check E2E; seeded integrity faults. |

## Safeguards carried from the originals

- Contract sealed before running
- Approval before paid or external compute
- Simulated results never labelled real-world validation

Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented.
