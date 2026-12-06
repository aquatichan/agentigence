# Critique G4 · Seats 02 (autonomous scientific research), 09 (computational creativity), 12 (adversarial technical review)

Each lens argues from its own initial memo. No implementation was run by anyone; every gate below is a proposal.

## Seat 02 lens: does a checkable finding change a real decision?

My criterion (seat-02 memo) is a third party's decision that depends on a claim, a clean rerun and an account of failures.

Proposal A
- SERIOUS. The customer question, "which idea merits a two-week prototype", has no ground truth inside the evaluation window. Success is "defensible" per expert assessors (step 3); the prototype outcome that would check the choice arrives after the study ends. Fix: score A on fixtures with a frozen reference answer and treat the prototype recommendation as a secondary, follow-up outcome.
- SERIOUS. "One reproduced calculation" has no replay contract: no second environment, tolerance or named rerunner. Fix: adopt the reproduction-desk bundle (claim, input snapshot, expected statistic, tolerance, cheapest overturning test).

Proposal B
- SERIOUS. The timetable fixture has a gold answer, but no decision hangs on it, and B concedes a parser may win ordinary cases. Fix: keep it as the recovery test; use a disputed computational finding as the quality test.
- SERIOUS. The fault-window qualification is the strongest engineering test offered but measures infrastructure only.

Proposal C
- SERIOUS. The edition-comparison corpus yields checkable answers, and the plan counts every assigned task in the denominator, which is correct. It still needs "independent humans" to prepare reference evidence, plus blinded adjudicators. Fix: restrict the first corpus to items whose reference answer is a byte-range and a number, so a script grades them.
- SERIOUS. Its 5-point lower-bound gate, clustered by source family, will almost certainly read "inconclusive" at a student-sized corpus, so the trial cannot change a decision. Fix: make the primary endpoint something with exact ground truth (seeded-revision invalidation, below).

## Seat 09 lens: ideation cost against reserved pilot slots

My criterion (seat-09 memo) is independently reproduced, decision-changing pilots per dollar, with two pilot slots protected before generation is scaled.

- A alone keeps the Creativity Flourisher. SERIOUS: it would "raise the cap toward 200" on pilot yield per dollar without reserving slots or a chance comparator. With two pilots per brief, 200 candidates means about 1% reach execution, so ranking, rather than breadth, sets yield. Ranking is the weak link: in Si, Hashimoto & Yang (ICLR 2026) AI-idea scores fell significantly more after execution. Fix: reserve one slot for the top feasible candidate and one for a random feasible survivor from a different mechanism cluster.
- A, SERIOUS. "Deduplicate candidates mechanically" repeats V4 §6.1. Embedding distance cannot separate a mechanism change from rephrasing (Si et al., ICLR 2025, §7: about 200 of 4,000 seeds unique per topic, threshold-dependent). That 200 counts survivors, and it says nothing about how many raw candidates to commission. Fix: cluster on intervention, predicted outcome and decisive observation; keep reversible cluster membership.
- B and C, SERIOUS by omission. B has no ideation path. C sends "identify a new research direction" to an unspecified exploratory pass. Yet V4 §0.1 step 6 and §7.1 both require a candidate set. Fix: specify ideation as an optional recipe of 10 candidates from five lenses feeding two reserved pilots; generation above 10 only after the paired test in my memo.
- All three, MINOR. My falsifier (upper bound below 0.10 extra reproduced pilots per brief) cannot resolve on a handful of briefs, so the cap stays near V4 Phase 7's 8–20. Every proposal should state that default.

## Seat 12 lens: kill memo against the strongest proposal

C currently looks strongest: a local SQLite store of typed claims, deterministic checkers, rule-based dispatch, and baselines before engines. It matches most of what my memo kept, so it gets the kill memo.

Kill memo. Reject C as the first build. Its distinctive mechanism, demand-driven selection over a capability index, has nothing to choose among in the prototype: three producers, one domain, and a reviewed template that fixes the root obligations in advance. A fixed four-step workflow produces the same graph, and C's own author rates the chance that adaptive selection beats a tuned workflow as low (seat 06). The second gain, selective revision tracking, is published prior art (Assay 2609.36170; Skyframe; Doyle 1979), and C's own table concedes undeclared reads leave stale conclusions intact. An LLM reader's real read-set cannot be observed. Completeness is relative to obligations a human wrote, so the dominant failure, a missing root, sits outside the machinery. The evaluation needs a versioned corpus, independent human references, blinded adjudicators, five arms at two caps, two ablations and two unaffiliated maintainers. One unfunded student cannot deliver that in 8–12 weeks. "Independent" checkers read the same archived passage, probably through one provider and a shared memo cache. The selector is a bespoke scheduler built without the bake-off E11 requires.

| Point | Grade | Fix |
|---|---|---|
| Adaptive selection untested by the prototype | SERIOUS | Inject exceptions the template cannot predict, or drop the selector and keep the obligation store (C allows this). |
| Invalidation is prior art; LLM read-sets unobservable | SERIOUS | Position as engineering (novelty report). Measure stale-claim recall and needless invalidation on seeded revisions. |
| Missing roots give false completeness | SERIOUS | Label answers "complete relative to declared obligations"; keep the omissions checklist. |
| Evaluation scale | FATAL as specified for the window; ADDRESSABLE if cut | One corpus, script-graded, three arms (strong single agent, fixed workflow, C), one cap. |
| Shared-source and shared-provider "independence" | SERIOUS | See the independence section below. |
| Scheduler without bake-off | ADDRESSABLE | One week against a fixed Python workflow, as B proposes. |
| SDK retries fire beneath the broker | ADDRESSABLE | Anthropic's SDK retries timeouts twice by default; OpenAI's sends no idempotency key (verify/engineering #1, #3a). Set `max_retries=0` in every adapter; this also binds A and B. |

The spec contradictions I raised, checked against each proposal:
- First release (V4 §0.1 vs Vision §19): none says which governs; B and C silently choose portability, A attempts both.
- LLM owns the task graph (invariant 1): B and C fix it with code and rules; A only validates model-proposed edges, leaving planning in the model.
- Natural-language dedup key: C fixes it with typed parameters; A inherits it.
- Cross-family review with one provider: only B says unknown identity cannot satisfy the policy; A's "independently reviewed tier" is unreachable in a one-provider build.
- Framework ban vs E11: only B tests an existing engine, and its own falsifier favours the embedded runner unless Temporal cuts measured repair work. For one local builder, Temporal is SERIOUS overhead.

## Cross-cutting: scope and independence

Scope should be metadata. V4 contradicts itself: §21.2's `scope_plan` runs four passes from global, while §18.3 ablates "no scope metadata". Four layers multiply runs along an already sequential chain, and Kim et al. found every multi-agent variant lost on sequential PlanCraft (−39.1% to −70.0%). The valuable part is the §4.2 drift gate. Store original, evidence and claimed scope on each claim. A deterministic check then rejects claimed scope wider than evidence scope unless a generalization obligation is discharged. Assigning the scope labels remains an LLM judgment and must be marked as one (seat 12). For seat 09, local constraints work better as an ideation lens.

Independence. All three seal peer conclusions and record source overlap, but none says what high overlap does to a label. Sealing stops anchoring; it does nothing about shared search results, one model family, A's cross-run memory or C's memoized reuse. Fixes:
- Separate retrieval-cache namespaces per sealed branch.
- A's disjoint source families, frozen before dispatch.
- Record the provider family.
- Downgrade "independently supported" to "corroborated, correlated sources" above a declared citation-overlap threshold.
- Run a contamination probe: plant one false source and count the branches that adopt it.

## (a) Disagreements

- Seat 02 would test a second blind verifier; seat 12 expects deterministic tools to capture most of its value. Both accept a paired equal-budget test.
- Seat 09 keeps ideation as an optional recipe; seats 11 and 12 postpone the engines. All agree it stays out of the first release default (Vision §19).
- Against seat 06: the group doubts that C's adaptive selector, its headline idea, earns its place in the first build.
- With seat 04: a task pack plus scorecard may be the most valuable deliverable.

## (b) Combinations

Build on C's typed obligation and claim store. Take B's effect identity, reservation and ambiguous-hold rules, run on the embedded SQLite runner. Add A's disjoint source-family dispatch, seat 02's reproduction bundle as the outward artifact, and seat 09's two reserved pilots for any ideation recipe. Make invalidation precision and recall over LLM-verdict dependents the measured distinction (novelty report).

## (c) Ranking

1. C, stripped: obligation store, deterministic checkers, broker, and no adaptive selector until exceptions demand one. It produces script-checkable findings and puts the baselines first, which A does not.
2. B, embedded variant: rigorous effect semantics, but its quality test checks no scientific claim.
3. A: the only home for ideation, but its headline question cannot be graded within the window.

## (d) Open questions

- Do sealed same-family reviewers catch errors deterministic checks miss? Decides whether to pay for a second provider.
- Does invalidation hold when verdicts come from an LLM? If recall is poor, the one candidate distinction disappears.
- Will any unaffiliated author write a package? If not, drop portability claims.
- Can pilot yield be measured on a student budget? If not, the 200 ceiling stays theoretical.
- Can any provider look up an ambiguous call? If not, "reconcile" means hold and charge the reservation.
