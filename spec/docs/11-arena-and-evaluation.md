# Benchmarking and Arena specification

The Vision §8 calls the Arena the differentiator. The council found it was scheduled last (V4 Phase 8), and seat 12 rated that FATAL as specified. Here evaluation starts in week 1, runs locally, and exports to Inspect AI instead of building a custom evaluation runtime. Formats: [eval-suite](../schemas/eval-suite.schema.json) and [eval-result](../schemas/eval-result.schema.json). Example: [../examples/instances/eval-suite.example.json](../examples/instances/eval-suite.example.json).

## 1. Principles (Vision §8.1, kept, with additions)

Same tasks, pinned dated model snapshots and equal per-task budgets across arms. Every assigned task counts, including aborts, over-budget runs and abstentions. Outages are recorded separately and rerun symmetrically. Raw per-task rows are always published; aggregates never appear alone. A plan digest is pre-registered before any run on the holdout. Splits are made by source family. The answer key is held by a custodian and is not reachable through retrieval. Variants never reuse stored parent scores (both run in one batch). A single score is never presented as universal quality.

## 2. What sample sizes can and cannot show (computed; normal approximation for paired binary outcomes, 80% power, two-sided 95%)

Tasks needed for the **lower** 95% bound of the paired gain to exceed 5 points:

| Discordance (share of tasks where arms differ) | true gain 10 pts | 15 pts | 20 pts | 30 pts |
|---|---|---|---|---|
| 15% | 440 | 100 | (gain cannot exceed discordance) | — |
| 25% | 754 | 179 | 73 | (gain cannot exceed discordance) |
| 35% | 1,067 | 257 | 108 | 33 |

At 25% discordance, 20 tasks cannot detect any gain that is possible: the formula gives about 30 points, which exceeds the 25-point ceiling (a paired gain can never exceed discordance). 40 tasks detect about 24 points, 60 about 21, 120 about 17. (Corrected 2026-12-06 after the cross-family review; ADR-022 in the implementation repo.) The discordance rates are assumptions; a pilot measures them. These figures were first computed by critic G1, reproduced by the adjudicator, and recomputed for this document (see the audit report). Consequence: **v0.x makes no confirmatory claim that multi-agent configurations beat a single agent.** The quality comparison is a pilot that measures discordance and calibrates graders. Confirmatory claims are reserved for endpoints that are measured in counts or have large per-task samples (§4).

## 3. Task pack v0.1 (`claim-support-seeded`)

- 40–60 claims drawn from public open-access papers and specifications with redistribution rights, grouped into ≥8 source families.
- Errors seeded by construction: fabricated citation; misattributed source; number mismatch; unit mismatch; wrong edition or date; scope inflation (claimed population or time wider than the evidence); omitted contradictory passage; one planted false source per family. About half the claims stay sound.
- Gold labels are per-claim support status plus decisive locator. Labels are created by construction and spot-checked by a second human on 20%. Disagreements are adjudicated and recorded.
- Split by source family into development and holdout. The holdout is frozen and its digest is pre-registered.
- Exported as Inspect tasks (`ih eval export-inspect`) with `sandbox_agent_bridge()` and an explicit `network_mode`.

Seat 02's objection is recorded: planted defects reward teams that anticipate the author's mistakes. From the second cohort onward, naturally disputed claims brought by outside users are added as a separate stratum.

## 4. Experiments

### 4.1 E1 Checker value (primary for v0.1; seat 11's H1)

Arms at an equal per-claim cost cap: (a) a single prompt with the draft and sources; (b) one tool-using agent with the deterministic checks available; (c) `claim-support-brief`. Primary endpoint: recall of seeded unsupported claims, paired per claim across arms, clustered by source family (paired family bootstrap), with a precision guardrail of at least 0.8. Every assigned claim counts: an abstention, abort, over-cap stop or `not_checked` is "not flagged". The cap is fixed from the development split; cost criteria use realised spend. Decision, in two tiers (owner decision 2026-12-06; ADR-026 in the implementation repo): **Tier 1 (infrastructure milestone)**: the paired recall gain of (c) over (a) has a 95% lower bound above 0, at precision ≥ 0.8, realised cost ≤ 2× (a), and an abstention/abort rate ≤ 25%. **Tier 2 (useful product)**: Tier 1, plus a gain over (b) of at least Δ with a 95% lower bound above 0, precision within 0.05 of (b), and realised cost ≤ 1.5× (b). Δ and the holdout size are fixed before the holdout is frozen. If Tier 1 fails, publish the negative result and treat the product as a prompt. The endpoint choice is contested (decision report §8, item 2). Secondary endpoints: seat 04's acceptable-brief rate, seat 10's share of claims ≥R3 judged correct, cost per correct claim, p50/p95 latency, and human correction time.

### 4.2 E2 Infrastructure fault matrix (counts, not samples)

Kill points × receivers (mock with dedup on and off, mock with lookup, mock without). Score with independent receiver counters: duplicate effects, false success, wrong debit, unauthorized publication, stale result committed. Pass = zero in every cell. One-rule ablations: drop each broker rule in turn and keep only rules whose removal produces a failure (defence B's settling experiment). Details in [15-acceptance-tests.md §3](15-acceptance-tests.md).

### 4.3 E3 Invalidation (the one measurable residual from the novelty check)

On tasks with declared dependency graphs, mutate one input at a time (source byte, source edition, package digest, scorer version, policy, grant). Ground truth is the set of declared descendants. Separately, re-run the LLM verdicts k = 3 times on unchanged inputs to measure verdict noise. Metrics: stale recall (target ≥ 0.95), needless invalidation (target ≤ 0.20), re-verification cost against a full rerun. Every bundle reports "complete for brokered inputs only".

### 4.4 E4 Reviewer catch rate (gates any "independent" label)

Withheld-fact fixtures: claims whose decisive contradicting fact sits in a source that the executor did not see but the reviewer can retrieve. The catch rate is measured per reviewer configuration (same family/different family × fresh/continuing). It is stored in `review.independence.measured_catch_rate`.

### 4.5 E5 Sealed lane (ADR-006)

Arms at matched spend: single investigator with deterministic checks; primary plus sealed second lane on a disjoint family; repeated generalists with the same merger (Kapoor et al.). One pre-registered primary contrast (sealed lane vs the better of the other two). Exploratory only until the discordance measured in E1 makes a powered test feasible.

### 4.6 E6 Human error-catching (seat 08)

Twelve intended users in a counterbalanced within-person pilot: report-plus-ledger baseline vs the claim view with the correction CLI, on matched datasets with identical model outputs. Unaided judgments are collected first on a matched subset. Reported separately: sound recommendations adopted, erroneous ones resisted, all-item final accuracy, time from discovery to confirmed correction, and abandoned tasks. Provisional advance criteria: 15-point reduction in erroneous acceptances, at most a 5-point fall in sound adoptions, shorter median correction time, and zero stale claims exportable as current.

### 4.7 E7 Outside-author swap

[10-package-development.md §7](10-package-development.md). Thresholds in [15-acceptance-tests.md §6](15-acceptance-tests.md).

### 4.8 E8 Deep-research lanes vs single investigator (v0.2)

Held-out research questions, each with a reference evidence list built by two domain readers before any run (decisive sources, key findings, known counterevidence). Arms at equal total budget: one investigator with all tools, and `deep-research-dossier` with its four default lanes (global, domain, literature, negative evidence). Primary: recall of reference decisive sources and findings, clustered by question. Secondary: material errors per dossier, uncovered scope, cost, wall time. Start with 10–15 questions as a pilot to measure discordance, then size the confirmatory set using §2. If the lanes do not beat the single investigator, keep the dossier format and run one investigator.

## 5. Analysis rules

Paired by task. Repeats are averaged within a task. Tasks are clustered by source family (cluster bootstrap, 10,000 resamples, seed recorded). Multiplicity: Holm correction across pre-registered primary contrasts; everything else is labelled exploratory. Inconclusive results keep the simpler configuration. Subgroup findings are new hypotheses for a new holdout. Report actual spend, tokens, wall time, retries, cache use and human minutes per arm.

## 6. Assurance labels for results

`contributor_reported` (the author ran it), `locally_reproduced` (the maintainer re-ran it from the bundle), `independently_reproduced` (a different principal re-ran it and signed). Platform-run labels wait for a hosted Arena. No label claims correctness. Ratings stay separate from benchmark results (Vision §9.4).

## 7. Public Arena (deferred)

Entry criteria in the decision report §7. Design constraints carried forward: separate comparisons by capability, domain, budget tier and model; hidden holdouts held by a custodian other than package authors; anti-gaming via rotation of seeded items; no global leaderboard.

## 8. Pilot plan (written directly; ARIS `experiment-plan` not run, see the execution log)

| Week | Run | Output | Decision it feeds |
|---|---|---|---|
| 1–2 | Build the task pack, freeze the holdout, register the plan digest | `suite.json`, plan digest | — |
| 3 | E2 on mock receivers | fault matrix | Which broker rules stay |
| 5 | E1 development split, 3 arms × k=3 | discordance, grader agreement | Holdout size; whether E1's decision rule is reachable |
| 6 | E3 mutations | stale recall, needless rate, cost | Keep or drop invalidation as a feature claim |
| 7 | E1 holdout (one shot) | decision per §4.1 | Release v0.1 messaging |
| 8–12 | E7, E4, then E6 if users are recruited | swap report, catch rates | Portability claim; "independent" labels |
| 9–14 | Build deep-research-dossier (H13); E8 pilot | lane vs single-investigator recall | Lane default for the first research product |
