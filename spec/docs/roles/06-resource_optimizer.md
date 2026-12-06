# 06 · Resource Optimizer (`resource_optimizer`)

Disposition: **controller_function** · Release: v0.1 · Division A

Budget reservation and allocation by the effect ledger (01-master-architecture §6).

Original V4 mission: allocates time, tokens, model calls, tool calls, and experiment budgets by expected information gain.

## Contract

| Field | Value |
|---|---|
| mission | Allocates time, tokens, model calls, tool calls, and experiment budgets by expected information gain. |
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
