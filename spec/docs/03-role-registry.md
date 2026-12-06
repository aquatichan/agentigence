# Role registry (revised founding library)

Source of truth: [../data/roles.json](../data/roles.json), validated against [../schemas/role-contract.schema.json](../schemas/role-contract.schema.json). Decision basis: [00-decision/01-architecture-decision-report.md §4](00-decision/01-architecture-decision-report.md).

## 1. Summary

All 55 V4 roles keep a stable number, a contract file and a written disposition. None is silently dropped.

| Disposition | Count | Meaning |
|---|---|---|
| launch | 7 | Shipped in v0.1 with a full contract, prompt and evaluation. |
| controller_function | 7 | Implemented as deterministic controller code; no model. |
| merged | 11 | Duty absorbed into a launch or deferred contract. |
| deferred | 23 | Contract stub; enters at the stated release if the promotion rule passes. |
| catalogue | 7 | Unevaluated design note; no release planned. |
| removed | 0 | Out of scope; record kept. |

## 2. All roles

| # | V4 name | role_id | Disposition | Release | Note |
|---|---|---|---|---|---|
| 1 | [Project Orchestrator](roles/01-project_orchestrator.md) | `project_orchestrator` | controller_function | v0.1 | Task-graph compilation and dispatch from a fixed workflow package. An LLM may later propose a recipe, but it is queued for human approval. |
| 2 | [Intent Architect](roles/02-intake_analyst.md) | `intake_analyst` | launch | v0.1 | Absorbs V4 roles 3, 8 |
| 3 | [Scope Architect](roles/03-scope_architect.md) | `scope_architect` | merged → `intake_analyst` | v0.1 | Merged into intake_analyst; its duty is a parameter, lens or checklist item of that contract. |
| 4 | [First-Principles Analyst](roles/04-first_principles_analyst.md) | `first_principles_analyst` | catalogue | later | No first workflow uses it; kept as an unevaluated note. |
| 5 | [Strategic Forecaster](roles/05-strategic_forecaster.md) | `strategic_forecaster` | catalogue | later | Forecasting is outside the first user's job. |
| 6 | [Resource Optimizer](roles/06-resource_optimizer.md) | `resource_optimizer` | controller_function | v0.1 | Budget reservation and allocation by the effect ledger (01-master-architecture §6). |
| 7 | [Dependency Analyst](roles/07-dependency_analyst.md) | `dependency_analyst` | controller_function | v0.1 | Dependency resolution and stale propagation by the dependency index. |
| 8 | [Ambiguity Resolver](roles/08-ambiguity_resolver.md) | `ambiguity_resolver` | merged → `intake_analyst` | v0.1 | Merged into intake_analyst; its duty is a parameter, lens or checklist item of that contract. |
| 9 | [Stop-Criteria Designer](roles/09-stop_criteria_designer.md) | `stop_criteria_designer` | controller_function | v0.1 | Stop criteria are workflow and policy configuration written by humans, enforced by the controller. |
| 10 | [Global Intelligence Scout](roles/10-global_intelligence_scout.md) | `global_intelligence_scout` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: global-scope landscape lane. |
| 11 | [Domain Cartographer](roles/11-domain_cartographer.md) | `domain_cartographer` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: domain map lane. |
| 12 | [Local Context Analyst](roles/12-local_context_analyst.md) | `local_context_analyst` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: local-context lane (institution, region, organisation). |
| 13 | [Hyperlocal Signal Analyst](roles/13-hyperlocal_signal_analyst.md) | `hyperlocal_signal_analyst` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: optional hyperlocal lane over user-supplied artifacts (files, code, data, observations), disabled by default. |
| 14 | [Principal Investigator](roles/14-investigator.md) | `investigator` | launch | v0.1 | Launch role. |
| 15 | [Blind Investigator](roles/15-blind_investigator.md) | `blind_investigator` | launch | v0.1 | Launch role. |
| 16 | [Literature Archaeologist](roles/16-literature_archaeologist.md) | `literature_archaeologist` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: literature retrieval lane. |
| 17 | [Source Provenance Auditor](roles/17-source_provenance_auditor.md) | `source_provenance_auditor` | controller_function | v0.1 | Source existence, retrieval and hash checks become the deterministic `source_check` package; no LLM. |
| 18 | [Frontier Intelligence Analyst](roles/18-frontier_intelligence_analyst.md) | `frontier_intelligence_analyst` | deferred | later | Deferred to later: monitoring service (former Evidence Radar) after invalidation is validated. |
| 19 | [Negative Evidence Hunter](roles/19-negative_evidence_hunter.md) | `negative_evidence_hunter` | deferred | v0.2 | Deferred to v0.2: deep-research-dossier: negative-evidence lane. |
| 20 | [Divergent Innovator](roles/20-divergent_innovator.md) | `divergent_innovator` | deferred | v0.2 | Deferred to v0.2: ideation workflow; absorbs lens roles 21–24. |
| 21 | [Cross-Domain Analogist](roles/21-cross_domain_analogist.md) | `cross_domain_analogist` | merged → `divergent_innovator` | v0.2 | Merged into divergent_innovator; its duty is a parameter, lens or checklist item of that contract. |
| 22 | [Constraint Inverter](roles/22-constraint_inverter.md) | `constraint_inverter` | merged → `divergent_innovator` | v0.2 | Merged into divergent_innovator; its duty is a parameter, lens or checklist item of that contract. |
| 23 | [Design-Space Mapper](roles/23-design_space_mapper.md) | `design_space_mapper` | merged → `divergent_innovator` | v0.2 | Merged into divergent_innovator; its duty is a parameter, lens or checklist item of that contract. |
| 24 | [Idea Recombination Architect](roles/24-idea_recombination_architect.md) | `idea_recombination_architect` | merged → `divergent_innovator` | v0.2 | Merged into divergent_innovator; its duty is a parameter, lens or checklist item of that contract. |
| 25 | [Opportunity Strategist](roles/25-opportunity_strategist.md) | `opportunity_strategist` | catalogue | later | Opportunity strategy belongs to a future domain pack. |
| 26 | [Success Pattern Analyst](roles/26-success_pattern_analyst.md) | `success_pattern_analyst` | deferred | later | Deferred to later: domain pack (former Success Connector) with denominator controls. |
| 27 | [Audience Alignment Analyst](roles/27-audience_alignment_analyst.md) | `audience_alignment_analyst` | deferred | later | Deferred to later: public-rubric and audience analysis package (reframed Charismatic Champion): official criteria and public material only; no inference of private preferences. |
| 28 | [Competitive Integrity Analyst](roles/28-competitive_integrity_analyst.md) | `competitive_integrity_analyst` | catalogue | later | Becomes a policy pack (deterministic integrity rules), not a role. |
| 29 | [Systems Architect](roles/29-systems_architect.md) | `systems_architect` | deferred | later | Deferred to later: engineering workflows. |
| 30 | [Mathematical Formalist](roles/30-mathematical_formalist.md) | `mathematical_formalist` | deferred | later | Deferred to later: Proof Lab workflow. |
| 31 | [Experimental Designer](roles/31-experimental_designer.md) | `experimental_designer` | deferred | v0.3 | Deferred to v0.3: experiment workflow. |
| 32 | [Prototype Engineer](roles/32-prototype_engineer.md) | `prototype_engineer` | deferred | v0.3 | Deferred to v0.3: experiment workflow; absorbs 33. |
| 33 | [Software Engineer](roles/33-software_engineer.md) | `software_engineer` | merged → `prototype_engineer` | v0.3 | Merged into prototype_engineer; its duty is a parameter, lens or checklist item of that contract. |
| 34 | [Data Engineer](roles/34-data_engineer.md) | `data_engineer` | deferred | v0.3 | Deferred to v0.3: data preparation inside experiment workflow. |
| 35 | [Optimization Engineer](roles/35-optimization_engineer.md) | `optimization_engineer` | deferred | later | Deferred to later: optimisation workflows. |
| 36 | [Benchmark Designer](roles/36-benchmark_designer.md) | `benchmark_designer` | deferred | later | Deferred to later: benchmark authoring stays human-led until Arena entry criteria pass. |
| 37 | [Simulation Engineer](roles/37-simulation_engineer.md) | `simulation_engineer` | deferred | later | Deferred to later: simulation workflows. |
| 38 | [Experiment Operations Engineer](roles/38-experiment_operations_engineer.md) | `experiment_operations_engineer` | controller_function | v0.3 | Sandboxed experiment runner (v0.3), owned by the controller. |
| 39 | [Chief Falsification Officer](roles/39-counterexample_reviewer.md) | `counterexample_reviewer` | launch | v0.1 | Absorbs V4 roles 44, 47 |
| 40 | [Novelty Prosecutor](roles/40-novelty_prosecutor.md) | `novelty_prosecutor` | deferred | v0.2 | Deferred to v0.2: ideation-and-novelty workflow. |
| 41 | [Feasibility Prosecutor](roles/41-feasibility_prosecutor.md) | `feasibility_prosecutor` | deferred | v0.2 | Deferred to v0.2: ideation-and-novelty workflow. |
| 42 | [Methodology Auditor](roles/42-methodology_auditor.md) | `methodology_auditor` | deferred | v0.3 | Deferred to v0.3: experiment integrity audit. |
| 43 | [Failure-Mode Analyst](roles/43-failure_mode_analyst.md) | `failure_mode_analyst` | catalogue | later | Failure-mode analysis for engineering workflows; unevaluated. |
| 44 | [Assumption Breaker](roles/44-assumption_breaker.md) | `assumption_breaker` | merged → `counterexample_reviewer` | v0.1 | Merged into counterexample_reviewer; its duty is a parameter, lens or checklist item of that contract. |
| 45 | [Security and Privacy Reviewer](roles/45-security_and_privacy_reviewer.md) | `security_and_privacy_reviewer` | catalogue | later | Security review is human plus deterministic policy (12-security-governance.md); an LLM reviewer is optional and advisory. |
| 46 | [Bias and Fairness Auditor](roles/46-bias_and_fairness_auditor.md) | `bias_and_fairness_auditor` | catalogue | later | Bias audit needs domain-specific fixtures first. |
| 47 | [Alternative Advocate](roles/47-alternative_advocate.md) | `alternative_advocate` | merged → `counterexample_reviewer` | v0.1 | Merged into counterexample_reviewer; its duty is a parameter, lens or checklist item of that contract. |
| 48 | [Evidence Forensics Auditor](roles/48-evidence_auditor.md) | `evidence_auditor` | launch | v0.1 | Absorbs V4 roles 50, 52 |
| 49 | [Independent Replication Engineer](roles/49-independent_replication_engineer.md) | `independent_replication_engineer` | deferred | v0.3 | Deferred to v0.3: independent re-execution (R3/R4 evidence). |
| 50 | [Epistemic Auditor](roles/50-epistemic_auditor.md) | `epistemic_auditor` | merged → `evidence_auditor` | v0.1 | Merged into evidence_auditor; its duty is a parameter, lens or checklist item of that contract. |
| 51 | [Chief Adjudicator](roles/51-adjudicator.md) | `adjudicator` | launch | v0.1 | Launch role. |
| 52 | [Claim-to-Result Auditor](roles/52-claim_to_result_auditor.md) | `claim_to_result_auditor` | merged → `evidence_auditor` | v0.1 | Merged into evidence_auditor; its duty is a parameter, lens or checklist item of that contract. |
| 53 | [Coherence Architect](roles/53-coherence_architect.md) | `coherence_architect` | controller_function | v0.1 | Deterministic coherence checks (hashes, units, budget arithmetic, missing files, stale reviews). The semantic part merges into evidence_auditor. |
| 54 | [Technical Publication Director](roles/54-report_writer.md) | `report_writer` | launch | v0.1 | Launch role. |
| 55 | [Human Voice Editor](roles/55-human_voice_editor.md) | `human_voice_editor` | deferred | later | Deferred to later: optional, user-controlled writing package (former Writer's Dream): human samples immutable, AI prose never added to the reference corpus. |

## 3. Promotion rule (catalogue or deferred → shipped)

A role is promoted only when all of the following hold:

1. It is published as a package whose capability contract has at least 10 meaning fixtures, including wrong-unit, wrong-edition and scope-mismatch cases ([10-package-development.md §3](10-package-development.md)).
2. It passes conformance on those fixtures.
3. On the frozen task pack, at equal per-task budget, the workflow using it is compared against the same workflow with the generalist `investigator` doing the same duty. The comparison is paired by task with k ≥ 3 repeats and analysed as in [11-arena-and-evaluation.md §5](11-arena-and-evaluation.md). It is promoted if the pre-registered decision rule says `advance`; `inconclusive` keeps the simpler configuration.
4. An ADR records the decision.

## 4. Why not 55 active roles

The council found no evidence that any fixed role count is optimal. Kim et al. found multi-agent effects that depend on the task, from large gains on decomposable financial analysis to −39% to −70% on sequential planning. A one-developer project cannot label enough tasks to ablate 55 components with useful power: about 179 paired tasks are needed to confirm a 15-point gain at 25% discordance (council critique G1). The registry therefore stays open (Vision §20), but each role must earn its place by the rule above.
