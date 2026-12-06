# Research, ideation, novelty, feasibility and experimental workflows

Graphs are machine-readable in [../workflows/](../workflows/) and validate against [../schemas/workflow.schema.json](../schemas/workflow.schema.json). Graphs are fixed at compile time. Models cannot add nodes or edges (master architecture I1, I10).

| Workflow | Release | Purpose |
|---|---|---|
| [claim-support-brief](../workflows/claim-support-brief.workflow.json) | v0.1 | Check claims in a draft against pinned cited sources |
| [claim-support-brief-sealed-lane](../workflows/sealed-lane-variant.workflow.json) | v0.1 evaluation arm only | Same, with a sealed blind lane on a disjoint source family at equal total budget |
| [deep-research-dossier](../workflows/deep-research-dossier.workflow.json) | v0.2 (first research product) | Answer an open research question: multi-scope landscape, evidence synthesis, gap map, counterexamples, claim-verified dossier |
| [computational-claim-check](../workflows/computational-claim-check.workflow.json) | v0.3 draft | Clean replay of one computational claim against a sealed tolerance (seat 02's "reproduction desk") |
| [ideation-novelty](../workflows/ideation-novelty.workflow.json) | v0.2 draft | Gap-driven ideation with five lenses, deduplication, novelty dossier and two reserved pilots |

## 1. claim-support-brief (v0.1)

```mermaid
flowchart TD
  S[snapshot_sources<br/>deterministic] --> E[extract_claims<br/>intake_analyst]
  D[input: draft] --> E
  E --> A{{approve_obligations<br/>human}}
  A --> L[locate_passages<br/>investigator]
  S --> L
  L --> K[deterministic_checks<br/>source id, span bytes, numbers, units]
  K --> R[semantic_support<br/>evidence_auditor, zero-context]
  K --> X[counterexamples<br/>counterexample_reviewer]
  R --> J((join_evidence))
  X --> J
  J --> G1{evidence_gate}
  J --> P[propose_resolutions<br/>adjudicator]
  P --> W[render_brief<br/>report_writer]
  W --> AC[anchor_check<br/>deterministic]
  AC --> G2{export_gate}
```

### Handoffs

| From → To | Payload (artifact) | Contract | Failure behaviour |
|---|---|---|---|
| input → snapshot_sources | source list (DOIs, URLs, files) | `source-list.v1` | Unresolvable source → `existence_check=not_found`; its claims become `not_checked` |
| snapshot_sources → extract_claims | source records with digests | [source](../schemas/source.schema.json) | — |
| extract_claims → approve_obligations | proposed obligations, one per material claim | [obligation](../schemas/obligation.schema.json), `status=proposed_pending_approval` | Human edits, rejects or approves; nothing is dispatched before approval |
| approve_obligations → locate_passages | approved obligations, parallel over claims (concurrency 3) | `passage_supports_claim` parameters | Per-obligation failure → `unmet`, run continues |
| locate_passages → deterministic_checks | typed results with locators | locator schema | Locator bytes mismatch → result discarded, objection `citation` opened |
| deterministic_checks → semantic_support, counterexamples | passages that passed the byte check, plus claim text | review artifacts | Semantic reader returns an artifact, never a gate decision |
| join_evidence → evidence_gate | all reviews and objections for current claims | `brief.v1` policy | REVIEW_UNAVAILABLE blocks the gate; the run ends PARTIAL |
| join_evidence → propose_resolutions | open objections | proposed resolutions | Proposals only; the human applies them with `ih claim narrow/unresolve` |
| propose_resolutions → render_brief | ledger snapshot of current claims | anchored markdown | — |
| render_brief → anchor_check | brief | every factual sentence has an anchor; no STALE claim rendered as current | Fail → export refused |

Parallel branches: `semantic_support` and `counterexamples` run in parallel with independent contexts. Neither sees the other's output before the join.

Gate policy `brief.v1`: deterministic checks PASS for every claim marked `supported`. A semantic review exists for each checked claim. No claim is `supported` while it has an open `counterexample` objection with evidence. `not_checked` claims are allowed but are listed.

Completion: see the JSON `completion` field. Brief contents (A's brief content plus seat 08's view): claim, scope, decisive passage in context, source version, strongest recorded objection, checks run, and a "Not checked" section. The header states "complete for brokered inputs only".

## 2a. deep-research-dossier (v0.2; the first research product)

This is the workflow the original specifications were aiming at (V4 §7.1 research discovery; Vision §7.1 Scientific Discovery, first half). It reuses everything `claim-support-brief` builds: the ledger, broker, deterministic checks, semantic reader, counterexamples, adjudication and the anchored renderer. It adds independent breadth on the front. Breadth-first search over separable source families is where published evidence favours parallel workers (Anthropic research system; Kim et al. on decomposable tasks), so its lanes run in parallel by design, not as an evaluation arm.

```mermaid
flowchart TD
  Q[question + constraints] --> SP[scope_plan<br/>intake_analyst]
  SP --> AP{{approve_plan<br/>human edits lanes, scopes, sources}}
  AP --> LG[lane_global<br/>global_intelligence_scout]
  AP --> LD[lane_domain<br/>domain_cartographer]
  AP --> LL[lane_local<br/>local_context_analyst]
  AP --> LT[lane_literature<br/>literature_archaeologist]
  AP --> LN[lane_negative<br/>negative_evidence_hunter]
  AP --> LH[lane_hyperlocal<br/>hyperlocal_signal_analyst, optional]
  LG & LD & LL & LT & LN & LH --> SD[snapshot_and_dedup<br/>deterministic, coverage receipts]
  SD --> G0{coverage_gate}
  SD --> EM[synthesize_evidence_map]
  EM --> GM[gap_map]
  EM & GM --> DC[deterministic_checks]
  DC --> SS[semantic_support] & CX[counterexamples]
  SS & CX --> J((join_review)) --> G1{evidence_gate}
  J --> PR[propose_resolutions] --> RD[render_dossier] --> AC[anchor_check] --> G2{export_gate}
```

| From → To | Payload | Failure behaviour |
|---|---|---|
| question → scope_plan | question, constraints, optional seed sources | — |
| scope_plan → approve_plan | proposed lanes, each with scope `{level, subject, time_window}`, source families, budget share, stop rule; root obligations | The human enables or disables the predefined lanes and edits their scope and sources; nothing runs before approval. A lane that does not exist in this workflow version cannot be added at run time: that requires a new workflow version (I1) |
| approve_plan → lanes (parallel, sealed) | one lane obligation each, disjoint source families, separate retrieval caches | A lane that fails ends `partial` or `failed` with a coverage receipt; the run continues |
| lanes → snapshot_and_dedup | sources with locators, candidate findings, negative-search receipts (query, corpus, date) | Duplicate sources canonicalised to one primary record; agreement through a shared source is marked shared, not corroboration |
| snapshot_and_dedup → coverage_gate | coverage receipts per lane: planned, completed, partial, failed, uncovered | ERROR only if no lane completed; uncovered scopes become "Not covered" in the dossier |
| → synthesize_evidence_map | deduplicated findings with locators | Each finding becomes an atomic claim with claimed and evidence scope |
| → gap_map | evidence map | Each gap states what is missing, the closest prior work found, and the search that failed to find it; a gap is a claim and is checked like one |
| → deterministic_checks → semantic_support, counterexamples | as in claim-support-brief | as in claim-support-brief |
| → render_dossier | current claims, gaps, objections, coverage | Sections: answer; evidence map by scope; gaps; strongest counterevidence; unresolved; not covered; not checked |

Scope is metadata here as everywhere (ADR-003). The four V4 scopes appear as predefined, optional lanes the human enables at plan approval, not as forced passes:

| Lane | Scope level | Default | Covers |
|---|---|---|---|
| lane_global | global | on | worldwide field, policy, institutions |
| lane_domain | domain | on | discipline, methods, open problems |
| lane_literature | domain (scholarly sources) | on | papers, theses, standards, patents |
| lane_negative | any | on | null results, failed approaches, contradictions |
| lane_local | local | off | a region, institution, organisation or team |
| lane_hyperlocal | hyperlocal | off | artifacts the user supplies: files, code, data, observations |

Disabled lanes end SKIPPED with reason and appear under "Not covered". The local lane does not run at hyperlocal scope: hyperlocal work reads user-supplied artifacts rather than searching, so it has its own lane, role (13) and source family.

Evaluation (E8, [11-arena-and-evaluation.md §4.8](11-arena-and-evaluation.md)): the four default lanes against one investigator with the same tools and total budget, on held-out questions with expert-built reference evidence lists. Primary measure: recall of reference decisive sources and findings at equal cost. Secondary: material errors in the dossier, uncovered scope, cost and time. If the single investigator matches the lanes, the lanes collapse to one configurable investigator, and the dossier format stays.

Open-ended outputs are harder to grade than seeded claims. That is why this workflow comes second: the runtime it depends on is validated first on tasks with known answers.

## 2. Sealed-lane arm (evaluation only)

The same graph with `locate_passages_blind` on a disjoint source family, each locator node at half budget. It is promoted to default only under ADR-006: it must beat both the single investigator and repeated generalists with the same merger on the frozen pack.

## 3. computational-claim-check (v0.3 draft)

The contributor supplies the claim, input snapshot, analysis code, expected statistic, numerical tolerance and the cheapest test that would overturn the claim (seat 02). Nodes: `seal_contract` (an [experiment](../schemas/experiment.schema.json) contract hashed before any run) → `clean_replay` (CPU container, no network, resource limits) → `compare_tolerance` → `integrity_audit` (zero-context methodology auditor) → `result_to_claim` → `render`. A deterministic recomputation over the stored outputs that reproduces the reported value exactly gives R2. Fresh re-executions (`clean_replay`), k ≥ 3, within the sealed tolerance give R3; a single replay is R3 evidence with k = 1, not R2 (corrected 2026-12-06, ADR-024 in the implementation repo). Another principal running the bundle gives R4. First domain: a CPU-only analysis where an incorrect unit conversion produces a plausible plot. The fixture set includes a valid alternative implementation, to expose graders that match reference code.

## 4. ideation-novelty (v0.2 draft; former Creativity Flourisher)

```mermaid
flowchart LR
  L[landscape] --> F{{freeze lenses<br/>human}}
  F --> L1[lens 1] & L2[lens 2] & L3[lens 3] & L4[lens 4] & L5[lens 5]
  L1 & L2 & L3 & L4 & L5 --> C[cluster<br/>deterministic + reversible]
  C --> FS[feasibility screen] --> ND[novelty dossier] --> SP[select pilots]
  SP --> PT[pilot: top feasible]
  SP --> PR[pilot: random feasible survivor<br/>from a different cluster]
  PT & PR --> RC[result-to-claim]
```

Defaults (seat 09): 5 frozen lenses × 2 candidates = 10 candidate records. 10 is the starting default, not a ceiling. V4's 200 remains the configured maximum (`max_candidates`, user-settable), and the paired test below decides whether larger defaults pay for themselves. Clustering is by proposed intervention, predicted outcome and decisive observation. Original records and cluster membership are kept so a reviewer can reverse false merges. Each finalist names its nearest prior work, an accessible dataset, a comparator and an affordable decisive observation. Two pilot slots are reserved before generation. Reported counts per brief: selected, attempted, executable, informative and reproduced, with both attempted slots and all assigned slots as denominators.

Raising the cap toward V4's 200: run a paired study on unseen briefs comparing (a) one tool-equipped model producing 10, (b) five lens passes producing 10, (c) the lens procedure allowed 40, all at a fixed total cost. Pre-registered threshold: one extra independently reproduced informative pilot per ten briefs. If the paired upper 95% bound on incremental yield is below 0.10 per brief, the expansion is abandoned for that distribution. An interval spanning 0.10 leaves the default unchanged. The threshold is a design choice awaiting calibration. The arithmetic behind it: with 2 pilots, about 1% of 200 candidates reach execution, so ranking quality dominates yield.

Novelty is never asserted. The dossier status is `unchecked`, `unresolved` (thin search), `overlap_found` or `no_overlap_found_within_search`, with the search's corpus, date and strategy.

## 5. Feasibility

Feasibility screening is an obligation (`screen_feasibility`) whose result must contain a cost range checked against measured throughput, required data access and a stated blocker. It cannot output a single "feasible" boolean without these fields.

## 6. Human-change routing (former Manual Pipeliner)

Any human input becomes a [change request](../schemas/change-request.schema.json). Severity is computed from the structural diff. S0: no task changes. S1: new obligations. S2: modified inputs to existing tasks. S3: a changed acceptance policy or budget. S4: a changed grant, destination or permission. S3 and S4 wait for approval. Impact (stale claims, reopened tasks, estimated rework) is shown before applying. Completed unaffected tasks are untouched (acceptance tests T-CH-1…4).
