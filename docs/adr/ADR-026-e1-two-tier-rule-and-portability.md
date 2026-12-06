# ADR-026 E1 decision rule in two tiers; outside-author portability as a claim gate only (gate G4, part)

- **Context:**
  - The E1 rule in docs/11 §4.1 has (c) advancing on a ≥15-point recall gain over the single prompt, with non-overlapping family-clustered intervals. ASSESSMENT D9 found that rule unreachable at the task-pack size.
  - External review C (required change 4) asked four questions:
    - how abstentions and aborts count;
    - how the common cost cap relates to realised spend;
    - which clustering unit to use;
    - what a result against the tool-using baseline licenses.
  - On 2026-12-06 the owner decided two things:
    1. "two tiers". Beating the single prompt makes the checker an infrastructure milestone. Calling it a useful product also needs a win over the tool-using baseline, by a margin fixed before the holdout is frozen.
    2. Outside-author portability is a claim gate only. It does not block the first release.

- **Decision:**

  1. **Arms and data.**
     - The arms are (a) a single prompt, (b) one tool-using agent with the deterministic checks, and (c) `claim-support-brief`.
     - All arms run on the same claims and the same pinned model snapshot.
     - Every arm returns a per-claim structured verdict, and a deterministic extractor maps it to `flagged` (not supported) or `not flagged`. No model grades another model's output for the primary endpoint.

  2. **Unit, pairing and clustering.**
     - The unit is the claim. Each claim is paired across arms.
     - Clusters are source families.
     - Intervals come from a paired, family-clustered bootstrap: 10,000 resamples of families with replacement, percentile intervals.
     - The holdout must have at least 8 families. Otherwise the result is labelled exploratory.

  3. **Every assigned claim counts** (docs/11 §1).
     - An abstention, an abort, an over-cap stop, a malformed output or `not_checked` counts as `not flagged`. On a seeded claim that is a miss. On a sound claim it is not a false flag.
     - Each arm's abstention-and-abort rate is reported next to its result.
     - An arm with a rate above 25% on the holdout cannot pass either tier, whatever its recall. This stops an arm from looking good by declining.
     - A provider outage (a 5xx or unreachable provider before any output) is not the arm's fault. That claim is rerun for **all** arms, at most twice. If it still fails, it counts as an abort.

  4. **Cost.**
     - **Cap:** every arm gets the same per-claim cap. The cap is the 95th percentile of (c)'s realised per-claim cost on the development split, times 1.2. It is frozen with the plan digest. Reaching the cap is an abort (point 3).
     - **Comparison:** cost criteria use **realised** mean spend per claim, including aborted and rerun attempts. The cap is never used for this.
     - This removes the conflict between "equal cap" and "≤2× (a)'s cost". The cap bounds each run, and realised spend is what gets compared.

  5. **Primary endpoint.**
     - This is recall of seeded unsupported claims.
     - It has a guardrail: precision over the arm's flags of at least 0.80, computed as a point estimate on the holdout.
     - The paired recall difference between two arms is the estimate that gets tested.

  6. **Tier 1, infrastructure milestone (licenses M2's "the checker finds seeded defects better than a prompt").** (c) passes if all of these hold:
     - the paired recall gain of (c) over (a) has a family-clustered 95% lower bound above 0;
     - (c)'s precision is at least 0.80;
     - (c)'s realised mean cost is at most 2× (a)'s;
     - (c)'s abstention-and-abort rate is at most 25%.

  7. **Tier 2, useful product (licenses the wording "a useful checker", beyond an infrastructure milestone).** Tier 1 passes. In addition:
     - the paired recall gain of (c) over (b) is at least **Δ** as a point estimate, and its family-clustered 95% lower bound is above 0;
     - (c)'s precision is at least (b)'s minus 0.05;
     - (c)'s realised mean cost is at most 1.5× (b)'s.

     Δ and the holdout size it needs are fixed by the owner before the holdout is frozen. The proposal is in point 9.

  8. **Outcomes and wording.**
     - **Tier 1 fails:** the negative result is published and the product is treated as a prompt (unchanged).
     - **Tier 1 passes and Tier 2 fails:** release notes may say "beats a single prompt on seeded defects". They may not call the checker better than a tool-using agent, or a useful product on its own.
     - **Both pass:** "beats a tool-using agent by at least Δ on seeded defects" may be stated, always with the per-claim rows (docs/11 §1).
     - Neither tier licenses a claim about research usefulness. That still needs M3's pilot.

  9. **Proposed Δ and sizing, for owner approval.** The rough sample size is n ≈ (1.96 + 0.84)² · (d − g²) / g², with discordance d assumed at 0.25 and a design effect of 1.5 for family clustering. The pack is assumed to be half seeded, with a 40/60 development/holdout split, so seeded holdout claims ≈ 0.3 × pack size.
     - **Δ = 15 points:** about 79 × 1.5 ≈ 120 seeded holdout claims, for a pack of about 400 claims over 16 or more families, up from 40–60. Seeded claims are built by construction, so most of the extra cost is the second labeller's 20% spot check (about 80 claims).
     - **Δ = 20 points:** about 41 × 1.5 ≈ 62 seeded holdout claims, for a pack of about 210 claims over 12 or more families. Only large gains can show.
     - **Keep the 40–60 pack:** Tier 2 is reported as exploratory only. With 12–18 seeded holdout claims, no realistic gain over (b) clears a lower bound of 0.

     Recommended: Δ = 20 with a pack of about 210 claims. A 15-point bar needs about 400 claims, which is a large labelling job before any product exists. A 20-point gain is large but plausible against an agent without structured checks, and the bar stays honest because the lower bound must clear 0. Keeping the small pack would mean a product claim built on an exploratory comparison, which is the outcome this rule exists to prevent. The discordance d is an assumption. The development-split pilot measures it, and the holdout size is recomputed from that measurement before freezing.

  10. **Outside-author portability (M6).** It is a **claim gate only**. The first public release does not wait for it. No document, README or release note may call the system portable, swappable by outside authors, or an ecosystem until T-SWAP-1/2 and T-PKG-2/5 pass with the five recruited outside developers (ROADMAP M6).

- **Alternatives:**
  - (a) Keep one tier against (a) only. Rejected by the owner: beating a bare prompt says little about product value.
  - (b) Require Tier 2 for any release. Rejected: it would block an infrastructure release on a statistically demanding comparison.
  - (c) Non-overlapping intervals (the old rule). Rejected: it is needlessly conservative compared with a paired lower bound, and it was the cause of D9.

- **Consequences:**
  - docs/11 §4.1 is rewritten to point here.
  - The H03 task-pack size depends on the Δ decision.
  - The rest of G4 stays open: E3's denominator, E5's comparison, E8's sizing and the full pre-registration text. Those are needed before H11, not before H07.

- **Status:** Accepted 2026-12-06 by owner decision. Covers the two-tier structure, the portability rule, and Δ = 20 points with a task pack of about 210 claims over 12 or more families (chosen 23:02 UTC). The holdout size is recomputed from the discordance measured on the development split, at Δ = 20, before freezing.
