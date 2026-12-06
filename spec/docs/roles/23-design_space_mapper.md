# 23 · Design-Space Mapper (`design_space_mapper`)

Disposition: **merged** · Release: v0.2 · Division C · Merged into `divergent_innovator`

Merged into divergent_innovator; its duty is a parameter, lens or checklist item of that contract.

Original V4 mission: enumerates meaningful dimensions, combinations, and unexplored regions.

## Contract

| Field | Value |
|---|---|
| mission | Enumerates meaningful dimensions, combinations, and unexplored regions. |
| in_scope | — |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | mutate_shared_state; approve_gate; perform_external_action; dispatch_peers; grant_access; accept_own_submission |
| model_tier | strong |
| context_policy | fresh |
| evaluation | evaluated through divergent_innovator |
| failure_conditions | see divergent_innovator |
| escalation | see divergent_innovator |

## System prompt

```text
No separate prompt. Use the `divergent_innovator` prompt; this role's duty appears there as a checklist item or parameter.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
