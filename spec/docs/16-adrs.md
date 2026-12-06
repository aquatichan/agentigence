# Architecture decision records

Format: context, decision, alternatives, consequences, evidence, status, review trigger. Status values: Accepted (PROVISIONAL, same-family review), Proposed, Superseded. Every ADR carries the repository-wide PROVISIONAL label until cross-family review runs.

## ADR-001 Claim-ledger runtime first; ecosystem as formats
- Context: V4 §0.1 and Vision §19 defined different first products (seat 12).
- Decision: the first release is a local claim-ledger runtime running `claim-support-brief`. Agentigence starts as three formats: capability contract, claim ledger, run bundle.
- Alternatives: A (specialist library), B (Temporal workflows), C (obligation blackboard); see the decision report §10.
- Consequences: no Hub/Studio/Atlas work before the entry criteria; portability is claimed only after T-SWAP-1.
- Evidence: adjudication §1–3; seats 11, 12.
- Review trigger: E1 holdout decision is `reject`.

## ADR-002 Seven launch roles; 55 retained with dispositions
- Decision: 7 launch roles, 7 controller functions, the rest merged, deferred or catalogued; none removed (ADR-014) ([03-role-registry.md](03-role-registry.md)).
- Evidence: Kim et al. (task-dependent ±); power table (11 §2); seat 01's own default of one investigator.
- Review trigger: any role meets the promotion rule.

## ADR-003 Scope is metadata, not execution layers
- Decision: claimed scope and evidence scope fields plus the deterministic drift check (I12).
- Alternatives: four scope passes (V4 §21.2).
- Evidence: seats 10, 12; G4. No proposer defended the passes.
- Review trigger: V4 §18.3 ablation on scope-inflation items favours passes.

## ADR-004 Embedded SQLite runner; Temporal deferred
- Decision: one SQLite file holds state and ledger, so a state change and its effect intent commit atomically.
- Adoption conditions for Temporal (all required, after a trigger fires): the same fault matrix with zero exclusions; integration within two engineer-days; offline CI still works (`start_local()` downloads the CLI unless `dev_server_existing_path` is set, per defence B; not independently verified); a restore drill reconciling Temporal history with the ledger; a material drop in repair minutes.
- Triggers: multi-host workers; multi-day waits failing the matrix; undrainable upgrades; orchestration repair > broker repair.
- Evidence: SQLite WAL same-host constraint; Temporal dev-server persistence; defence B.
- Status: Accepted. Disagreement preserved (seat 03 vs 05 vs 07).

## ADR-005 Effect broker with explicit uncertainty
- Decision: docs/01 §6. SDK retries off; two effect classes; reserve before dispatch; DISPATCHED committed before send; UNCERTAIN never auto-retried; UNRESOLVABLE charged at reservation.
- Evidence: Anthropic SDK default 2 retries; OpenAI SDK sends no idempotency key; no documented lookup (verification engineering #1, #3a; G2).
- Consequence: some budget is lost to unresolvable calls; that loss is visible.
- Review trigger: a provider documents idempotency keys or request lookup, which would let that adapter set `supports_lookup`. After T-FM-5, rules whose removal causes no failure are removed by amending this ADR.

## ADR-006 Single investigator by default; sealed lane must earn its place
- Decision: the sealed second lane runs only as an evaluation arm until it beats both the single investigator and repeated generalists at matched spend.
- Evidence: Anthropic report (gains on breadth-first, ~15× tokens); Kim et al.; Kapoor et al.; defence A's settling experiment.

## ADR-007 LangGraph as a time-boxed comparison, not a dependency
- Decision: H03b two-day spike. Adopt only if it saves ≥1 engineer-day in a repeated estimate, passes the fault subset and needs no provider state in the portable manifest.
- Evidence: SqliteSaver documented "for development"; replay re-executes downstream nodes; interrupted nodes restart (verification engineering #4).
- Status: Proposed. Disagreement preserved (seat 07 vs 03).

## ADR-008 Two axes: gate verdict and reproduction level
- Decision: keep V4's verdict vocabulary for gates. Add R0–R5, computed only by the controller. Drop Vision §8.6 and §12.2 as quality labels; they become package status labels with named evidence (10 §4).
- Evidence: seat 10; ACM artifact badging terms.

## ADR-009 No "independent" label without a measured catch rate
- Evidence: Zheng et al. (self-preference); seats 01, 10; G1, G4; adjudication §2.

## ADR-010 Outside packages declarative-only in v0.1
- Decision: outside code only as declarative capabilities, or as a read-only, no-network subprocess labelled uncontained. WASI later, with fuel/epoch limits.
- Evidence: seat 05; Peters-Gill et al. (handoff failures); Wasmtime docs (unbounded guest CPU without fuel/epoch).
- Disagreement preserved (seat 07 wants executable extractors in week one).

## ADR-011 Primary endpoint for v0.1 is seeded-error recall at precision ≥ 0.8
- Status: Accepted as a feasibility choice, explicitly not a finding. Seats 04, 08 and 10 dissent. Settling test: E1 and E6 on the same items (11 §4).

## ADR-012 No novelty claim
- Decision: public materials describe Agentigence as applying established invalidation and provenance mechanisms (Doyle 1979; Skyframe; Assay 2026) and measuring them under stochastic verdicts.
- Evidence: [00-decision/record/novelty-report.md](00-decision/record/novelty-report.md).

## ADR-013 Claim verification is the infrastructure slice; deep research is the first product
- Context: external review (2026-12-05) found the first workflow narrower than the original ambition and at risk of becoming the product's definition.
- Decision: `claim-support-brief` validates the runtime on tasks with known answers (weeks 1–8). `deep-research-dossier` is the first research product (v0.2, H13, weeks 9–14) and is on the critical path. Ideation with pilots and computational experiments follow.
- Alternatives: start with deep research (rejected: open-ended outputs cannot validate the infrastructure, and multi-agent value is unmeasured); claim verification only (rejected: abandons the stated goal).
- Consequence: if the infrastructure overruns, cut infrastructure scope before cutting H13.
- Review trigger: H13 cannot start by week 14.

## ADR-014 No capability is removed from the library
- Decision: every original role and engine stays documented with a status (launch, controller function, merged, deferred, catalogue). Writer's Dream and Charismatic Champion are deferred, the latter reframed as public-rubric analysis. Learning Studio, Decision Arena and cross-team collaboration are deferred. Lane roles 10, 11, 12, 16 and 19 are separate packages for the dossier.
- Supersedes: the "Removed" list in the first version of the decision report.
- Constraint kept: workflows activate only what they need; no role runs unless a workflow node names it (V4 §25 test 55).
