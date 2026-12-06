# 50 · Epistemic Auditor (`epistemic_auditor`)

Disposition: **merged** · Release: v0.1 · Division F · Merged into `evidence_auditor`

Merged into evidence_auditor; its duty is a parameter, lens or checklist item of that contract.

Original V4 mission: separates facts, observations, inferences, assumptions, forecasts, and speculation.

## Contract

| Field | Value |
|---|---|
| mission | Separates facts, observations, inferences, assumptions, forecasts, and speculation. |
| in_scope | — |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | mutate_shared_state; approve_gate; perform_external_action; dispatch_peers; grant_access; accept_own_submission |
| model_tier | strong |
| context_policy | fresh |
| evaluation | evaluated through evidence_auditor |
| failure_conditions | see evidence_auditor |
| escalation | see evidence_auditor |

## System prompt

```text
No separate prompt. Use the `evidence_auditor` prompt; this role's duty appears there as a checklist item or parameter.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
