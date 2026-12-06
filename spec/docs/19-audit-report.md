# Verification and documentation audit (Part VII)

Audit date 2026-12-05. Auditor: the same session that wrote the repository, so this is a self-audit. No independent reviewer ran it, and a second-agent review using the review prompt in docs/02 is recommended.

## 1. Checks performed

| # | Check (mission Part VII) | Method | Result |
|---|---|---|---|
| 1 | Validate every schema | `tools/validate_repo.py`: Draft 2020-12 metaschema check on 23 schemas | Pass |
| 1b | Validate instances against schemas | Same script: 8 example instances, 5 workflow graphs, 2 package manifests, 1 capability contract, 55 role records (71 in total) | Pass, after a fix (§3, item 1) |
| 1c | Execute the SQL DDL | Ran docs/13 §1 in SQLite (Python 3.13): 21 tables created; UPDATE and DELETE on `events` blocked by triggers; invalid `mode` rejected by CHECK | Pass |
| 2 | Cross-references | Script: every relative markdown link resolves (365 links); every workflow node input refers to an earlier node; every gate and output names an existing node | Pass |
| 3 | Contradictory instructions | Manual reading plus grep for "conference_ready", "Temporal", counts of roles and engines, and success language | 2 found and fixed (§3, items 2–3); 12 contradictions in the originals recorded in reconciliation §1 |
| 4 | Every role has a contract | Script: 55 records validate against role-contract schema; 55 contract files exist; every `merged_into` target exists | Pass |
| 5 | Every workflow has handoffs | docs/07 §1 handoff table for the v0.1 workflow; deferred workflows have graphs and completion criteria but **no per-edge handoff table** | Partial (§4) |
| 6 | Every implementation phase has acceptance tests | Script: each handoff has sections 1–11; every test id referenced in docs or handoffs (68) is defined in docs/15 | Pass |
| 7 | Every major decision has evidence or an uncertainty label | ADRs 001–012 each cite evidence or carry "disagreement preserved" / "not a finding"; ledger §C maps decisions to evidence IDs | Pass, with the PROVISIONAL label applied globally |
| 8 | Citations support attached claims | 24 papers and 19 engineering claims crosschecked by fresh agents (record/verification); novelty papers opened directly | 1 wrong figure corrected (CaMeL 77%); 6 metadata corrections applied in docs/17; several rows remain partial (§5) |
| 9 | Untested assumptions | Listed in §6 | — |
| 10 | No claimed implementation or experimental success without evidence | Grep for success language across authored docs; every hit was a rule or prohibition, not a claim | Pass |

## 2. Completed deliverables

All 19 Part III items exist (README index). Also present: the Part I decision report, council record and raw deliberation files; the Part II traceability table; 23 JSON Schemas; 4 workflow graphs; an example package with contract and fixtures; 7 example instances; 13 handoffs; the repository self-check; generator scripts.

## 3. Defects found during the audit and fixed

1. `money_usd` used `multipleOf: 0.000001`, which rejects ordinary decimals such as 0.1 because of binary floating point. 17 instances failed. Fixed: the constraint was removed, and SQLite money columns became integer micro-dollars.
2. The decision report said 5 controller functions; the registry has 7. Fixed.
3. The two then-removed roles carried draft prompts. (Superseded in revision 2: both roles are now deferred packages, ADR-014.)

## 4. Missing or partial deliverables

- **Per-edge handoff tables for the deferred workflows** (`ideation-novelty`, `computational-claim-check`). Graphs and completion rules exist; edge-level payload and failure tables should be written when each workflow is promoted.
- **Meaning fixtures.** The example package has 5 sample cases. The contract requires ≥10, and real fixtures are a handoff H08 task.
- **Pydantic models, code, task pack.** These are specified, not built (H01–H03).
- **ARIS stages not executed:** `research-review`, `kill-argument`, `citation-audit`, `result-to-claim` (no reviewer MCP; REVIEW_UNAVAILABLE), and `experiment-plan` (not run because of a usage limit). Substitutes are labelled in the execution log.
- **Project conversation history** was not available. Decisions made only in conversation are not reconciled.
- **Mission Part V items with no artifact beyond design text:** Studio, Atlas, public Hub and public Arena (deferred by decision), plus memory adapters and domain packs.

## 5. Unsupported or weakly supported statements that remain

| Statement | Where | Status |
|---|---|---|
| `start_local()` downloads the Temporal CLI at runtime | ADR-004, docs/17 D05 | Reported by defence B from SDK docs; the adjudicator's fetch failed; unverified |
| MAST NeurIPS track | docs/17 B01 | Track unverified (Spotlight confirmed) |
| Co-Scientist 203-goal and 11-goal figures in the Nature version | docs/17 B10 | Confirmed only in the arXiv version |
| Lu et al. three manuscripts / withdrawal | docs/17 B09 | From the AI Scientist-v2 preprint and a Sakana post, not the Nature body |
| Assay, Contract-Centered, Claim-Centered Records, Component Replacement | docs/17 B23–B26 | Abstracts only |
| ACM badging, Thinking Machines nondeterminism figure, Miller, Bowyer | docs/17 B28, D19, D20 | Opened by seat 10's agent; not re-checked |
| All performance targets in docs/01 §13 | docs/01 | Targets, not measurements |
| Thresholds (stale recall ≥0.95, needless ≤0.20, H1 +15 points, catch-rate flip ≤10%, swap 4/5) | docs/11, docs/15 | Design choices awaiting calibration |
| Calendar in docs/14 | docs/14 | Judgment, not an estimate from data |

## 6. Untested assumptions

That a seeded task pack is representative of real drafts (seat 02's objection). That users want claim-level checking (Q6). That the effect broker's rules are each necessary (T-FM-5 will test this). That flow labels do not make ordinary tasks unusable (Q9). That one developer can complete H01–H11 in 8–12 weeks. That pinned model snapshots remain available (Q8). That obligation contracts are writable by outside authors (Q5).

## 7. Tests executed vs not executed

Executed in this session: schema metaschema validation (23); instance validation (71); workflow graph structural checks (5); link resolution; test-id coverage; handoff section structure; SQL DDL execution with trigger and CHECK tests; recomputation of the sample-size table in docs/11 §2 (matches critic G1 and the adjudicator: n≈179 at 25% discordance for a 15-point gain).

Not executed: every test in docs/15. No runtime code exists, no model calls were made, and no user studies were run. No experiment E1–E7 has been run.

## 8. Remaining risks

1. Correlated error. The council, critics, proponents, adjudicator and auditor share one model family. Mitigation: run `research-review` and `kill-argument` with a non-Anthropic reviewer on the decision report before H04.
2. Scope. D is the union of every concession, and steps H01–H11 may exceed 12 part-time weeks. Mitigation: the cut order in docs/14.
3. Weak differentiation. Every mechanism already exists. If E1 or E3 is negative, the product reduces to a prompt plus bookkeeping (ADR-001 review trigger).
4. Provider behaviour changes (retries, identity, deprecations) can silently break the effect and R-level semantics. Mitigation: re-check docs/09 facts each release.
5. Under-specified future workflows (§4) could be implemented by a coding agent beyond their contracts. Mitigation: the master prompt forbids implementing deferred items.

## 9. Revision 2 (after external review, 2026-12-05)

The project owner pasted an external review. Its findings and responses:

| Finding | Assessment | Response |
|---|---|---|
| Delivered files were flattened into one folder; 55 role files, the raw council record, examples and generators were missing; the validator could not run | Correct, and the delivery fault was the session's. 67 of 169 files were sent individually, which loses directory structure. The audit's statements described the workspace, not what was delivered. The final message said the rest stayed in the workspace but did not warn that the layout was required. | Full tree delivered as one archive with its folder structure; validator output included below |
| The first workflow narrows the product to claim verification | Correct about the risk | Decision report §3a, ADR-013; deep-research-dossier added (07 §2a, H13, E8, T-DR-1…4) |
| Removing Writer's Dream and Charismatic Champion conflates "not in the MVP" with "not in the ecosystem" | Correct | ADR-014: nothing removed; 14 engine package specs in docs/engines/; roles 27 and 55 deferred; lane roles 10, 11, 12, 16, 19 un-merged into their own packages |
| 10 candidates should not become a ceiling | Correct | 07 §4: 10 is a default, 200 the configurable maximum |
| ARIS stages incomplete; no cross-family review | Correct and already disclosed; still not fixable inside this session (no reviewer MCP) | Cross-family review packet for the owner to run in another model family |
| The "ARIS inventory" is missing from the archive | Not a repository file: `aris-inventory.json` is the owner's upload. The skill list and order are in the execution log | No change |

## 10. Revision 3 (second external review, 2026-12-05)

Fixed: a stale "or removed" in decision report §4; outdated counts in this report (now taken from the validator output below); hyperlocal scope clarified as its own optional lane (role 13 un-merged into a v0.2 package) with predefined lanes enabled or disabled at plan approval, and new lanes requiring a new workflow version (schema fields `optional`, `enabled_by_default`; test T-DR-5); and engine package files now state that they are summaries, not implementation specifications.

Validator output at revision 3 (run from the repository root and again from a fresh extraction of the delivered archive):

```
68 test ids defined; 68 referenced
71 instances validated; 365 relative links checked
PASS
```

Repository: 188 files; 23 schemas; 5 workflow graphs; 55 role files; 14 engine package summaries; 14 handoffs (H01–H13 plus H03b). Role dispositions: 7 launch, 7 controller functions, 11 merged, 23 deferred, 7 catalogue, 0 removed.
