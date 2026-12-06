# 53 · Coherence Architect (`coherence_architect`)

Disposition: **controller_function** · Release: v0.1 · Division F

Deterministic coherence checks (hashes, units, budget arithmetic, missing files, stale reviews). The semantic part merges into evidence_auditor.

Original V4 mission: checks consistency across code, methods, assumptions, budgets, results, and documents.

## Contract

| Field | Value |
|---|---|
| mission | Checks consistency across code, methods, assumptions, budgets, results, and documents. |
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
