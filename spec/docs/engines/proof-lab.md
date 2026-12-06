# Proof Lab

Original: V4 §6.10 · Package type: workflow package · Release: **later**

Purpose: Derivations, counterexample search, formal checks (ARIS proof-writer, proof-checker, lean-formalize patterns).

| Field | Value |
|---|---|
| Inputs | statement, assumptions |
| Outputs | proof artifacts with checker receipts |
| Roles used | mathematical_formalist |
| Entry criteria | A user brings a proof obligation. |
| Evaluation | Fraction of obligations closed with a machine-checked receipt. |

## Safeguards carried from the originals

- A proof counts only with a checker receipt (Lean or equivalent) or is labelled informal

Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented.
