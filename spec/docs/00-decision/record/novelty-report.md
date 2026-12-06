# Novelty Check Report (ARIS `novelty-check`, run 2026-12-05)

Execution record: Phases A, B and D executed by the session executor (Claude, Anthropic family). Phase C cross-model verification: **REVIEW_UNAVAILABLE**. No Codex, Antigravity, Grok or claude-review MCP route was connected, and no reviewer was substituted. The verdict below is therefore a single-family, executor-side judgment under the NOVELTY VERDICT LIMITS. `verify_papers.py` was not resolved in this session; every paper below was opened directly (arXiv abstract page or NeurIPS virtual page) during this run, and nothing was taken from memory.

### Proposed Method
A local-first agent runtime that stores, for every accepted research claim, the exact evidence revisions, package digests, scorer/policy versions and model identities it read, and marks only dependent claims and verdicts STALE when one of those changes. It combines this with offline paired comparisons of interchangeable third-party agent packages, so replacing a package invalidates exactly the claims its comparison supported.

### Core Claims
1. Claim-level read-set / dependency graph for agent-produced claims. Closest: Claim-Centered Research Records (Li et al., NeurIPS 2026 MATH-AI workshop) stores per-claim dependencies, evidence, review status and failed routes in an AND/OR DAG. Delta: small. That record is for theoretical research and was tested on two problems; it does not describe automated invalidation.
2. Selective STALE propagation that is sound and minimal. Closest: Assay (arXiv 2609.36170, Sept 2026) binds agent claims to Merkle "cone" hashes and argues that staleness is sound and minimal, with a model-free merge gate. Also the Contract-Centered agent runtime (arXiv 2608.27086), which tracks source snapshots, schemas, policies and artifacts and itself calls this "standard dependency maintenance". Classical precedent: justification-based truth maintenance (Doyle 1979) and build-system invalidation (Bazel Skyframe). Delta: none at the mechanism level.
3. Offline paired comparison of interchangeable agent components. Closest: Component Replacement in LLM Agents (arXiv 2609.39989, scoping review of 348 studies, which finds few records establish task benefit with uncertainty), "Testing Interchangeability in LLM Agent Teams" (NeurIPS 2026), MASEval (ACL 2026 demo), NeMo Gym harness swapping. Delta: none at the mechanism level.
4. Combination: a package replacement invalidates exactly the claims its paired comparison supported, inside a research-claim runtime whose dependents include non-deterministic (LLM) semantic-support verdicts. No named paper found that contains this combination.

### Closest Prior Work
| Paper | Year | Venue | Overlap | Key Difference |
|---|---|---|---|---|
| Assay: Claims That Decay With the Code (2609.36170) | 2026 | arXiv | Claim staleness from content-addressed dependency cones; sound and minimal invalidation; model-free gate | Code claims with deterministic dependencies; no research claims, no package comparison |
| Contract-Centered Architecture for Agentic Runtimes (2608.27086) | 2026 | arXiv | Evidence/policy dependency invalidation; effect receipts after ambiguous writes; dedup scope | Enterprise runtime; held-out study specified but not run |
| Claim-Centered Research Records | 2026 | NeurIPS workshop | Per-claim DAG with dependencies, evidence, review status | Manual/agent-maintained record; no automated invalidation, no package comparison |
| Component Replacement in LLM Agents (2609.39989) | 2026 | arXiv | Paired package comparisons and attribution | Review; no runtime |
| A truth maintenance system (Doyle) | 1979 | Artificial Intelligence 12(3) | Justification-based retraction of dependent beliefs | Symbolic beliefs, not LLM verdicts |

### Overall Novelty Assessment
- Score: 4/10. The mechanism is published several times over. What is left is an integration choice: whether invalidation remains useful when the dependent verdicts come from a stochastic LLM checker and the changed input is a third-party package.
- Recommendation: **PROCEED WITH CAUTION**, as an engineering feature with no novelty or priority claim. What thins the delta is named: Assay's soundness/minimality argument transfers directly wherever dependencies are content-addressed. The delta carries only if the project measures something Assay cannot: invalidation precision and recall when dependents are LLM semantic-support verdicts, plus the re-verification cost saved on real source/package revisions.
- Key differentiator, if any: the pairing of (package digest → paired comparison → claims that comparison licensed) in one portable bundle a second author can re-run offline.
- Risk: a reviewer would cite Assay, Doyle 1979, Skyframe and the Contract-Centered runtime.

### Suggested Positioning
"Agentigence applies established content-addressed dependency invalidation (Doyle 1979; Bazel Skyframe; Assay 2026) to research claims and package comparisons, and measures how well it works when the dependent verdicts are stochastic. It claims no new algorithm."

## Addendum (2026-12-06): prior work raised by the external cross-family review

The external review (`external-review/2026-12-06-A-attack.md`) named four works this report missed. Verification status, as checked by the implementer:

| Work | Bears on | Status |
|---|---|---|
| Palinode: I. Coimbra, "Truth maintenance for LLM agents", 2026-10-22, https://italoc.dev/writing/truth-maintenance-llm-agents | Claim-level dependency invalidation: a JTMS runtime with alternative justifications, cascading retraction and an append-only transition ledger | Verified by fetching the write-up. Direct precedent for selective invalidation of agent claims. |
| Clouseau (AAAI), https://ojs.aaai.org/index.php/AAAI/article/download/6215/6071 | Commitment-based protocols as an interchange unit | Cited by the reviewer, not re-fetched |
| Gundersen and Kjensmo, AAAI 2018, https://cdn.aaai.org/ojs/11503/11503-13-15031-1-2-20201228.pdf | Degrees of reproducibility for empirical AI results | Cited by the reviewer, not re-fetched |
| Ding, Nannapaneni, Liu, Zhang, arXiv 2608.05179 (June 2026) | A survey of AI scientists and the verification gap | The paper exists. The abstract grades systems by kind of verification but does not present an explicit "ladder" as the reviewer described. |

Still not found by either search: the full chain of package digest → paired comparison → licensed claims → invalidation on swap. ADR-012 (no novelty claim) stands.
