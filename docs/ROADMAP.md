# Engineering roadmap

Status of the order below: **accepted** by the owner on 2026-12-06 (ADR-019). It replaces the order in `spec/docs/14-implementation-plan.md`.

## Principles

1. A useful research product early. Claim checking is how we test the runtime, not what we ship as the product.
2. Keep every trust property a user can see. Defer the ones only an auditor would see.
3. Each step ends with tests that ran, a completion report and an updated `PROGRESS.md`.
4. Complexity enters when a test or a user needs it. Where possible, the entry criterion is written down before the work starts.

## Dependency graph

```mermaid
flowchart LR
  H01[H01 skeleton ✓] --> H02[H02 event store ✓]
  H02 --> SP[Spec patch: ADR-015..018]
  SP --> H04[H04 controller ✓]
  H04 --> G1{{G1 effect recovery ADR}}
  G1 --> H05s[H05-slim broker]
  H04 --> H06[H06 ledger, checks, gates, R0-R2]
  H05s --> H07[H07 provider adapters]
  H05s --> H07b[H07b retrieval: scholarly APIs, web search, pinned extraction]
  H06 --> H08[H08 launch roles + claim-support-brief E2E]
  H07 --> H08
  H07b --> H08
  H08 --> H10s[H10-slim render + bundle.json + verify]
  H10s --> H13L[H13-lite deep-research dossier: literature + negative lanes]
  H01 --> H03[H03 task pack dev split]
  H13L --> H11[H11 eval: E2 in CI, E1 dev, E8 pilot]
  H03 --> H11
  H11 --> H09[H09 invalidation + correction CLI]
  H09 --> H13F[H13 full lanes, taint, T-DR-1..8]
  H13F --> H12[H12 outside-author swap kit]
```

## Specification gates (ADR-021)

The external cross-family review (2026-12-06) found no FATAL point. It required five areas to be specified before the components that depend on them are built. A handoff does not start coding until its gates are written as an ADR or spec section with named tests. Details: `reviews/2026-12-06-cross-family-triage.md`.

| Gate | What must be specified | Blocks | Status |
|---|---|---|---|
| G1 | Effect recovery table for every crash state, reservation reuse, UNRESOLVABLE consequences, revision fencing | H05 | Met: ADR-023 |
| G2 | Gate → export dependency, PARTIAL rendering, scope comparison, atomic invalidation, gap-claim freshness | H06, H07b, H09, H10-slim | H06 part met: ADR-025. Freshness met: ADR-028 (H07b). Export classes met in H10-slim (ADR-030). Invalidation (H09) open |
| G3 | R0–R2 predicates with conformance fixtures, reviewer evidence packet, export classes, debug logging | H06, H08, H10-slim | H06 part met: ADR-024. Reviewer packet met in H08 (ADR-029 §5). Export classes and debug logging met in H10-slim (ADR-030 §3, §8) |
| G4 | Benchmark pre-registration: E1 rule, abstentions, paired clustered contrasts, E3/E5/E8 fixes | H03 freeze, H11 | E1 two-tier rule, abstentions, cap vs spend, clustering: ADR-026. Δ = 20 points, pack ≈ 210 claims (owner, 2026-12-06). E3/E5/E8 open |
| G5 | Brief roles and bindings, H13-lite minimum dependencies, the claims each milestone licenses | H08, H13-lite | Milestone table done; roles and bindings met in H08 (ADR-029 §1). H13-lite dependencies open |

## Milestones

| Milestone | Contents | User-visible result | Gate | Claims it licenses (ADR-021) |
|---|---|---|---|---|
| M0 Foundations ✓ | H01, H02 | `ih init`, `ih doctor`, tamper-evident run log | T-OFF-1 (skeleton form), T-RUN-1/2, T-INV-7 pass | Runtime records are tamper-evident |
| M1 Runtime core | Spec patch, H04, H05-slim, H06 | Mock workflows run with crash recovery and budget accounting | T-RUN-3, T-INV-1/2/3/5/6, T-LEASE-1, T-CAN-1, T-BUD-1..3, fault subset K1–K6 × R-b/R-d, T-EV-1..3 | Crash recovery and budget accounting conform to the fault subset |
| M2 First workflow | H07, H07b, H08, H10-slim | `ih run` checks a real draft against its cited sources, live, with a brief and an offline-verifiable bundle | T-BUD-4, T-LOG-1, T-EV-4, T-INJ-1/2, T-REP-1..3, T-BUN-1/2/4, T-PKG-1/3/4 | Infrastructure conformance only: the checker finds seeded defects. **Not** that it is a better research product |
| **M3 First research product** | H13-lite | Ask an open question and get a dossier: sources found, evidence map, gap map, counterevidence, with every sentence anchored and "not covered" listed. One human-approved follow-up slot lets the run chase a decisive contradiction (ADR-021) | T-DR-1/2/4/5, coverage receipts, E8 pilot on 10 questions vs a single investigator | Pilot evidence on usefulness vs a single investigator, and frozen plan vs follow-up slot. No confirmatory claim |
| M4 Evidence it works | H03, H11 | Published rows: checker vs baselines (dev split), fault matrix, lanes vs single investigator | T-EVAL-1..4 | Dev-split comparisons against both baselines, under the G4 rules. On the holdout: Tier 1 licenses "beats a single prompt on seeded defects"; only Tier 2 licenses "useful checker" (ADR-026) |
| M5 Living documents | H09, full H13 | Edit a draft or swap a source, and see exactly which claims went stale | T-CH-1..6, T-DR-3/6/7/8, T-FLOW-1..3 | Selective invalidation precision/recall, plus gap-claim freshness |
| M6 Ecosystem | H12, then the v0.2 package work | An outside author swaps a variant by lockfile only | T-SWAP-1/2, T-PKG-2/5 | Portability of the contract to an outside author. Claim gate only: the first release does not wait for M6, but nothing may be called portable until it passes (owner decision, ADR-026) |

Deferred with entry criteria (unchanged from the spec unless noted): Temporal, adaptive selector, sealed second lane, ideation, computational claims (v0.3), in-toto/RO-Crate (v0.2, ADR-019), full 32-cell matrix (when an adapter declares dedup or lookup), per-task worker processes (when executable outside packages are admitted), hosted Hub/Arena.

## Owner-dependent tasks (cannot be done by code)

- ~~Cross-family review~~ done 2026-12-06 (ADR-021).
- ~~GitHub repository~~ done: github.com/aquatichan/agentigence.
- ~~Decide whether M6 gates the first release~~: decided 2026-12-06, claim gate only (ADR-026).
- ~~Approve the Tier 2 margin~~: Δ = 20 points, pack ≈ 210 claims over ≥12 families (ADR-026).
- H03: a second person spot-checks 20% of task-pack labels.
- M3/M4: two domain readers build reference evidence lists for 10 pilot questions.
- E1 decision rule and the G4 pre-registration: sign off before the H03 split freezes (ASSESSMENT D9, D12).
- M6: recruit 5 outside developers on at least 2 operating systems.
