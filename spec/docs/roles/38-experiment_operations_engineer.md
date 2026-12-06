# 38 · Experiment Operations Engineer (`experiment_operations_engineer`)

Disposition: **controller_function** · Release: v0.3 · Division D

Sandboxed experiment runner (v0.3), owned by the controller.

Original V4 mission: runs, monitors, checkpoints, and collects approved experiments.

## Contract

| Field | Value |
|---|---|
| mission | Runs, monitors, checkpoints, and collects approved experiments. |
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
