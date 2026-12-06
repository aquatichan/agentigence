# 17 · Source Provenance Auditor (`source_provenance_auditor`)

Disposition: **controller_function** · Release: v0.1 · Division B

Source existence, retrieval and hash checks become the deterministic `source_check` package; no LLM.

Original V4 mission: verifies source identity, date, authorship, retrieval, and chain of custody.

## Contract

| Field | Value |
|---|---|
| mission | Verifies source identity, date, authorship, retrieval, and chain of custody. |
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
