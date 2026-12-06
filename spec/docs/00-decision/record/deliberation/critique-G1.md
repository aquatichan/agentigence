# Critique G1 · Seats 01 (multi-agent systems), 04 (evaluation), 10 (methodology and reproducibility)

Status: same-family critique (Anthropic model, as were the proposals' verification and novelty runs per aris_log.md). PROVISIONAL under V4 §7.3. No implementation has been run.

One calculation anchors the sample-size points below. I computed it for this critique with a normal approximation for paired binary task outcomes, at 80% power and a two-sided 95% interval (run_b58hfpkynp749jbyj1dg9x41m3). The discordance rates of 15–35% are my assumptions, not observations. Results: if the true gain equals the 5-point margin, the "lower bound above five points" gate used by A, C and seat 04 passes 2.5% of the time. At an assumed 25% discordance, a true 15-point gain needs about 179 tasks to clear that gate. With 60 tasks it needs a true gain of about 21 points, and with 40 tasks about 24 points. Averaging three trials per dossier lowers variance somewhat, so these figures are conservative, but the dossier remains the unit. Kim et al.'s Finance Agent jump (34.9% to 63.1%) is that large. Their PlanCraft result runs the other way (every MAS variant −39.1% to −70.0%, verify/papers.md #2).

## Proposal A

Seat 01 lens.
- SERIOUS. Retaining all 55 definitions as a "catalogue" contradicts seat 01's own memo: dormant roles still carry interface, conformance and compatibility costs, and none has yet survived replacement by a generalist. Fix: drop the catalogue from the deliverable. A role becomes a package only after it passes its own held-out ablation (A §Experiment 5).
- SERIOUS. The first customer job ("which idea merits a two-week prototype") is mostly sequential: novelty, then feasibility, then decision. Kim et al. found coordination losses on sequential planning. A's own text says the narrower and more sequential the task, the weaker its case. Fix: pick a task with separable source families, or accept that the likely result is "single investigator wins".

Seat 04 lens.
- FATAL at the stated scale. The endpoint is a "defensible recommendation" judged by domain experts. Agreement on that endpoint is unmeasured, and low agreement raises discordance, which raises N. Five to six arms plus four ablations multiply the comparisons. One student cannot recruit experts to label roughly 180 dossiers. Fix: two arms for confirmation (fixed workflow against conditional specialists), with every other arm exploratory, and a task family that has a gold answer.
- SERIOUS. A builds a Local Arena in the first increment. Seat 04 asked to defer an Agentigence-specific evaluation runtime and use Inspect. Fix: ship the task pack as Inspect tasks using `sandbox_agent_bridge` (the in-process `agent_bridge` is unsafe, verify/engineering.md #10).

Seat 10 lens.
- SERIOUS. A's "fresh auditor" for the independently reviewed tier has no validation. Fresh context on the same model inherits the same priors. Zheng et al. measured self-enhancement bias. A records reviewer identity only "where available". Fix: never label output "independently reviewed" without a measured catch rate on withheld-fact fixtures (seat 01's method).
- MINOR. "One reproduced calculation" and "hashes allow exact playback" mix R1, R2 and R3 without naming them or setting a tolerance. Fix: adopt the R0–R5 ladder, computed by the controller.

## Proposal B

Seat 01 lens.
- MINOR. B is honest that extra investigators must earn their cost. It barely tests multi-agent value at all, since its split investigator/reviewer arm is the only team arm. That is acceptable, but B cannot then claim anything about the specialist library.

Seat 04 lens.
- SERIOUS, toward B's strength. The timetable fixture has a gold answer, and GTFS-style feeds permit many tasks cheaply. That is the only quality design among the three that plausibly reaches about 180 tasks. The risk is a ceiling: B predicts the deterministic parser wins ordinary cases, so the agent arms compete only on the exception stratum, which may be small. Fix: size the exception-heavy stratum from a pilot before committing.
- SERIOUS. The workload is far from the product claim of research quality. A win on timetables says little about research briefs. Fix: label it explicitly as a harness and broker qualification. Do not report it as evidence of research quality.

Seat 10 lens.
- SERIOUS. Operational qualification (fault injection, receiver counters, duplicate effects) is the best-specified falsifiable test in any proposal. Outcomes are counts, not judgments, so small N suffices. But Temporal is the wrong first dependency for one part-time developer. B's own falsifier favours the embedded runner if repair work is equal. Fix: run the fault matrix on a fixed Python and SQLite runner first. Add Temporal only if a long-wait workload appears.
- MINOR. B separates replay from live investigation (R2 vs R3) but declares no rerun tolerance. Thinking Machines measured 80 distinct completions in 1,000 temperature-0 samples (seat 10), so R3 must be defined on task-level metrics over k repeats, not on outputs.

## Proposal C

Seat 01 lens.
- SERIOUS. "Adaptive selection" is mostly a deterministic scheduler ordered by mandatory status, readiness, age and cost. A single tool-using agent also "recruits late" when it calls a cross-reference tool. Under matched budgets, the comparison of the blackboard with "one model plus deterministic checklist" will probably isolate the checkers, not the selector. C's author (seat 06) gives low confidence here. Fix: ablate the selector with the same checkers held constant, and expect a null.
- MINOR. Obligation-level dispatch separates package interchangeability from epistemic gain more cleanly than A's roles do. Seat 01 required both tests.

Seat 04 lens.
- SERIOUS. Gate 1 (more than 5 points on exception-heavy tasks) has the sample-size problem above, and the corpus of public specifications with injected annexes must be built and adjudicated by "independent humans". Fix: treat gate 1 as exploratory and make gate 2 primary.
- Gate 2 is C's strongest feature: rerun savings above 25% with quality loss under 2 points on revision tasks. Mutating one source and counting stale claims missed and claims needlessly invalidated is deterministic and cheap, and it is exactly the residual delta the novelty report names. The report also says the mechanism is prior art (Assay, Doyle 1979, Skyframe). Fix: frame the claim as measurement, not invention.

Seat 10 lens.
- SERIOUS. Define stale-recall ground truth by declared input dependency, not by whether a re-verified LLM verdict flips. A rerun verdict can change with no input change, which would score as a false "needless invalidation". Skyframe does not track undeclared reads (verify/engineering.md #18), and C admits undeclared reads leave conclusions intact. Fix: fixture sources with known descendant sets, plus k repeated re-verifications to estimate verdict noise separately.
- MINOR. "Weaker reproducibility labels" for mutable endpoints are undefined. Map them to R levels.

## (a) Disagreements

Seat 01's lens now departs from Proposal A, its own author's, on catalogue retention and on the first task. Seat 04 and seat 10 disagree on the primary endpoint. Seat 04 counts acceptable briefs. Seat 10 counts the share of claims at R3 or above judged correct. The second excludes everything below R3 and so favours systems that produce fewer, re-executable claims. Seat 10 also concedes that its own falsifier is infeasible: equivalence within ±5 points needs a sample of the same order as the margin gates above. Against seat 04's original memo, a 20-dossier pilot can detect only effects above roughly 30 points under these assumptions. It calibrates graders and nothing more, which seat 04 already said, but the proposals cite "pilot then power" as if confirmation were in reach. All three lenses agree with seat 12 that moving the value test forward is mandatory, and all three proposals do it.

## (b) Combine

Use C's obligation as the package unit. Pair it with B's effect-broker steps 1–5 on an embedded SQLite runner rather than Temporal. Have the controller compute seat 10's R-levels. Take A's baseline list, especially the repeated generalist with the same merger (Kapoor et al.). Build gold-answer corpora in the style of B's timetables and C's spec editions, and export them as an Inspect task pack (seat 04). Make C's revision-invalidation test the headline measurable claim.

## (c) Ranking

C narrowed, then B with an embedded runner, then A. C is the only proposal whose primary measurable claim (selective invalidation precision, recall and savings) can be detected at feasible N with deterministic scoring, and it matches the one delta the novelty check left open. Its adaptive-selection claim should be demoted to an exploratory ablation that will likely lose. B's evaluation is the most rigorous, but it tests infrastructure on a workload remote from research quality, and Temporal costs a single developer weeks. A depends on expert-labelled, subjective tasks at sample sizes one student cannot reach. Its fallback ("a working runtime and traceable outputs") is all it could honestly claim after 8–12 weeks.

## (d) Open questions

1. Discordance and inter-rater agreement on each task family are unknown. They set N, so no confirmatory claim of multi-agent superiority should be promised before a pilot measures them.
2. Whether a cross-family reviewer catches more than a same-family one has not been measured here. Until a withheld-fact fixture measures it, nothing should carry an "independent" label, and this council's own verdicts stay PROVISIONAL.
3. Whether an outside author can be recruited in time is open. Without one, R4 and the portability claim are unreachable, and the artifact is a single-party R3 demonstration.
4. Snapshot retirement over the study window could block R3 reruns. Pin dated snapshots and run all arms in one batch.
