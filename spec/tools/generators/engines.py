"""Generate docs/engines/*.md (one package spec per original V4 engine/service). python3 -I tools/generators/engines.py ."""
import sys, pathlib
R = pathlib.Path(sys.argv[1]); out = R / "docs/engines"; out.mkdir(parents=True, exist_ok=True)
E = [
 ("creativity-flourisher", "Creativity Flourisher", "6.1", "workflow package", "v0.2–v0.3", "Gap-driven ideation: frozen lenses, candidate records, reversible clustering, feasibility screen, novelty dossier, two reserved pilots (top + random from a different cluster).",
  "ideation brief, corpus, budget", "candidates (schemas/candidate), novelty dossiers, pilot results with selected/attempted/executable/informative/reproduced counts", ["divergent_innovator (absorbs 21–24 as lenses)", "feasibility_prosecutor", "novelty_prosecutor", "prototype_engineer", "evidence_auditor"],
  ["Up to 200 candidate records (configurable max); 10 by default until the paired test justifies more", "Lenses frozen before generation; uncovered shards recorded", "Distinct low-score candidates preserved", "Pareto selection; no single opaque score"],
  "After deep-research-dossier; a user brings an ideation job.", "07 §4 paired study (10 vs 40 vs single model) on reproduced informative pilots per brief."),
 ("deep-research", "Research discovery (V4 §7.1) / Scientific Discovery front half (Vision §7.1)", "7.1", "workflow package", "v0.2", "Multi-scope landscape lanes, literature, negative evidence, evidence map, gap map, counterexamples, claim-verified dossier.",
  "research question, constraints", "dossier, evidence map, gap map, coverage receipts, bundle", ["intake_analyst", "global_intelligence_scout", "domain_cartographer", "local_context_analyst", "literature_archaeologist", "negative_evidence_hunter", "investigator", "evidence_auditor", "counterexample_reviewer", "adjudicator", "report_writer"],
  ["Sealed lanes on disjoint source families", "Shared-source agreement not counted as corroboration", "Uncovered scope disclosed"], "v0.2 (H13).", "E8 (11 §4.8)."),
 ("success-connector", "Success Connector", "6.2", "domain package", "later", "Analyse documented successes and failures for transferable mechanisms.",
  "cohort definition, public outcome records", "Success Pattern Dossier with denominators, bias flags, alternative explanations", ["success_pattern_analyst"],
  ["Record cohort denominators", "Flag survivorship bias when denominators are missing", "Distinguish correlation from causation", "No invented 'winning formula'"], "A user brings a cohort question with obtainable denominator data.", "Acceptance: V4 §25 test 44 plus seeded survivorship cases."),
 ("writers-dream", "Writer's Dream", "6.3", "optional capability package (user-controlled)", "later", "Help a person write in their own voice from approved samples.",
  "immutable human samples, approved style feedback, factual claims from the ledger", "drafts with diffs; factual sentences anchored to claims", ["human_voice_editor"],
  ["Human reference samples never modified", "AI prose never added to the reference corpus", "Modes: minimal_intervention, voice_match, structural_rewrite", "Factual content only from ledger claims", "No fine-tuning on tiny samples"], "A user opts in for a writing job; runs only on their own samples.", "Blind human preference against the user's own unassisted edits; zero factual drift against anchored claims."),
 ("audience-analysis", "Charismatic Champion → public-rubric and audience analysis", "6.4", "optional capability package", "later", "Map official rubrics and public criteria to a project's genuine, evidenced strengths, and flag weak or overclaimed points.",
  "official rubric, public criteria, the project's ledger", "criterion-to-evidence map, missing strengths, claims to qualify", ["audience_alignment_analyst"],
  ["Official and public material only", "No inference of private preferences or vulnerabilities of named people", "No fabricated credentials or social proof", "Must surface material weaknesses"], "A user brings a submission with a public rubric.", "Seeded overclaims caught; zero use of non-public personal information (policy pack test)."),
 ("integrity-policy", "Ethical Edge", "6.5", "policy package", "v0.1 (as policy pack)", "Deterministic integrity rules: no fabricated citations, users, reviews or social proof; no dark patterns; disclose unresolved objections.",
  "any report or workflow", "block/allow decisions with reasons", ["competitive_integrity_analyst (catalogue, advisory only)"],
  ["Rules deterministic and versioned", "Policy digest is a dependency of every gate verdict"], "Shipped in v0.1.", "Rule unit tests (12 §8)."),
 ("multiagent-synthesizer", "Multiagent Synthesizer", "6.6", "runtime function + future ecosystem capability", "within-run: v0.1; cross-team: later", "Within a run: sealed findings, release at joins, approved-artifact exchange. Across teams: discovery and contracts for collaboration between independent projects.",
  "sealed branch results; later, team capability descriptions", "join outputs; later, exchange contracts and joint variants with both lineages", ["controller (within run)"],
  ["Original findings immutable", "Only approved artifacts exchanged", "No all-to-all chat", "Joint variants keep both parent lineages"], "Cross-team: after the public package index has outside contributors (H4).", "Exchange resolves an objection that survived both branches (Proposal A test)."),
 ("change-and-invalidation", "Manual Pipeliner + Gluer (deterministic part) + Evidence Radar", "6.7–6.9", "controller service", "v0.1 (Radar: later)", "Turn human edits, source/package/policy/scorer revisions and revoked grants into change requests; compute impact; mark dependents stale; run deterministic coherence checks. Radar adds scheduled source watching.",
  "change request", "impact, stale claims, reopened tasks", ["controller; semantic coherence via evidence_auditor"],
  ["Severity from structural diff, not LLM", "S3/S4 wait for approval", "Unaffected work preserved", "Contradictions preserved, not smoothed"], "Shipped in v0.1; Radar after E3 measures invalidation.", "T-CH-1…6; E3."),
 ("proof-lab", "Proof Lab", "6.10", "workflow package", "later", "Derivations, counterexample search, formal checks (ARIS proof-writer, proof-checker, lean-formalize patterns).",
  "statement, assumptions", "proof artifacts with checker receipts", ["mathematical_formalist"], ["A proof counts only with a checker receipt (Lean or equivalent) or is labelled informal"], "A user brings a proof obligation.", "Fraction of obligations closed with a machine-checked receipt."),
 ("build-lab", "Build Lab", "6.10", "workflow package", "v0.3", "Implementation, tests and reproducible prototypes inside the sandbox; shares the experiment bridge.",
  "experiment plan or feature spec", "code, test receipts, environment manifests", ["prototype_engineer", "software_engineer (merged)", "experiment_operations_engineer (controller)"],
  ["Sanity-first", "Bounded repair: 2 patches + 2 reimplementations", "Network off by default"], "v0.3 with computational-claim-check.", "Repair-loop bound tests; T-INV-3."),
 ("decision-arena", "Decision Arena", "6.10", "workflow package", "later", "Compare competing strategies with explicit assumptions and evidence; never unstructured debate.",
  "options with assumptions", "comparison with objections and evidence per option", ["alternative_advocate (merged into counterexample_reviewer)", "adjudicator"], ["No voting; supported minority positions preserved"], "A user brings a multi-option decision.", "Planted decisive assumption detected."),
 ("learning-studio", "Learning Studio", "6.10", "optional capability package", "later", "Explanations, prerequisite maps and misconception checks grounded in ledger claims.",
  "topic, learner level", "explanations anchored to claims; misconception probes", ["(new package; no V4 role)"], ["Every factual sentence anchored to a ledger claim"], "A user brings a learning job.", "Seeded misconception detection; anchor check."),
 ("document-foundry", "Document Foundry", "6.10", "renderer + role", "v0.1", "Reports, appendices and reproducibility bundles.",
  "ledger snapshot", "brief/dossier, bundle, RO-Crate", ["report_writer"], ["Anchor check before export", "Stale claims never rendered as current"], "Shipped in v0.1.", "T-REP-1…3; T-BUN-1…4."),
 ("experiment-bridge", "Experiment bridge (V4 §7.2)", "7.2", "workflow package", "v0.3", "Plan → smallest runnable spine → review → sanity run → integrity pre-check → approved full run → result-to-claim.",
  "sealed experiment contract", "results, receipts, R-levels", ["experimental_designer", "prototype_engineer", "methodology_auditor", "independent_replication_engineer", "evidence_auditor"],
  ["Contract sealed before running", "Approval before paid or external compute", "Simulated results never labelled real-world validation"], "v0.3.", "computational-claim-check E2E; seeded integrity faults."),
]
idx = ["# Engine and capability packages", "", "Every engine and service named in V4 §6–7 is kept here as an individually documented package with a status. Summary and rationale: [../05-engines.md](../05-engines.md).", "", "These are package summaries, not implementation specifications. Only the v0.1 items (integrity policy, change-and-invalidation, document foundry, within-run synthesis) and the v0.2 deep-research workflow are specified to implementation depth elsewhere (docs/01, docs/07, handoffs). Each deferred package needs a full specification and its own handoff before it is built.", "", "| Package | Original | Type | Status |", "|---|---|---|---|"]
for slug, name, sec, typ, rel, purpose, inp, outp, roles, safeguards, entry, ev in E:
    md = [f"# {name}", "", f"Original: V4 §{sec} · Package type: {typ} · Release: **{rel}**", "", f"Purpose: {purpose}", "",
          "| Field | Value |", "|---|---|", f"| Inputs | {inp} |", f"| Outputs | {outp} |", f"| Roles used | {'; '.join(roles)} |",
          f"| Entry criteria | {entry} |", f"| Evaluation | {ev} |", "", "## Safeguards carried from the originals", ""] + [f"- {x}" for x in safeguards] + ["",
          "Status meanings and the promotion rule: [../03-role-registry.md §3](../03-role-registry.md). This is a package summary, not an implementation specification; nothing here is implemented."]
    (out / f"{slug}.md").write_text("\n".join(md) + "\n")
    idx.append(f"| [{name}]({slug}.md) | V4 §{sec} | {typ} | {rel} |")
(out / "README.md").write_text("\n".join(idx) + "\n")
print(len(E))
