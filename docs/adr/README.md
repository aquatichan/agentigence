# Implementation ADRs

ADR-001 to ADR-014 live in `spec/docs/16-adrs.md`. This folder continues the numbering for decisions made during implementation. Each file uses the spec's format: context, decision, alternatives, consequences, evidence, status, review trigger.

| ADR | Title | Status |
|---|---|---|
| [015](ADR-015-effect-identity.md) | Effect identity includes the task and a call sequence | Proposed: adopted in H05 unless the owner objects |
| [016](ADR-016-presend-failure.md) | A `NOT_SENT` terminal attempt state for definite pre-send failures | Proposed: adopted in H05 unless the owner objects. Amended: RESERVED → NOT_SENT (applied in H04 review fixes) |
| [017](ADR-017-budget-class.md) | Nodes declare a `budget_class`; node budgets are per task | Proposed: adopted in H04 unless the owner objects. Amended: gate-input default; split check moves to H05 admission |
| [018](ADR-018-retry-once.md) | `retry_once` means one re-dispatch only after a proven non-dispatch | Proposed: adopted in H04/H05 unless the owner objects |
| [019](ADR-019-product-first-order.md) | Product-first order: retrieval handoff, dossier-lite before evaluation | Accepted by the owner, 2026-12-06 |
| [020](ADR-020-in-process-workers.md) | Workers run in the controller's process in v0.1 | Accepted (within ADR-019 scope) |
| [021](ADR-021-external-review-outcome.md) | Keep configuration D; gate handoffs on the external review's required fixes (G1–G5) | Accepted 2026-12-06 |
| [022](ADR-022-spec-corrections-external-review.md) | Spec corrections: change severity, impossible power-table cell, 4xx wording | Accepted 2026-12-06 |
| [023](ADR-023-effect-recovery-table.md) | Effect recovery and commit rules: identity epochs, reservation on retry, crash table K1–K8, UNRESOLVABLE → NEEDS_APPROVAL (gate G1) | Accepted 2026-12-06; amends 015, 016 |
| [024](ADR-024-assurance-predicates-r0-r2.md) | Assurance predicates R0–R2 by required records; R2 reconciled with docs/07; revocation table (gate G3, H06 part) | Proposed 2026-12-06 |
| [025](ADR-025-gates-export-scope.md) | Gate aggregation, gates on the export path, PARTIAL rendering, computable scope order (gate G2, H06 part) | Proposed 2026-12-06 |
| [026](ADR-026-e1-two-tier-rule-and-portability.md) | E1 two-tier decision rule (infrastructure vs product), abstention/abort scoring, cap vs realised spend; M6 portability is a claim gate only (G4 part) | Accepted 2026-12-06 by owner decision (Δ = 20 points) |
| [027](ADR-027-provider-adapters-pricing-pins.md) | Provider adapters: boundable requests only, byte-bounded input pricing, cost-free loopback receivers, pinned-snapshot rule for dateless ids (H07) | Proposed 2026-12-07; amends docs/09 §1-2 |
| [028](ADR-028-retrieval-identity-extraction-freshness.md) | Retrieval: source identity, extraction, recorded search responses for replay, gap-claim freshness (H07b) | Proposed 2026-12-07 |
| [029](ADR-029-brief-roles-bindings-reviewer-packet.md) | Launch roles, bindings and the reviewer packet for the claim-support brief (H08), with review amendments 10 to 16 | Proposed 2026-12-07 |
| [030](ADR-030-bundle-export-verify.md) | Run bundles: layout, export classes, offline verify, checkpoint signing; package digests cover imported code (H10-slim; G2/G3 export parts) | Proposed 2026-12-08 |
