# Engine specifications (revised)

Each engine has its own package spec in [engines/](engines/). Nothing is removed from the library (ADR-014).

V4's header says 9 specialized engines, but §6.1–6.10 define 14 named engines and services (seat 11; seat 12). Each one is accounted for below. "Engine" now has one meaning: a **workflow package**, which is a fixed graph of obligations with gates ([07-workflows.md](07-workflows.md)). Services that must be deterministic moved into the controller.

| V4 § | Name | Disposition | Where it lives now | Entry criteria / reason |
|---|---|---|---|---|
| 6.1 | Creativity Flourisher | Workflow package, **deferred to v0.2** | `ideation-novelty` workflow (07 §4) | A user brings an ideation job. 10 candidates and 2 reserved pilots by default; the cap rises only by the paired test |
| 6.2 | Success Connector | **Deferred** (domain pack, later) | Role 26 catalogue entry | Separate user. Requires denominator data; V4's own controls (§6.2) kept as the pack's acceptance tests |
| 6.3 | Writer's Dream | **Deferred** as an optional, user-controlled writing package | [engines/writers-dream.md](engines/writers-dream.md) | A user opts in; human samples immutable |
| 6.4 | Charismatic Champion / Audience Alignment | **Deferred**, reframed as public-rubric and audience analysis | [engines/audience-analysis.md](engines/audience-analysis.md) | Official and public material only; no personal-preference inference |
| 6.5 | Ethical Edge | **Converted** to policy pack | [12-security-governance.md §8](12-security-governance.md) | Deterministic integrity rules; nothing for a model to decide |
| 6.6 | Multiagent Synthesizer | **Split.** Within-run exchange becomes a controller function; cross-team collaboration is a deferred ecosystem capability | Master architecture §9; [engines/multiagent-synthesizer.md](engines/multiagent-synthesizer.md) | Cross-team collaboration waits for outside contributors |
| 6.7 | Manual Pipeliner | **Merged** into the Change & Invalidation service (controller) | Master architecture §8; 07 §6 | Severity from structural diff, not LLM classification (seat 12) |
| 6.8 | Gluer / Coherence Architect | **Merged.** Deterministic checks go to the controller; semantic coherence goes to `evidence_auditor` | Master architecture §8; role 53 | — |
| 6.9 | Evidence Radar | **Deferred**, merged into the Change & Invalidation service as a source-watch trigger | — | After invalidation precision/recall is measured (11 §4.3) |
| 6.10 | Proof Lab | Workflow package, **deferred (later)** | role 30 | A user with a formal proof job; Lean route per ARIS `lean-formalize` |
| 6.10 | Build Lab | **Merged** into `computational-claim-check` and the experiment bridge (v0.3) | 07 §3 | — |
| 6.10 | Decision Arena | **Deferred** workflow package; meanwhile the adjudicator role plus objections cover it | roles 39, 51 | "Competing strategies with explicit assumptions" = objections with evidence |
| 6.10 | Learning Studio | **Deferred** optional package | [engines/learning-studio.md](engines/learning-studio.md) | A user brings a learning job |
| 6.10 | Document Foundry | **Converted** to the deterministic renderer plus the `report_writer` role | Master architecture §3; role 54 | — |

## Change & Invalidation service (merged from 6.7, 6.8 deterministic part, 6.9)

Input: a change request (human edit, source revision, package revision, policy revision, scorer revision, grant revocation). Output: impact, then applied state.

1. Diff changed refs to digests. 2. Severity from the diff (S0–S4; any grant or destination change is S4). 3. Reverse closure over `deps`. 4. Show impact (`ih change … --dry-run` is the default). 5. For S3/S4, wait for an approval bound to the change's digest. 6. Mark STALE and reopen. Unaffected claims keep verdicts only if scope, grants and freshness still hold. 7. Emit `change.applied` with counts.

Deterministic coherence checks run in the same service after every applied change: hash/version match, dependency completion, schema validity, unit and currency consistency, budget arithmetic, missing files, broken citations, stale reviews, task coverage.

Acceptance: T-CH-1…6 in [15-acceptance-tests.md](15-acceptance-tests.md).

## What was preserved from the engines

- V4 §6.1's candidate schema and lens list survive as [../schemas/candidate.schema.json](../schemas/candidate.schema.json) and the lens set in 07 §4.
- §6.2's controls (denominators, survivorship bias, correlation vs causation) are kept as acceptance tests for any future Success Connector pack.
- §6.3's rule that AI prose is never added to a canonical human corpus is a hard requirement of the deferred Writer's Dream package.
- §6.4/6.5's prohibitions (no inference of private preferences, no fabricated social proof, no dark patterns) become policy-pack rules (12 §8).
- §6.6's preservation of original findings and lineage links survives as sealed findings and immutable artifacts.
