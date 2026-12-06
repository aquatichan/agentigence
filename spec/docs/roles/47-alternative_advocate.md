# 47 · Alternative Advocate (`alternative_advocate`)

Disposition: **merged** · Release: v0.1 · Division E · Merged into `counterexample_reviewer`

Merged into counterexample_reviewer; its duty is a parameter, lens or checklist item of that contract.

Original V4 mission: constructs the strongest competing explanation or solution and compares it fairly.

## Contract

| Field | Value |
|---|---|
| mission | Constructs the strongest competing explanation or solution and compares it fairly. |
| in_scope | — |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | mutate_shared_state; approve_gate; perform_external_action; dispatch_peers; grant_access; accept_own_submission |
| model_tier | strong |
| context_policy | fresh |
| evaluation | evaluated through counterexample_reviewer |
| failure_conditions | see counterexample_reviewer |
| escalation | see counterexample_reviewer |

## System prompt

```text
No separate prompt. Use the `counterexample_reviewer` prompt; this role's duty appears there as a checklist item or parameter.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
