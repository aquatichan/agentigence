# 33 · Software Engineer (`software_engineer`)

Disposition: **merged** · Release: v0.3 · Division D · Merged into `prototype_engineer`

Merged into prototype_engineer; its duty is a parameter, lens or checklist item of that contract.

Original V4 mission: implements production-quality code and integration changes.

## Contract

| Field | Value |
|---|---|
| mission | Implements production-quality code and integration changes. |
| in_scope | — |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | mutate_shared_state; approve_gate; perform_external_action; dispatch_peers; grant_access; accept_own_submission |
| model_tier | strong |
| context_policy | fresh |
| evaluation | evaluated through prototype_engineer |
| failure_conditions | see prototype_engineer |
| escalation | see prototype_engineer |

## System prompt

```text
No separate prompt. Use the `prototype_engineer` prompt; this role's duty appears there as a checklist item or parameter.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
