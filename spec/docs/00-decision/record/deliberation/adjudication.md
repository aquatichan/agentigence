# Adjudication · Agentigence + Intelligence Harness architecture council

Status: PROVISIONAL. Every council seat, critic, proponent and this adjudicator belongs to the same model family (Anthropic). Cross-model review was REVIEW_UNAVAILABLE (aris_log.md, "Execution log", steps 5–7). Nothing has been implemented or run. The only computation here repeats G1's sample-size arithmetic and adds up the rubric (run_j08stzfnmwy4sd2az74jbh98kh). File abbreviations: P-A/B/C = council/proposal-*.md; G1–G4 = deliberation/critique-G*.md; dA/dB/dC = deliberation/defense-*.md; S01–S12 = council/seat-*.md.

## 1. Rubric

These scores are judgments, not measurements. Each one reads the cited critiques and defences against the builder constraint. D is the configuration the defences converge on: B's effect broker on an embedded SQLite runner, C's typed obligations without the selector, A's baseline ladder and brief content, flow labels, R-levels and an Inspect task pack (dA "Adopted"; dB "Adopted"; dC "What I adopt").

Weights follow the constraint. Feasibility for one part-time developer gets the most weight. Research effectiveness, reliability and reproducibility come next, because the Vision §26 order puts "make the runtime reliable" first and "make evaluations reproducible" fifth. Latency gets little weight, because no seat names a latency-bound user.

| Criterion (weight) | A | B | C | D | Reason |
|---|---|---|---|---|---|
| Research effectiveness (12) | 2 | 2 | 3 | 3 | A's first job cannot be graded inside the study window (G4 S02). B's timetables are remote from research (G1 S04). C and D grade by script, but their value is still unmeasured. |
| Feasibility for builder (15) | 2 | 2 | 1 | 3 | A has a catalogue and a 5–6-arm expert trial (G1 S04 FATAL). B needs Temporal (G2 S03). C needs a TMS plus scheduler (G2 S03; G3 C8). D is still broad (see §3 risk). |
| Reliability (10) | 2 | 4 | 3 | 4 | A covers recovery in one sentence (G2 S03). B's five-step broker is the best specified. D keeps it in a single store (dB "Concessions"). |
| Innovation/differentiation (6) | 2 | 1 | 2 | 2 | Mechanisms are prior art (novelty_report.md). Only a measurement delta remains (§5). |
| Extensibility (6) | 3 | 3 | 4 | 4 | The obligation unit appears in all four critique groups' combinations (G1–G4 §b). A's roles carry no contracts (G3 A1). |
| Modularity (6) | 3 | 4 | 4 | 4 | B and C draw explicit authority boundaries. A's boundaries are untested roles. |
| Reproducibility (10) | 3 | 4 | 4 | 4 | All four record hashes. B separates replay from live runs. D adds S10's R-levels. None reaches R4 without an outside party (G1 q3). |
| Security (8) | 3 | 4 | 2 | 4 | A's Synthesizer moves data outside any permission check (G2 S05). C is FATAL once third-party producers are admitted (G2 S05). D carries flow labels and no third-party network access. |
| Cost efficiency (6) | 2 | 3 | 3 | 4 | A runs multi-branch by default (E03, 15× tokens). D defaults to a single investigator, `max_retries=0` and selective rechecks. |
| Latency (3) | 2 | 3 | 2 | 4 | A merges branches. C's frontier can grow as b^d (P-C "Complexity"). D runs sequentially in one process. |
| Maintainability (8) | 2 | 2 | 2 | 3 | A's catalogue, B's replay versioning and C's per-run graphs all add upkeep. D still owns leases and fences itself (P-B framework table). |
| Adoption potential (6) | 2 | 2 | 2 | 3 | No proposal names a checkable user (G3 A4, B4, C6). D installs offline but its user is still contested (§4). |
| Long-term scalability (4) | 3 | 4 | 3 | 2 | D is limited to one host by SQLite WAL (verify/engineering.md #6). B's Temporal path for scaling out is deferred (dB "When Temporal"). |

Weighted means: D 3.39, B 2.85, C 2.61, A 2.34. With equal weights: D 3.38, B 2.92, C 2.69, A 2.38. A third weighting doubles innovation, adoption and scalability to reflect the Vision §26 ecosystem ambition, and gives D 3.25, B 2.75, C 2.56, A 2.33. The ranking stays the same under all three. Differences under about 0.3 fall within the imprecision of 1–5 judgments, so B over C as written is weak. G1 and G4 rank C (narrowed) above B, and G2 ranks B first. D leads because it takes the best-scored element from each proposal and drops the worst. That result is built into the method and should not be read as independent support for D.

## 2. Verdicts on FATAL and SERIOUS criticisms

| Criticism | Verdict | Reason |
|---|---|---|
| A: evaluation scale and gate (G1 S04, FATAL) | Resolved by concession | dA §Conceded 2. I reproduced G1's figures: n≈179 at 25% discordance for a 15-point gain; a pass rate of 0.025 when the true gain equals the margin. dA then proposes three arms with two comparisons, which contradicts its own "two-arm" concession. A multiplicity rule or a single primary contrast is needed. |
| A: 55-role catalogue (G1 S01; G3 A1, A5) | Resolved by concession | dA §Conceded 1. The roles become unsupported notes, with about six kept as internal prompts. |
| A: first job sequential and ungradable (G1 S01; G3 A4; G4 S02) | Resolved by concession | Moved to a secondary outcome. dA itself expects the single investigator to win. |
| A: recovery, data flow, fresh-auditor tier, Local Arena (G2 S03, S05; G1 S10, S04) | Resolved by concession | dA §Conceded 2, 4–6. |
| A: model-owned planning (G4 S12) | Resolved | Partly a misreading: P-A's table compiles recipes into the graph. dA disables model-proposed edges. |
| B: Temporal first (G1 S10; G2 S03, S07; G3 B5) | Resolved by concession | dB §Concessions. dB's quotation of `start_local()` cites a source missing from verify/engineering.md, and my fetch failed. It remains unverified but matters only for a deferred option. |
| B: timetables as customer (G3 B4, FATAL) | Resolved by concession | The fixture is narrowed to harness and conformance qualification (dB). |
| B: packages inherit determinism (G3 B2) | Rejected | Misreading: P-B's table places investigations and validators in activities. |
| B: hidden SDK retries, history leakage, swap target, operator view | Resolved by concession | dB §Concessions. |
| C: selector cold start (G3 C1 FATAL; G2 S03; G4) | Resolved by concession | dC: v1 runs a fixed recipe. |
| C: evaluation scale (G4 S12, FATAL as specified) | Resolved by concession | One corpus, three arms, one cap. Gate 2 becomes primary. |
| C: untrusted child obligations steer recruitment (G2 S05, FATAL with third-party producers) | Upheld as an open obligation | dC's taint and queue-for-approval revision is a design, not a tested control. It holds only while v1 has no third-party network producers. |
| C: false completeness (G3 C9) | Partly resolved | Labels and editable roots help. Whether leads notice omissions is untested until S08's seeded-omission study runs. |
| C: undeclared reads (G2 S03; G4) | Upheld (permanent) | An LLM's parametric reads cannot be observed. Claims carry the label "complete for brokered inputs only". |
| C: ontology, manifest, contributor debugging (G3 C2, C3; G2 S07) | Resolved by concession | dC. |
| C: narrow domain and first user (G3 C4, C6) | Partly upheld | A citation-support set is added. dC never names a first user. |
| All: no authoritative lookup for lost model calls (G2; G4) | Upheld as fact | Design response: such calls end "unresolvable, charged at maximum". |
| All: nobody measures human error-catching (G3 S08) | Upheld | Only dC adopts S08's test. |
| All: same-source "independence" (G4; G1 S10) | Upheld | Independence labels stay off until withheld-fact fixtures measure a catch rate. |

Defence claims checked against their sources. dC says "all four critique groups place [the obligation] in their combinations": verified (G1–G4 §b). dC says it called Skyframe "neither a novelty claim nor evidence": slightly overstated, since that sentence in P-C covers CAMEL, AFlow and ADAS, though P-C does assert no novelty. dC says gate 2 "is the residual delta" the novelty report names: partly true. The report names precision and recall over LLM verdicts plus cost saved, and dC's revised experiment adds precision and recall. dB says "only B separates effect identity": true among the three proposals, but novelty_report.md lists the Contract-Centered runtime (2608.27086) with effect receipts and a dedup scope. The concessions are substantive rather than rhetorical, since each defence gave up its proposal's distinctive bet. The convergence that followed is correlated evidence: it came from one family reading the same critiques.

## 3. Recommended architecture

First user: a student or early researcher about to share an AI-assisted write-up (S11; G3 §c). The job is "show me which claims I can defend, and which broke after my last edit." First workflow: claim support over the draft's cited sources, using one obligation predicate (claim → decisive passage in a pinned source version).

Build first, in order:
1. Weeks 1–2. A seeded Inspect task pack (`sandbox_agent_bridge`, verify/engineering.md #10) with labels by construction: fabricated citations, misattributions, number and unit mismatches, scope inflation (S11), and one planted false source (dA).
2. A single local Python controller and one SQLite file holding the event log, state machine, budget and effect ledger. It includes B's broker steps 1–5, `max_retries=0`, two effect classes and the terminal state (dB). Revision-bound lease tokens come from P-C.
3. A content-addressed artifact store and claim ledger, with original, evidence and claimed scope as fields (G4 §Cross-cutting). Edges point only to brokered inputs.
4. One producer (passage locator), one deterministic checker (source ID, span, number/unit) and one LLM semantic-support reader. The reader returns an artifact, never a gate decision.
5. A renderer showing claim, scope, decisive passage, source version, strongest objection, checks run and "not checked". It has a CLI to narrow or unresolve a claim with a downstream preview (S08), plus a separate operator view (dB).
6. Selective stale marking and an offline-verifiable bundle labelled replay or live (S07 run modes).

First evaluation: the fault matrix with one-rule ablations (dB §Settling), measured in counts. A pilot that measures discordance before any confirmatory claim (G1 §d1). The invalidation test: single mutations, declared descendants, and k re-verifications to separate verdict noise from invalidation error (dC §Experiment).

Privileged in the controller (G2 §privileged; S12 §survives): event log, ledger and reservations, credential custody, a broker for all I/O including model calls, grants and flow labels, sealing and release, approvals bound to digests, catalogue lock, gate evaluation, R-level assignment and stale propagation. Delegated as untrusted: model calls, prompts, parsing, semantic judgments, and any proposed task or obligation (queued and never auto-dispatched).

Postponed, with entry criteria:
- Temporal: any trigger listed in dB §"When Temporal", followed by its five adoption conditions.
- Adaptive selector: at least two independently authored capabilities for one predicate, plus an exception stratum the fixed recipe misses. It then enters as an ablation arm (dC). The threshold of two is my choice.
- Second sealed lane: only if dA's arm (b) beats both (a) and (c).
- Ideation recipe: 10 candidates from 5 lenses with two reserved pilots, admitted only when a user brings an ideation job (S09; G4).
- Third-party executable code: only after S05's marked-record falsifier passes through delegation, retry, cache and export.
- Hub, public Arena, Studio, Atlas: after S11's H4 test (outside contributor) and H3 test (repeat use) pass.

Remove: the 55-role catalogue as a deliverable; Success Connector, Charismatic Champion, Writer's Dream, Learning Studio, Multiagent Synthesizer and Decision Arena (G3 §b); the four-pass `scope_plan` (V4 §21.2); "conference_ready" and "independently reviewed" labels; the custom Local Arena; and any manifest protocol beyond the ledger, bundle and fixture schemas.

Risk: D is the union of every concession. Steps 1–6 already fill the 8–12-week window, and the first item to cut, if needed, is flow labels beyond the broker check.

## 4. Preserved disagreements

1. Temporal vs an embedded runner later. S03 accepts Temporal at lab scale. S05 sees a larger trusted base. S07 objects on installation grounds (G2 §a). No evidence exists beyond documentation (verify/engineering.md #5) and S03's constructed simulation. Consequence: D's code must stay activity-shaped. Settling test: dB's reverse falsifier, run once a trigger fires.
2. Primary endpoint. S04: acceptable briefs, which need expert labels. S10: share of claims at R3 or above judged correct, which favours fewer claims (G1 §a). S11: recall on seeded errors at precision ≥0.8, cheap but open to S02's planted-defect objection. S08: whether humans catch errors, since machine recall can rise while decisions get worse. For v1 I default to S11's endpoint because it is feasible. This is a choice, not a finding. Settling test: run S11's benchmark and S08's 12-person pilot on the same seeded items, and check whether machine recall predicts human catch rate.
3. Whether an outside author gates the first release. S06 says yes. S11 measures the swap but will not gate on it (G3 §a). Consequence: without an outside author, there is no portability claim and nothing reaches R4. Settling test: whether one recruited author completes dC's passage-locator swap within S07's 30-minute threshold.
4. LangGraph as a comparison arm. S07 wants it. S03 sees little left for it to own, because replay re-executes LLM calls and SqliteSaver is labelled "for development" (verify/engineering.md #4; G2 §a). Settling test: S07's two-day spike on the same fault fixtures.
5. Executable outside packages in v1. S07 expects outsiders to author an extractor. S05 forbids code inside the controller. Interim position: declarative extractors, or a read-only, no-network subprocess labelled as uncontained (G2 §a). Settling test: S05's marked-record falsifier on the subprocess path.
6. Scope as metadata. G4 and S10 keep only per-claim scope fields. V4 §21.2 runs four scope passes, and §18.3 ablates scope metadata. No defence addressed this. Settling test: V4's own §18.3 ablation, comparing scope metadata with the drift gate against four passes, on the seeded scope-inflation items.

## 5. Novel or existing

| Candidate | Classification | Basis |
|---|---|---|
| Durable agent graph / resumable runner | Exists | evidence.md novelty row 1; E11, E12 |
| Effect broker with ambiguous-call hold | Exists | Contract-Centered runtime (novelty_report.md); S03's AWS reference |
| Selective claim-level invalidation | Exists | Assay, Doyle 1979, Skyframe (novelty_report.md claim 2) |
| Per-claim evidence record | Exists | Claim-Centered Research Records (novelty_report.md) |
| Blackboard / backward search over obligations | Exists | Hearsay-II, Aesop (P-C precedents) |
| Demand-driven worker creation | Exists | CAMEL CREATE_WORKER (verify/engineering.md #17) |
| Paired component-replacement comparison | Exists | 2609.39989 and related work (novelty_report.md claim 3) |
| Flow labels and taint for agents | Exists | CaMeL, multi-CaMeL (verify/papers.md #14, #17) |
| Signed bundles; RO-Crate export | Exists | in-toto, Sigstore, RO-Crate (verify/engineering.md #11–13) |
| R0–R5 reproduction ladder | Integration only | ACM badges, Turing Way (S10) |
| Obligation contract as a cross-author interchange unit | Unclear | No targeted search; depends on the swap test |
| Package digest → comparison → licensed claims, invalidated on swap | Unclear | No paper found, but the check was single-family (novelty_report.md claim 4) |
| Invalidation precision and recall over stochastic LLM verdicts | Unclear (a measurement, not a mechanism) | novelty_report.md "Suggested positioning" |

## 6. Confidence

I have moderate confidence in the negative verdicts: Temporal, the selector and the catalogue should not come first, and no proposal can make a confirmatory quality claim at feasible N. G1's arithmetic reproduces, and the proponents conceded these points. I have low confidence that D creates user value. H1–H3 (S11), invalidation usefulness under stochastic verdicts (G3 §d2) and outside-author recruitment are all untested. The six-week build estimate is my own judgment. Every participant shares one model family, so agreement here may be correlated error. The verdict stays PROVISIONAL until one non-Anthropic reviewer runs `research-review` and `kill-argument` on this file (aris_log.md, "Consequences").
