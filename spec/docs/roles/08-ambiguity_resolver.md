# 08 · Ambiguity Resolver (`ambiguity_resolver`)

Disposition: **merged** · Release: v0.1 · Division A · Merged into `intake_analyst`

Merged into intake_analyst; its duty is a parameter, lens or checklist item of that contract.

Original V4 mission: identifies underspecified decisions and asks the human only when ambiguity materially blocks progress.

## Contract

| Field | Value |
|---|---|
| mission | Identifies underspecified decisions and asks the human only when ambiguity materially blocks progress. |
| in_scope | — |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | mutate_shared_state; approve_gate; perform_external_action; dispatch_peers; grant_access; accept_own_submission |
| model_tier | strong |
| context_policy | fresh |
| evaluation | evaluated through intake_analyst |
| failure_conditions | see intake_analyst |
| escalation | see intake_analyst |

## System prompt

```text
No separate prompt. Use the `intake_analyst` prompt; this role's duty appears there as a checklist item or parameter.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
