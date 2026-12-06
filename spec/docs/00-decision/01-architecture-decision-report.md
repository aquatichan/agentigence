# Architecture decision report

Status: **Accepted, cross-family reviewed (external chats), 2026-12-06**, with five required fixes gating the affected components. See [record/external-review/](record/external-review/README.md) and ADR-021 in the implementation repo. Original status: PROVISIONAL (every council seat, critic, proponent and the adjudicator ran on one model family; no cross-family `research-review` or `kill-argument` was available, see [aris-execution-log.md](aris-execution-log.md)).
Date: 2026-12-05. Authoritative for all other documents in this repository until superseded by an ADR in [../16-adrs.md](../16-adrs.md).

## 1. Process that produced this decision

| Stage | What happened | Record |
|---|---|---|
| Evidence | Prior-run ledger E01–E20 plus today's crosscheck of 24 papers and 19 engineering claims. One number was wrong (CaMeL: 77%, not 67%); several titles and venues needed correction; V4 §26 references were all real. | [record/evidence-ledger-prior-run.md](record/evidence-ledger-prior-run.md), [record/verification/](record/verification/) |
| Blind positions | 12 seats. 01–09 from the prior run; 10–12 written today by fresh agents with no access to peer memos. | [record/council/](record/council/) |
| Proposals | A (original-inspired), B (research-grounded, Temporal), C (radical, obligation blackboard). | [record/council/proposal-A.md](record/council/proposal-A.md) etc. |
| Novelty | ARIS `novelty-check` Phases A, B, D. Phase C REVIEW_UNAVAILABLE. Selective claim-level invalidation is prior art. | [record/novelty-report.md](record/novelty-report.md) |
| Adversarial round | Four critic groups (three lenses each, speaking separately), three proponent defences, one fresh adjudicator. | [record/deliberation/](record/deliberation/) |

## 2. Rubric and result

Scores are 1–5 judgments by the adjudicator, not measurements. Weighting favoured feasibility for the actual builder (one part-time developer, AI coding agents, local-first Python, 8–12 weeks to a first public artifact).

| Criterion (weight) | A | B | C | D (selected) |
|---|---|---|---|---|
| Research effectiveness (12) | 2 | 2 | 3 | 3 |
| Feasibility for builder (15) | 2 | 2 | 1 | 3 |
| Reliability (10) | 2 | 4 | 3 | 4 |
| Innovation / differentiation (6) | 2 | 1 | 2 | 2 |
| Extensibility (6) | 3 | 3 | 4 | 4 |
| Modularity (6) | 3 | 4 | 4 | 4 |
| Reproducibility (10) | 3 | 4 | 4 | 4 |
| Security (8) | 3 | 4 | 2 | 4 |
| Cost efficiency (6) | 2 | 3 | 3 | 4 |
| Latency (3) | 2 | 3 | 2 | 4 |
| Maintainability (8) | 2 | 2 | 2 | 3 |
| Community adoption (6) | 2 | 2 | 2 | 3 |
| Long-term scalability (4) | 3 | 4 | 3 | 2 |
| **Weighted mean** | 2.34 | 2.85 | 2.61 | 3.39 |

Under equal weights the means are D 3.38, B 2.92, C 2.69, A 2.38. With the ecosystem criteria doubled they are 3.25, 2.75, 2.56 and 2.33, so the order holds under all three weightings. D is a synthesis of the others' surviving parts, so its lead partly follows from how it was built. It is not independent confirmation, and differences under about 0.3 are noise. Per-cell reasons are in [record/deliberation/adjudication.md §1](record/deliberation/adjudication.md).

## 3. What should be built (configuration D)

A **local-first claim-ledger runtime**. It runs fixed, typed research workflows, records every claim with its evidence, declared read-set, support status and reproduction level, marks exactly the dependent claims stale when an input changes, and exports an offline-verifiable run bundle. The Agentigence ecosystem begins as three portable formats: the capability contract, the run bundle and the claim ledger. No registry or marketplace comes first.

- **First user.** A student or early researcher about to share an AI-assisted write-up or computational claim. The job: "show me which claims I can defend, and which broke after my last edit." (Seat 11; G3. Contested, see §8.)
- **First workflow.** `claim-support-brief`: claims in a draft, checked against pinned versions of its cited sources through one obligation predicate (`passage_supports_claim`), with deterministic checks first and an LLM semantic reader second.
- **First evaluation.** A seeded task pack, frozen in week 1 and exported as Inspect tasks, compared at equal budget against a single-prompt baseline and a single tool-using agent. Infrastructure is qualified by a fault matrix counted in events. Invalidation is tested with single-input mutations.

Component overview: [../01-master-architecture.md](../01-master-architecture.md).

## 3a. Product scope: first slice, not the product (added after external review)

An external review (pasted by the project owner, 2026-12-05) objected that the first workflow is a claim-verification tool, much narrower than the original ambition. The objection is correct about the risk. The decision stands, with its role stated plainly:

- **Agentigence's product is still the original one:** autonomous research and engineering workflows built from independently maintained capabilities, evaluated and shared through the ecosystem (Vision §0, §26; V4 §2.1).
- **`claim-support-brief` is the infrastructure slice.** It is the smallest workflow with known right answers. It validates the controller, broker, ledger, checks, invalidation and bundles before anything open-ended depends on them. It is not the definition of the product.
- **The first research product is `deep-research-dossier` (v0.2, handoff H13).** It covers multi-scope landscape lanes, literature retrieval, negative evidence, evidence synthesis, a gap map, counterexamples and a claim-verified dossier ([../07-workflows.md §2a](../07-workflows.md)). It is on the critical path at weeks 9–14, not in a later phase.
- **Then ideation with pilots (v0.2–v0.3)** and **computational experiments (v0.3)**, which together recover V4 §7.1's discovery chain.
- **Every original role and engine stays in the library** as a documented package with a status ([../03-role-registry.md](../03-role-registry.md), [../engines/](../engines/)). Workflows select what they need.

What would show the order is wrong: if H01–H11 overruns 12 weeks so far that H13 cannot start by week 14, start H13 on the parts already built and cut infrastructure scope (flow labels first), not the research workflow. Recorded as ADR-013.

## 4. Changed from the original proposal

| Original | Decision | Why (evidence) |
|---|---|---|
| 55 always-defined roles as the founding library (V4 §5, Vision §20) | 7 launch roles. 7 roles become deterministic controller functions. The rest are merged, deferred or kept as unevaluated catalogue notes, each with a written disposition. None are removed (ADR-014). | No role count is testable at feasible N (seat 10; G1 power calculation). Kim et al.: multi-agent effects range from +80.8% to −70.0% by task. |
| 9 named engines (actually 14 sections in V4 §6) | All 14 kept as individually documented packages ([../engines/](../engines/)). Pipeliner, Gluer and Radar share one Change & Invalidation service. Research and ideation become workflow packages; the rest are deferred packages with entry criteria. None removed (ADR-014). | Seat 11, G3: most "engines" are relabelled roles, so they are specified as packages over roles rather than as runtime components. |
| Four scopes as execution passes (V4 §21.2) | Scope is per-claim metadata with a deterministic drift gate. | Seat 10, G4. V4 §18.3 itself ablates scope metadata. |
| Custom durable scheduler, "do not add LangGraph" (V4 §19.1) | Embedded SQLite runner owning only what the effect ledger needs. A two-day LangGraph spike is kept as a comparison arm (disagreement 4). Temporal waits for named triggers. | B defence; verify/engineering #4, #5. |
| "Reconcile" ambiguous paid calls (V4 §7.5, §16.3) | Effect broker: SDK retries off, two effect classes, reservation before dispatch, terminal `UNRESOLVABLE` charged at the reserved maximum. | The Anthropic SDK retries twice by default; the OpenAI SDK sends no idempotency key; no provider documents lookup of lost requests (verify/engineering #1, #3a; G2). |
| Overlapping label systems (V4 §7.3, Vision §8.6, §12.2) | Two separate axes: gate verdict (V4 vocabulary, unchanged) and reproduction level R0–R5, computed only by the controller. | Seat 10; ACM artifact badging. |
| "Independent" review declared by configuration | No "independent" label until a reviewer's catch rate is measured on withheld-fact fixtures. | Zheng et al. self-preference; seats 01 and 10; G1, G4. |
| Baseline comparison in Phase 8 | A frozen task pack and baselines in weeks 1–2; every change is compared at equal budget. | Seat 12 (FATAL as specified); Kapoor et al. |
| Hub → Arena → Studio → Atlas roadmap | Formats first: capability contract, ledger, bundle. Distribution through git and existing channels. Hosted products have entry criteria. | MCP Registry is preview and metadata-only; Inspect and Claude Code plugin marketplaces already exist (verify/engineering #8, #10; seat 11). |
| `assurance: conference_ready` | Removed as a label. Assurance profiles list the checks they require by name. | Seat 08: the name reads as a quality judgment. |

## 5. Removed

Nothing from the originals is removed from the library. An earlier version of this report removed two engines and two roles. After external review they are **deferred** instead (ADR-014): Writer's Dream becomes an optional, user-controlled writing package; Charismatic Champion becomes public-rubric and audience analysis, restricted to official criteria and public material. Learning Studio and Decision Arena are deferred as packages, and cross-team Synthesizer matching is deferred as a future ecosystem capability.

Removed from the **design**, not the library: the four-pass scope plan (scope stays metadata; scopes are selectable lanes), the labels "conference_ready" and "independently reviewed", a custom Local Arena runtime, and any manifest protocol beyond the three formats.

## 6. Added

Effect ledger and grant broker. Flow labels with taint. Revision-bound lease tokens. R0–R5 reproduction levels. A per-claim declared read-set with the label "complete for brokered inputs only". A "not checked" list in every report. A narrow/unresolve correction CLI with downstream preview. A seeded task pack with a planted false source. Measured reviewer catch rates. Signed checkpoint statements (in-toto) with scope limited by key custody. RO-Crate export. A capability-gap log (obligations with no matching capability are logged, not dispatched).

## 7. Postponed, with entry criteria

| Item | Enters when |
|---|---|
| Temporal backend | Any of: workers on more than one host; routine multi-day waits that fail the fault matrix; in-flight runs that cannot be drained before upgrade; orchestration repair work exceeding broker repair work. Then all five adoption conditions in ADR-004. |
| Adaptive obligation selector | At least two independently authored capabilities for one predicate, and an exception stratum the fixed recipe misses. It enters as an ablation arm. |
| Second sealed investigator lane | The sealed-lane arm beats both the single investigator and repeated generalists on the frozen pack (ADR-006). |
| Ideation workflow (Creativity Flourisher) | v0.2–v0.3, after the dossier. Default 10 candidates from 5 lenses with 2 reserved pilots. 10 is a starting default, not a ceiling: 200 stays the configurable maximum, and the paired test in [../07-workflows.md §4](../07-workflows.md) decides larger defaults. |
| Deep-research dossier | Not postponed: v0.2, weeks 9–14 (H13). |
| Writer's Dream, public-rubric analysis, Success Connector, Learning Studio, Decision Arena, cross-team collaboration | Documented as deferred packages in [../engines/](../engines/); each enters when a user brings that job and the package passes the promotion rule. |
| Third-party executable packages | The security falsifier passes on the subprocess or WASI path ([../12-security-governance.md §6](../12-security-governance.md)). |
| Public Hub, public Arena, Studio, Atlas | An outside contributor swap is reproduced (H4), and at least 3 users rerun unprompted (H3). |
| Taro / UbeOS integration | After v0.3 and a stable bundle format. |

## 8. Unresolved disagreements (preserved, not forced)

1. **Temporal later.** Seat 03 accepts it at lab scale. Seat 05 sees a larger trusted base. Seat 07 objects on installation grounds. Consequence: code stays activity-shaped. Test: the reverse falsifier once a trigger fires.
2. **Primary endpoint.** Seat 04 wants acceptable briefs. Seat 10 wants claims at ≥R3 judged correct. Seat 11 wants seeded-error recall at precision ≥0.8. Seat 08 wants human error-catching. v0.1 uses seat 11's endpoint because it is feasible. That is a choice, not a finding. Test: run the benchmark and seat 08's 12-person pilot on the same items and check whether machine recall predicts human catch rate.
3. **Outside author as a release gate.** Seat 06 says yes; seat 11 says measure but do not gate. Consequence: without an outside author there is no portability claim and nothing reaches R4.
4. **LangGraph comparison arm.** Seat 07 says yes; seat 03 says little would remain for it to own. Test: a two-day spike on the same fault fixtures (handoff H03b).
5. **Executable outside packages in v0.1.** Interim: declarative capabilities only, or a read-only, no-network subprocess labelled uncontained.
6. **Scope.** Settled as metadata here, but not argued by any proposer. Test: V4 §18.3 ablation on the seeded scope-inflation items.

## 9. Novelty: what exists and what does not

Durable agent graphs, effect brokers, selective claim invalidation, per-claim evidence records, blackboard coordination, demand-driven workers, paired component comparison, agent taint/flow control, signed bundles and RO-Crate all **already exist** (citations in [../17-bibliography-evidence-ledger.md](../17-bibliography-evidence-ledger.md)). The R0–R5 ladder is an **integration** of ACM badging terms. Three things are **unclear and only testable**: the obligation contract as a cross-author interchange unit; package digest → paired comparison → licensed claims, invalidated on swap; and invalidation precision/recall when dependents are stochastic LLM verdicts. Agentigence makes **no novelty claim** and positions itself as an application of Doyle (1979), Bazel Skyframe and Assay (2026).

## 10. Why D over the alternatives

A's distinctive bet (a specialist library) cannot be evaluated at feasible sample sizes, and its own author's memo defaulted to a single investigator. B's effect semantics are the best specified, but Temporal adds a second source of truth, a server in the quickstart and a runtime binary download (`start_local()`, reported by defence B but not independently verified). C's typed obligation is the one unit all four critic groups wanted to keep, but its selector has nothing to select at launch and its child obligations are an information-flow hole once third parties are admitted. D keeps B's broker, C's unit and invalidation, and A's baselines and brief content, and drops each proposal's untestable bet.

## 11. Confidence

Moderate on the negative decisions: Temporal, the selector and the catalogue should not come first, and no confirmatory quality claim is feasible at student scale. Low that D produces user value: H1–H3 and invalidation usefulness under stochastic verdicts are untested. Upgrade path: one non-Anthropic reviewer runs `research-review` and `kill-argument` on this file.
