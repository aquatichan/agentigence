# 01 · Project Orchestrator (`project_orchestrator`)

Disposition: **controller_function** · Release: v0.1 · Division A

Task-graph compilation and dispatch from a fixed workflow package. An LLM may later propose a recipe, but it is queued for human approval.

Original V4 mission: decomposes the objective, owns the task graph, and dispatches role instances.

## Contract

| Field | Value |
|---|---|
| mission | Decomposes the objective, owns the task graph, and dispatches role instances. |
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
