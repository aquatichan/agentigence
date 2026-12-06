# Seat 10 · Scientific methodology and reproducibility · Initial position

**Judgment: the specs have good audit instincts (stale-audit invalidation, REVIEW_UNAVAILABLE never treated as PASS, an append-only log, hashes), but they record only that work happened and a model approved it. LLM review is the main route to correctness, and the evaluation plan would fail a reproducibility review. Replace the overlapping label sets with one per-claim reproduction ladder computed by deterministic code. Pre-register a paired comparison, and build only the roles it can tell apart.**

## Weaknesses in the originals

1. **Three label systems, and none covers the five distinctions.** V4 §7.3 verdicts describe gate state, not strength of evidence. Vision §8.6 mixes who ran something ("community reproduced") with where ("platform-run"). Vision §12.2 adds eight trust statuses. Nothing separates replaying recorded outputs from running them again, whereas ACM separates repeatability, reproducibility and replicability by team and setup.
2. **A hash proves receipt, not reproducibility (§11.3, §16.2).** Thinking Machines measured 80 distinct completions from 1,000 temperature-0 samples, and hosted model snapshots are retired over time. The §13.1 contract has no reproduction tolerance and no status for "re-execution impossible."
3. **Claims are classified after the fact.** §13.1 does not seal the hypothesis, analysis plan, exclusion rule, stopping rule or primary outcome before data exists. In §13.4 an LLM decides afterwards what results support and proposes "the smallest additional experiment." That is optional stopping. COS: the same data cannot both generate and test a hypothesis.
4. **The independence profile (§1.3) is never validated.** It omits shared retrieval snapshots, prompt templates and tool versions, the likely causes of correlated errors, and nothing measures whether cross-family review catches more.
5. **§18 is underspecified.** It has 16 metrics and eight ablations but no primary metric, task count, power analysis, sealed holdout, equal-budget rule, repeats or clustering. LLMs from the same families under test would score several metrics. CLT error bars are too narrow on small task sets (Bowyer et al.). Weak holdouts and cost-blind comparisons reward overfit, expensive agents (Kapoor et al.).
6. **Variants inherit evidence (Vision §5.3, §7.4).** A child is compared with the parent's stored score, so provider drift confounds the result. Tuning on the public suite leaves contamination that no field records.

## Answers to the premise questions

- **Is 55 roles optimal?** That cannot be tested. A small team cannot label enough tasks to ablate 55 components with useful power. Build only the roles whose effects can be measured separately, probably five to seven.
- **Permanent roles, dynamic capabilities or a hybrid?** A hybrid. Audit functions are part of the measuring instrument, so they are versioned and frozen before a run. Roles that generate content are dynamic capabilities.
- **Strongest way to establish correctness.** Pre-registered claims, a sealed holdout, re-execution within a declared tolerance, then replication by another party with its own artifacts or a real-world measurement. LLM critique finds omissions but is not evidence of correctness.
- **Evaluating across models and providers.** Paired design: the same tasks, pinned dated snapshots, k repeats, and a baseline run at the same time and dollar budget. Treat the model as a blocking factor and cluster standard errors by task family. Use bootstrap or Bayesian intervals for small N, and never compare with historical scores.
- **Inheritance without hidden defects.** Variants inherit no results. Parent and child run in one batch on a holdout the child's author never saw, plus the parent's known-failure cases. Record what data the author tuned on, and pin evaluator versions.
- **Unnecessary complexity.** Scopes as layers (keep only the per-claim scope fields, §4.2), Writer's Dream, Charismatic Champion and Ethical Edge, early Studio, Atlas and leaderboards, and three label systems.

## Alternative

Every claim carries a **reproduction level**. Only the controller assigns it, from records, and no LLM verdict can raise it.

- **R0 asserted:** no execution record.
- **R1 receipt:** an execution record with environment, model snapshot ID and how that ID was attested, plus input and output hashes.
- **R2 replay:** stored outputs run through deterministic analysis code reproduce the reported numbers exactly.
- **R3 re-execution:** a fresh run by the same party lands within a tolerance declared in advance, over k repeats.
- **R4 reproduced:** another party gets the result with the author's artifacts (ACM "Results Reproduced").
- **R5 replicated or externally validated:** another party gets it with its own artifacts, or a real-world or expert measurement confirms it (ACM "Results Replicated").

Gate verdicts stay a separate axis; reviews produce objections, not levels. A level drops when an input hash changes. Export bundles as an RO-Crate Provenance Run Crate.

For §18, register a hash of the plan before any run. The primary metric is the share of claims at R3 or above that blinded domain experts judge correct, at a fixed budget, compared with baseline 2 (one model plus tools). Set N by a power analysis, cluster by task family, pre-specify at most three ablations, and apply Holm correction.

## Falsifier

On a sealed, pre-registered holdout at equal budget, suppose V4's review-only gates reach an expert-confirmed correctness rate whose paired CI lies within ±5 points of the R3-gated pipeline. Then re-execution is not worth its cost, and I would accept V4's gate model. (The margin is my proposal.) If a 55-role configuration beats six functions on the primary metric with a paired CI that excludes zero, I withdraw my position on role count.

## Sources actually opened

- https://www.acm.org/publications/policies/artifact-review-and-badging-current: repeatability, reproducibility and replicability definitions; the Reproduced and Replicated badges.
- https://book.the-turing-way.org/reproducible-research/overview/overview-definitions/: the reproducible, replicable, robust and generalisable matrix.
- https://arxiv.org/html/2411.00640 (Miller): clustered standard errors, paired analysis, power analysis.
- https://arxiv.org/abs/2503.01747 (Bowyer et al.): CLT intervals underestimate uncertainty on small benchmarks.
- https://arxiv.org/abs/2407.01502 (Kapoor et al.): cost-blind evaluation, inadequate holdouts, poor reproducibility.
- https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/: 80 distinct completions in 1,000 samples at temperature 0.
- https://neurips.cc/public/guides/PaperChecklist: items 4–8, including stating the sources of variability.
- https://www.cos.io/initiatives/prereg: confirmatory versus exploratory research.
- https://www.researchobject.org/workflow-run-crate/profiles/: what the Process, Workflow and Provenance Run Crate profiles describe.

Ledger entries other than E09 were not re-verified.
