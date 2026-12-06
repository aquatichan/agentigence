# Manual Pipeliner + Gluer (deterministic part) + Evidence Radar

Original: V4 §6.7–6.9 · Package type: controller service · Release: **v0.1 (Radar: later)**

Purpose: Turn human edits, source/package/policy/scorer revisions and revoked grants into change requests; compute impact; mark dependents stale; run deterministic coherence checks. Radar adds scheduled source watching.

| Field | Value |
|---|---|
| Inputs | change request |
| Outputs | impact, stale claims, reopened tasks |
| Roles used | controller; semantic coherence via evidence_auditor |
| Entry criteria | Shipped in v0.1; Radar after E3 measures invalidation. |
| Evaluation | T-CH-1…6; E3. |

## Safeguards carried from the originals

- Severity from structural diff, not LLM
- S3/S4 wait for approval
- Unaffected work preserved
- Contradictions preserved, not smoothed

Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented.
