# Proposal A — a versioned specialist library with evidence-gated engines

**Decision sought.** Fund one comparative research workflow and test whether specialist packages improve a real decision or make independently authored components easier to exchange. Retain the 55 V4 role definitions as a catalogue. A supported package needs a distinct input/output contract, owner, test fixtures, known limits and evidence about the tasks where it helps. No fixed team size follows from the catalogue.

## First customer job

A team asks, “Which of these ideas merits a two-week prototype, given this corpus, our resources and the prior work?” Return the strongest candidate or a justified abstention, its closest competitor, the decisive sources, one reproduced calculation or feasibility check, and the observation most likely to reverse the choice. A user may change a constraint and see which dependent conclusions become stale.

Start with the Principal Investigator, Blind Investigator, Novelty Prosecutor, Feasibility Prosecutor and Claim-to-Result Auditor. The first four are available for conditional dispatch. Synthesis may be a stage of the primary investigator. A fresh auditor is required for the independently reviewed output tier. Record partial or unavailable review explicitly. A single investigator can execute a simpler recipe through the same runtime.

## Topology and components

```mermaid
flowchart TD
    Objective["Objective and constraints"] --> Control["Controller and budget ledger"]
    Registry["Pinned role and engine packages"] --> Control
    Control --> Main["Primary investigation"]
    Control --> Blind["Sealed evidence branch"]
    Main --> Store["Claims and immutable artifacts"]
    Blind --> Store
    Store --> Review["Independent review and recalculation"]
    Review --> Gate{"Release gate"}
    Gate -->|Supported| Brief["Decision and replay bundle"]
    Gate -->|Missing evidence| Open["Qualified brief or open objection"]
    Open -->|Budgeted follow-up| Control
```

| Component | Responsibility and boundary |
|---|---|
| Controller | One local process owns task transitions and a transactional budget ledger. A task declares dependency hashes, objective, scope, allowed tools, output type, deadline, maximum spend and stop rule. |
| Library and compiler | A local manifest pins schemas, prompt, dependencies, tools, model constraints, evaluation fixtures, policy requests and parent revision. Recipes compile to bounded task graphs. New tasks or edges proposed by a model require validation and a budget reservation before dispatch. |
| Executor | A provider adapter materializes a scoped context and returns typed findings, exact locators, negative search receipts, usage and artifact hashes. Branches have private workspaces. |
| Evidence and release | A deterministic service checks artifact integrity, stale dependencies and calculation receipts. A separate reviewer assesses substantive support and objections. Final status binds to an exact version and records whether assurance requirements were met. |
| Local Arena | An evaluator process runs the baseline, candidate and ablations on frozen tasks and fixtures. Answer keys stay outside worker access. Comparable run bundles include failures, costs, policies and model revisions. |

## Original engines as executable recipes

| Engine | First treatment or entry condition |
|---|---|
| Creativity Flourisher | Allocate a few distinct mechanism lenses. Capture hypothesis, nearest prior work, minimum test and failure condition. Deduplicate candidates mechanically and inspect borderline pairs. Keep a distinct minority mechanism for testing. Raise the candidate cap toward 200 only if useful pilot yield per dollar justifies it. |
| Multiagent Synthesizer | Seal individual results, then let a branch request one approved artifact. Joint work links both parents. Measure whether exchange resolved an objection that survived both initial branches. |
| Manual Pipeliner and Gluer | A user correction creates a new objective version, reopens dependent checks and preserves unaffected work. Mechanical checks detect stale hashes, invalid units and missing outputs. A semantic conflict stays visible until adjudicated. |
| Success Connector, Audience Alignment and Ethical Edge | Optional recipes for comparative cohorts, public criteria and legitimate improvements in user value. Record missing denominators and alternative explanations before recommending an experiment. |
| Writer’s Dream, Document Foundry and Learning Studio | Preserve user-approved samples and edits separately from generated prose. Bind factual paragraphs to reviewed claims. A preference for style cannot change a scientific verdict. |
| Evidence Radar, Decision Arena, Proof Lab and Build Lab | Dated signals propose a review. Competing explanations retain lineage. A controlled execution or proof check yields a receipt when relevant. Add a lab only when the pilot task needs it. |

Core and Protocol start as a CLI, manifests and conformance fixtures. A local Arena supports the initial experiment. Public Hub, Atlas, Studio, hosted evaluation and Taro/UbeOS integration follow a successful independent package swap and evidence of external demand. Test portability by running a second author’s conforming package in two workflows without changing the controller. Maintenance effort and epistemic quality have separate measures.

## Coordination and memory

Reserve budget for final verification. On a broad task, freeze disjoint questions or source families before dispatch and initially cap exploration at three simultaneous branches. On a sequential task, preserve a single working context. Explicitly mark a deliberate replication branch so duplicate retrieval can be interpreted. The controller accepts a further round only when a branch identifies a material unresolved proposition, a feasible discriminating observation and sufficient budget. Limit exchange to an explicit, named artifact and preserve all pre-exchange findings.

For example, two branches disagree about an estimate of thirty hours. One interprets it as total effort, the other finds an appendix specifying thirty hours per participant. Preserve both source locations and recompute the budget with the participant count. If the appendix cannot be inspected, the decision brief states the two conditional recommendations and requests the missing evidence.

Store append-only task events and project-scoped immutable artifacts. A claim record binds text, scope, origin, exact location, source version, contradictions and reviewer disposition. Canonicalize references to a common primary document. Cross-run memory contains approved project records with dates and provenance. A prior verdict is a pointer whose inputs must remain current. A user change invalidates descendant audits. During crash recovery, reconcile leases, spend reservations and remote receipts before retrying. An ambiguous provider dispatch stays unresolved until reconciled. Hashes allow exact artifact playback while a live model rerun may differ.

## Verification and security

First resolve source references, compare locators, check file hashes and units and recompute numbers when possible. Give the substantive reviewer raw evidence and the strongest counterexample. For a blind re-search, withhold peer conclusions until commitment. For result-to-claim review, provide the claim under test and the raw inputs. Record actual reviewer identity where available, context visibility, shared source origins, independent retrieval and reproduction. Narrow an unsupported claim or leave the objection open. Votes cannot settle evidential disagreements.

The supplied ARIS paths `skills/novelty-check/SKILL.md`, `skills/result-to-claim/SKILL.md` and `skills/paper-claim-audit/SKILL.md` provide examples of a nearest-work dossier, numerical precheck and fresh final audit. Their existence establishes implementation precedent. Effectiveness here remains an empirical question.

Intersect requested package permissions with project policy and per-invocation authority. Retrieve sources through a read-only broker, treat retrieved content as untrusted data and isolate trial code from the controller and credentials. Limit network, disk, CPU, time and declared outputs. External publication or other side effects need explicit human authorization. Start with first-party declarative recipes. Add executable third-party plugins only after their isolation and revocation have been tested.

## Complexity and tradeoffs

Graph validation and full descendant invalidation can traverse V tasks and E dependency edges in O(V+E). One coordinator receives O(k) envelopes per collection round from k workers. Direct all-to-all messaging permits O(k²) sends per round. These counts omit the potentially dominant length of the coordinator’s context. Track actual tokens and spend by stage, repeated source reads, human interventions, time to first useful result and p95 end-to-end latency. Parallel elapsed time includes planning, the slowest branch, merge and review. Total billed work includes every branch.

A specialist with a distinct index or method might recover a missing counterexample. Parallel access might shorten a genuinely decomposable search. Interface substitutability could save the next team engineering effort. Each handoff can discard a qualifier, and each reviewer displaces useful investigation. A shared source may make five wrong reviewers look unanimous. The narrower and more sequential the task, the weaker the case for A. A strong base-model upgrade can erase a past advantage.

## Experiment, release and abandonment

1. Collect dated research comparisons, sequential controls, evidence-insufficient requests and mid-run changes. Domain experts define decisive facts, material omissions and acceptable abstentions before seeing outputs. Split by project or source family. Freeze the test set before choosing a topology.
2. Compare one strong generalist, the same generalist with structured workflow and deterministic tools, repeated generalists with the same merger, a fixed three-specialist recipe and A’s conditional recruitment. Add V4’s five-to-eight-worker stress arm if feasible. Match model availability, tools, source data, evaluation, whole-system spend and time ceilings. Include synthesis, retries and failed runs in actual usage. Show cost-quality curves across ceilings.
3. Blind expert assessors to variant and randomize order. Count a success only when the recommendation or abstention is defensible, material constraints are satisfied and decisive evidence is traceable. Assess unsupported claims, captured contradictions, source diversity, human rework and latency separately. Repeat stochastic runs and cluster paired uncertainty estimates by task.
4. Estimate variance on a pilot. With users, preregister an economically meaningful margin, preselect the strongest simple comparator on development data, then power a locked paired trial. An illustrative release gate is a five-percentage-point absolute gain with the lower 95% confidence bound above that margin at the agreed budget and latency. These are proposed decision terms, not observed results. A wide interval leaves the simpler default in place.
5. Replace specialist instructions with generalist instructions, keeping inputs and allocation comparable. Ablate source separation, blind context, a second lane and collaborative exchange separately. Drop any feature whose supposed distinction fails the corresponding held-out test. Block assured release if a worker accesses a sealed peer’s findings, an old review survives a changed source or a resumed run duplicates an external effect. Report evidence tier, limitations and open objections to the user.

A feasible initial increment has one recipe, one provider adapter, a test adapter and a local evaluation suite. Acquiring representative tasks, independent labels and an outside package author is harder than constructing the dispatcher. Until those dependencies are met, A can demonstrate a working runtime and traceable outputs. It cannot claim specialist value or an ecosystem.

## Primary evidence

- Kim et al. tested six benchmarks under matched system compute. Finance Agent improved with central coordination, whereas every tested team lost on PlanCraft. This motivates task-specific trials. [Final paper](https://doi.org/10.1038/s42256-026-01268-y) · [Authors’ quantitative summary](https://www.media.mit.edu/projects/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/overview/)
- Cemri et al. classified 14 kinds of failure across system design, inter-agent alignment and verification. Their study gives the pilot a failure vocabulary, leaving local prevalence open. [NeurIPS paper](https://proceedings.nips.cc/paper_files/paper/2025/hash/b1041e52d3be19f0a9bc491657488e4a-Abstract-Datasets_and_Benchmarks_Track.html)
- Kapoor et al. documented cost-efficient simple baselines and fragile holdouts. This motivates the resampling control and project-level split. [AI Agents That Matter](https://arxiv.org/abs/2407.01502)
- Anthropic reports that a research system with Opus 4 coordinating Sonnet 4 workers exceeded single-agent Opus 4 by 90.2% on its internal research evaluation. Different compute, model allocation and private tasks limit attribution. Its 15× token figure compares multi-agent work with ordinary chats. [Engineering report](https://www.anthropic.com/research/multi-agent-research-system)

**Signed:** Council seat 01, multi-agent systems research, author of Proposal A.
