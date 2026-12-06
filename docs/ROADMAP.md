# Engineering roadmap

Status of the order below: **proposed** (ADR-019). Until the owner approves it, the spec's order in `spec/docs/14-implementation-plan.md` stands. The two orders share H01–H08, so no work is wasted while the decision is pending.

## Principles

1. A useful research product early. Claim checking is how we test the runtime, not what we ship as the product.
2. Keep every trust property a user can see. Defer the ones only an auditor would see.
3. Each step ends with tests that ran, a completion report and an updated `PROGRESS.md`.
4. Complexity enters when a test or a user needs it. Where possible, the entry criterion is written down before the work starts.

## Dependency graph (proposed)

```mermaid
flowchart LR
  H01[H01 skeleton ✓] --> H02[H02 event store ✓]
  H02 --> SP[Spec patch: ADR-015..018]
  SP --> H04[H04 controller]
  H04 --> H05s[H05-slim broker]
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

## Milestones

| Milestone | Contents | User-visible result | Gate |
|---|---|---|---|
| M0 Foundations ✓ | H01, H02 | `ih init`, `ih doctor`, tamper-evident run log | T-OFF-1 (skeleton form), T-RUN-1/2, T-INV-7 pass |
| M1 Runtime core | Spec patch, H04, H05-slim, H06 | Mock workflows run with crash recovery and budget accounting | T-RUN-3, T-INV-1/2/3/5/6, T-LEASE-1, T-CAN-1, T-BUD-1..3, fault subset K1–K6 × R-b/R-d, T-EV-1..3 |
| M2 First workflow | H07, H07b, H08, H10-slim | `ih run` checks a real draft against its cited sources, live, with a brief and an offline-verifiable bundle | T-BUD-4, T-LOG-1, T-EV-4, T-INJ-1/2, T-REP-1..3, T-BUN-1/2/4, T-PKG-1/3/4 |
| **M3 First research product** | H13-lite | Ask an open question and get a dossier: sources found, evidence map, gap map, counterevidence, with every sentence anchored and "not covered" listed | T-DR-1/2/4/5, coverage receipts, E8 pilot on 10 questions vs a single investigator |
| M4 Evidence it works | H03, H11 | Published rows: checker vs baselines (dev split), fault matrix, lanes vs single investigator | T-EVAL-1..4 |
| M5 Living documents | H09, full H13 | Edit a draft or swap a source, and see exactly which claims went stale | T-CH-1..6, T-DR-3/6/7/8, T-FLOW-1..3 |
| M6 Ecosystem | H12, then the v0.2 package work | An outside author swaps a variant by lockfile only | T-SWAP-1/2, T-PKG-2/5 |

Deferred with entry criteria (unchanged from the spec unless noted): Temporal, adaptive selector, sealed second lane, ideation, computational claims (v0.3), in-toto/RO-Crate (v0.2, ADR-019), full 32-cell matrix (when an adapter declares dedup or lookup), per-task worker processes (when executable outside packages are admitted), hosted Hub/Arena.

## Owner-dependent tasks (cannot be done by code)

- Run the cross-family review packet in a non-Anthropic model, or provide an API key for one (gate before H04 per docs/19 §8).
- A GitHub repository for the code (none exists yet).
- H03: a second person spot-checks 20% of task-pack labels.
- M3/M4: two domain readers build reference evidence lists for 10 pilot questions.
- E1 decision rule: pick a reachable rule before pre-registration (ASSESSMENT D9).
- M6: recruit 5 outside developers on at least 2 operating systems.
