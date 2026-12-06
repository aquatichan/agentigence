# Seat 08 · Human–computer interaction

**Independent initial judgment.** A research lead deciding whether a sentence can go into a report deserves a trial as the first user. My criterion is whether that person can detect a consequential mistake, retain a sound finding and correct the record before anyone acts on it. Package portability has value to developers. Its value to the lead depends on the decision it improves. Fund an evidence-review prototype and defer Studio and public reputation labels.

## Findings from the originals

- V4 §12 distinguishes retrieval from claim support, §22.2 separates execution progress from assurance, and §6.7 gives corrections a durable change record. The Vision §9.4 separates ratings from benchmarks. Preserve these distinctions in what the operator sees.
- The Vision §8.6 groups contributor reports, platform execution, independent audits and reproduction into assurance levels. Those properties can coexist or diverge. A platform can faithfully reproduce an erroneous analysis. Show who executed which version, which checks passed, observed disagreement and when evidence changed.
- V4 §8.2 names a gate policy “conference_ready.” A researcher could reasonably read this as a judgment of scientific quality. Show the actual required checks passed and disputed claims. §25 tests that final reports link the ledger. A working link leaves unanswered whether a reader can locate the decisive passage, understand its scope and correct the conclusion.
- The Vision §21 tracks intervention frequency. A declining rate is ambiguous. Operators might have fewer reasons to intervene, miss errors, or abandon a difficult correction. Record opportunities to intervene and their outcomes.

## Alternative

Ship a local report plus a CLI correction path. Put the claim, scope, decisive source passage in context, source version and strongest recorded objection together. The operator can narrow a claim or mark it unresolved. Preview which downstream passages and checks will change. A correction creates a revision and reopens affected checks. Restoring the prior revision retains both histories. If a report was already shared, identify the older copy where known and prepare a correction for the operator. A local revision cannot recall an external copy.

Start with an adjudicable corpus, one extractor and the existing ledger format. Reserve extra review effort for material disagreements and scope mismatches. A counterexample would be a team whose bottleneck is transferring a proven workflow between environments. Compare the two jobs in real project walk-throughs before fixing the launch audience.

## Falsification

Recruit 12 intended research operators for a formative, counterbalanced within-person pilot. Compare a report-plus-ledger baseline and the proposed interface using matched datasets and identical model outputs and evidence. Counterbalance order and datasets to avoid reusing answers. Seed a citation with a population mismatch, an outdated source and an omitted contradictory passage among sound claims. A domain reviewer adjudicates all cases and a second resolves ambiguous cases before the trial.

Collect initial unaided judgments before revealing system recommendations in a matched subset. Where they disagree, report separately the fraction of sound recommendations adopted and the fraction of erroneous recommendations resisted. Also report all-item final accuracy. Time the path from discovering an error to confirming a correction, reopening affected checks and successfully reversing the change. Ask which statements can still be shared. Record failures and abandoned tasks alongside the time distribution.

Provisional advance criteria are a 15-percentage-point reduction in erroneous acceptances, at most a 5-point fall in sound recommendations adopted, shorter median correction time and zero stale dependent claims exportable as current in the regression. Publish denominators and paired uncertainty. A small pilot may be inconclusive when few initial judgments disagree. In that case retain the simpler report, repair the observed failure and plan a powered replication. These are proposed gates, and this review includes no user study.

## Primary evidence and transfer limits

- Amershi et al. (CHI 2019) assessed 18 design guidelines with 49 practitioners examining 20 AI products. Efficient correction is a defensible criterion. The evaluation did not measure research-review accuracy or validate this design. [Paper](https://doi.org/10.1145/3290605.3300233)
- Buçinca, Malaya and Gajos (CSCW 2021) compared cognitive-forcing designs with simple explanations in a 199-person decision-support experiment. The interventions reduced overreliance in that setting, and the more effective designs drew lower subjective ratings. This supports testing selective independent judgment alongside workload. Transfer to expert research judgments remains open. [Authors’ study](https://www.eecs.harvard.edu/~kgajos/papers/2021/bucinca2021trust.shtml)
- Schemmer et al. (2023) proposed two-dimensional measurement of reliance and studied AI advice in a 200-person experiment. Tracking justified acceptance and justified resistance separately helps reveal blanket distrust. The launch thresholds above are my engineering criteria. [Study](https://publikationen.bibliothek.kit.edu/en/1000158077)
