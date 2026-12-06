# Cross-family review: triage of every finding

Source: the three external reviews in `spec/docs/00-decision/record/external-review/` (A attack, B defence, C adjudication), run by the owner in a non-Anthropic model on 2026-12-06. The decision taken on them is ADR-021.

**Verdict: no FATAL point.** A argued for rejecting D. C, which saw both A and B, rejected that as unsupported: A shows a real limitation but no evidence that the alternative works better. I agree with C. The disagreement on replanning becomes an experiment, not a rewrite.

## What I checked myself before accepting anything

| Claim | Check | Result |
|---|---|---|
| docs/11 §2 lists a 30-point gain at 25% discordance | Read the table. For paired binary outcomes, gain = p10 − p01 and discordance = p10 + p01, so gain ≤ discordance. | **Confirmed.** The 25% row's 30-point cell is impossible, and the 15% row already says so for its own case. "At 25% discordance, 20 tasks detect only about a 30-point gain" is wrong. The correct conclusion is stronger: 20 tasks detect nothing at 25% discordance. |
| Master §8 and Workflows §6 disagree on severity | docs/01 l.168 says "S4 if any grant or policy edge changed". docs/07 l.141 says "S3: a changed acceptance policy". | **Confirmed.** Fixed by ADR-022. |
| The computational R2 rule conflicts with Master §7 | docs/07 l.114 says "a passing replay gives R2". docs/01 §7 says R2 means "deterministic code re-run over stored outputs reproduces the reported value exactly". | **Confirmed.** A clean replay is a fresh execution, which is closer to R3. Left as a gating item for H06/v0.3 (G3). |
| Master §6 calls 4xx a pre-send failure | docs/01 l.139 | **Confirmed.** Already decided by ADR-016 point 3: 4xx is a response, SETTLED, and the task FAILs. |
| Palinode is prior art for claim retraction | Fetched the author's write-up (Italo Coimbra, "Truth maintenance for LLM agents", 2026-10-22). | **Verified.** It is a JTMS runtime with alternative justifications and cascading retraction, with every transition written to an append-only ledger. It weakens any novelty reading of selective invalidation further. ADR-012 already makes no novelty claim. |
| Ding et al., arXiv 2608.05179, as a "verification ladder" | Fetched the abstract. | **Partly verified.** The paper exists (Ding, Nannapaneni, Liu, Zhang, June 2026, a survey of AI scientists and the verification gap). It grades systems by autonomy level and by kind of verification, but the abstract does not present an explicit ladder. |
| Clouseau (AAAI) and Gundersen and Kjensmo (AAAI 2018) | Known venues, links given. | Not re-fetched. Listed as cited by the reviewer. |

## Findings and dispositions

Status key: **Done** means already handled in code or an ADR. **Gate** means it must be specified before the named handoff starts. **Exp** means it becomes an experiment. **Owner** means the owner decides. **Noted** means it is recorded with no action.

### C's required changes (§1), mapped to gates

| ID | Required change (C §1) | What already covers it | What is still owed | Gates |
|---|---|---|---|---|
| G1 | Recovery and commit behaviour executable for every crash state, stable effect identity, reservation reuse after pre-send failure, 4xx handling, UNRESOLVABLE consequences, commit bound to live lease/revision/cancel | Effect identity: ADR-015. NOT_SENT and 4xx/429/5xx: ADR-016. RESERVED recovery: ADR-016 amendment. Commit bound to live lease, expiry and cancellation: H04 plus the review fixes. retry_once: ADR-018. | One effect-recovery table covering ACKNOWLEDGED and SETTLED-before-commit, UNRESOLVABLE → task and run, whether a retry reuses the reservation, and revision fencing. Each row maps to an E2 case with receiver counters. | **H05** (written first, as ADR-023) |
| G2 | Completion, export and invalidation authoritative: gates on the export path, PARTIAL rendering rules, S3/S4, atomic invalidation boundary, scope comparison, gap-claim freshness | Severity: fixed now (ADR-022). Fixed-graph fan-out and skip semantics: H04. | Gate → export dependency and what a PARTIAL run may render (H06/H10-slim). A computable scope order covering unknown, overlapping and incomparable scopes (H06). Atomic invalidation and fencing (H09). Gap-claim freshness tied to negative-search receipts (H07b/H13-lite). | **H06**, **H07b**, **H09**, **H10-slim** |
| G3 | Assurance predicates by evidence: R2 conflict, rerun counts and tolerance, principal identity, which changes revoke which levels, outside-replay receipts checked directly, sealed-reviewer packet, export classes, debug logging, the v0.1 rule for executable third-party packages | v0.1 packages are declarative only (docs/01 §14, ADR-010, ADR-020). | R0–R2 predicates for sourced claims, with conformance fixtures (H06). R3+ is deferred, since sourced R3 only means bytes stay stable (ASSESSMENT §4). The zero-context reviewer's evidence packet (H07/H08). Mapping `never_export` to export classes, and `--debug-content` versus §9 (H10-slim). Computational R2/R3 (v0.3). | **H06**, **H08**, **H10-slim** |
| G4 | Repair the benchmark before freezing it: E1 precision path, abstentions, cap vs realised spend, what beating the tool-using baseline licenses, paired contrast with the right cluster unit, E3 denominator, E5 comparison, E8 sizing, and the impossible table cell | ASSESSMENT D9 already asks for a reachable E1 rule. | A full pre-registration rewrite of docs/11 before H03's split is frozen and before H11. The impossible cell is fixed now (ADR-022). | **H03 freeze**, **H11** (and owner sign-off) |
| G5 | Pin the first runnable milestones: brief roles and bindings, fan-out and join behaviour, H13's minimum dependencies after a scope cut, which claims each milestone licenses | Fan-out and join: H04 (report §deviations 2). | Role IDs and bindings for the brief (H08). An H13-lite dependency list (already in ROADMAP). A "what each milestone licenses" table (added to ROADMAP now). | **H08**, **H13-lite** |

### Decision grades (A, B, C)

| Decision | A | C ruling | Disposition |
|---|---|---|---|
| Single investigator default | SOUND | Provisional; E8 decides for the dossier | Noted. The dossier pilot keeps the single-investigator arm. |
| Brief before dossier | SERIOUS | B on build order, A on the release criterion | **Done in spirit (ADR-019)**, now stated explicitly in ADR-021. The brief is an infrastructure milestone and licenses only conformance claims. The product claim needs the discovery milestone (M3). E1 must say what result against the tool-using arm justifies the checker as a product (G4). |
| SQLite vs Temporal | SOUND | Agree | Noted |
| Scope as metadata | ADDRESSABLE | Split: gate catches overclaim, search finds omissions | **Exp**: score seeded overclaims and missing populations separately in the E8 pilot |
| 7 launch roles | SOUND | Small roster yes, "exactly seven" unsupported | Noted. The roster is a default, not a claim. |
| R0–R5 computed by controller | SERIOUS | Encoding faulty | **Gate G3**. v0.1 ships R0–R2 for sourced claims only, with conformance fixtures. |
| "Independent" label | ADDRESSABLE | E4 too weak: a rate of zero satisfies it | **Gate G4**. E4 gets a catch definition, a lower confidence bound and a false-positive limit before any label is shown. Until then the label is never shown. |
| Ideation 10 + 2 | SOUND | Defensible defaults | Noted (ideation is deferred) |

### A's alternative: a bounded adaptive runtime

- **Accepted as an experiment, not as the foundation** (ADR-021).
- Concretely: one controller-owned **follow-up slot** in dossier-lite. It accepts one typed search or check within a preset budget, after human approval. It needs no change to the fixed-graph rule, because the slot is a node in the compiled graph whose obligation is filled at run time. This is C §2's first suggestion.
- E8-pilot arms: frozen plan vs the follow-up slot, at the same spend.

### Other suggestions (C §2, B)

| Item | Disposition |
|---|---|
| Run a small H13 prototype early and check whether seeded-error recall predicts what users catch (E6) | Matches ADR-019's order: H13-lite comes right after M2. E6 joins M4. |
| Update the novelty ledger with Palinode, Clouseau, Gundersen and Kjensmo, and Ding et al. | **Done**: addendum to `spec/docs/00-decision/record/novelty-report.md`, with the verification status of each. |
| Outside-author swap: release gate or portability claim? | **Owner**, with a recommendation: it gates only the portability claim (M6), not the first release. |
| B's 10 guess-points | Each maps to G1–G5 above. Points B raised that H04 already settled: fan-out and join, skip on branch failure, lease expiry and cancellation fencing. |
