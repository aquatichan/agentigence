# 09 · Stop-Criteria Designer (`stop_criteria_designer`)

Disposition: **controller_function** · Release: v0.1 · Division A

Stop criteria are workflow and policy configuration written by humans, enforced by the controller.

Original V4 mission: defines completion, escalation, timeout, and diminishing-return criteria before execution.

## Contract

| Field | Value |
|---|---|
| mission | Defines completion, escalation, timeout, and diminishing-return criteria before execution. |
| in_scope | deterministic controller code |
| out_of_scope | anything outside the mission |
| inputs | — |
| outputs | — |
| predicates | — |
| grants | — |
| prohibited | delegation to a model |
| model_tier | none |
| context_policy | not_applicable |
| evaluation | unit and fault-matrix tests in 15-acceptance-tests.md |
| failure_conditions | any LLM output used as the decision |
| escalation | Controller errors halt the run in PARTIAL with reason. |

## System prompt

```text
No system prompt. This duty is implemented in deterministic controller code; no model is invoked for it.
```

Machine-readable source: [../../data/roles.json](../../data/roles.json). Schema: [../../schemas/role-contract.schema.json](../../schemas/role-contract.schema.json).
