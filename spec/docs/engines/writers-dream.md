# Writer's Dream

Original: V4 §6.3 · Package type: optional capability package (user-controlled) · Release: **later**

Purpose: Help a person write in their own voice from approved samples.

| Field | Value |
|---|---|
| Inputs | immutable human samples, approved style feedback, factual claims from the ledger |
| Outputs | drafts with diffs; factual sentences anchored to claims |
| Roles used | human_voice_editor |
| Entry criteria | A user opts in for a writing job; runs only on their own samples. |
| Evaluation | Blind human preference against the user's own unassisted edits; zero factual drift against anchored claims. |

## Safeguards carried from the originals

- Human reference samples never modified
- AI prose never added to the reference corpus
- Modes: minimal_intervention, voice_match, structural_rewrite
- Factual content only from ledger claims
- No fine-tuning on tiny samples

Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented.
