# Defence of Proposal A · seat 01 (multi-agent systems)

Seat 01's independent memo recommended "a strong, tool-equipped investigator as the deployment default until a held-out trial supports the extra workers." Proposal A drifted from that position. It opens with five named roles and keeps the 55-role catalogue. G1's seat-01 lens is right that the catalogue contradicts the memo's own cost argument, and this defence returns A to the memo. Nothing below has been implemented or run.

## Conceded

1. Catalogue (G1 seat 01; G3 A1, A5; SERIOUS). Conceded. A did distinguish the catalogue from a supported package, which needs "a distinct input/output contract, owner, test fixtures, known limits and evidence" (A §Decision). G3 is still right that a published name works as a compatibility promise. Revision: the 55 roles and the engine table become unsupported design notes, outside the deliverable. About six remain as internal prompts, which is seat 11's count. A package exists only after it passes its own held-out ablation (A §Experiment 5). Without an outside author, v1 makes no portability claim (G1 question 3; G3 A3).

2. Evaluation scale and gate (G1 seat 04, FATAL; G3 A6; G4 seat 02). Conceded. My gate required the lower 95% bound to clear a five-point margin. By G1's calculation, that gate passes 2.5% of the time when the true gain equals the margin. At an assumed 25% discordance, a 15-point gain needs about 179 expert-labelled tasks, which no student can recruit labellers for. Revision: one confirmatory two-arm comparison on a script-graded corpus with seeded errors, withheld facts and byte-range-plus-number answers. Other arms are exploratory. The corpus ships as an Inspect task pack using `sandbox_agent_bridge`, replacing the Local Arena.

3. Ungradable first job (G2 seat 07; G3 A4; G4 seat 02). Conceded as the primary endpoint. Whether an idea deserved a prototype is known only after the study window, so the question stays as product framing and a secondary outcome.

4. Recovery and effects (G2 seat 03). Conceded. A covered recovery in a single sentence. Revision: B's five-step effect protocol on an embedded SQLite runner, with `max_retries=0` in every adapter. G2's two effect classes apply, with a terminal state of "unresolvable, charged at maximum". C's leases are bound to the target revision, so completions that arrive after a user change are fenced.

5. Data flow (G2 seat 05). Conceded. Intersecting permissions does not stop the Synthesizer's exchange from carrying private findings into a branch that has egress. Revision: every artifact gets flow labels, and the broker checks them on each outbound call, model calls and search queries included.

6. The "independently reviewed" tier (G1 seat 10; G3 A7; G4 seat 12). Conceded. A fresh auditor from the same model family has not been validated, and Zheng et al. name self-enhancement bias (verify/papers #22). No output carries an independence label until withheld-fact fixtures measure a catch rate. Instead of a tier, the brief lists the checks that ran and any open disagreements.

7. Ideation (G4 seat 09). Conceded: two reserved pilot slots, clustering on intervention, predicted outcome and decisive observation, and a default cap of 8–20. A never defaulted to 200 ("only if useful pilot yield per dollar justifies it"), but it lacked a chance comparator.

## Partly defended

The sequential first task (G1 seat 01). A already says "On a sequential task, preserve a single working context" and "the narrower and more sequential the task, the weaker the case for A." Kim et al. show that the direction depends on the task. Finance Agent rose from 34.9% to 63.1% under central coordination, while every team lost on PlanCraft (verify/papers #2). For that reason the experiment below needs separable source families, and I expect the single investigator to win the prototype question.

Model-owned planning (G4 seat 12). This partly misreads A, which says: "Recipes compile to bounded task graphs. New tasks or edges proposed by a model require validation and a budget reservation before dispatch." The graph comes from a recipe. I accept disabling model-proposed edges in v1.

Citation corrections (verify/papers #1–3). Kim et al.'s journal title is "Capable language models can outgrow the benefits of collaboration". The Anthropic report is at /engineering/multi-agent-research-system. Cemri et al.'s track is unverified.

## What must survive

- The baseline ladder. It runs from a strong generalist, to the same generalist with workflow and deterministic tools, to repeated generalists sharing one merger, all at matched whole-run spend including failures. G1(b) adopts it, and Kapoor et al. document cost-efficient simple baselines.
- Disjoint source families frozen before dispatch, sealed branches and recorded source ancestry. Without it (G4's independence fix), a second lane is only resampling.
- The content of the brief: the strongest candidate or a justified abstention, the closest competitor, the decisive sources, and the observation most likely to reverse the choice. G3's seat-08 lens ranks A above C on this point.
- Ablation discipline. Replace specialist instructions with generalist ones and drop any feature that fails its held-out test. Block release if a sealed peer's findings leak or a stale review survives.
- Separate measures for interchangeability and epistemic gain (seat 01 memo).

## Adopted from the competing proposals

From C, I adopt the typed obligation as the package unit, which G1 says separates those two tests more cleanly than roles do. It comes with meaning-and-scope fixtures and claim narrowing. C's invalidation test becomes the headline measurement, positioned as engineering per the novelty report. From B, I adopt the fault-injection matrix and the gold-answer fixture style. I also adopt seat 02's reproduction bundle, seat 08's narrow and unresolve CLI, and G4's per-branch cache namespaces and contamination probe. C's selector, Temporal, the Hub, Studio and every engine except a minimal renderer are deferred.

## Experiment for the strongest remaining disagreement

The open question is whether any second lane earns its cost over one investigator with deterministic checks (G1 question 2; G4 open questions). Build a script-graded corpus of dossiers, each with seeded errors and one planted false source. Compare three arms at matched total spend:

- (a) a single investigator with deterministic checks;
- (b) the same budget split between a primary and a sealed second lane that searches a disjoint source family;
- (c) two repeated generalists with the same merger.

Every outcome is a count: seeded errors caught, the planted source adopted per branch, and spend. Measure discordance on a pilot, then size the study by G1's method, clustered by dossier.

If (b) does not beat both (a) and (c), multi-agent dispatch remains an exploratory recipe and the single investigator stays the default, as seat 01 first recommended. It needs one runner, one adapter, one Inspect pack and no expert labelling.
