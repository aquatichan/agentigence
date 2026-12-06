# Specification assessment

Date: 2026-12-06. Input: `Agentigence.zip` from the project files (revision 3 of the spec, extracted into `spec/`).
`spec/tools/validate_repo.py` passes: 71 instances, 365 links, 71 test ids.
The validator checks form. This document covers substance.

## 1. Verdict

The spec is unusually honest about what it has not shown, and its engineering core is sound. The core is a single-writer SQLite ledger, effects that are reserved before they are sent, SDK retries turned off, and verdicts that a model cannot raise.

The weak point is product order. As written, the first research product (H13) is gated behind evaluation experiments (H11), and the spec never says how the product finds sources. A user picks a research tool for what it retrieves. Nothing in the plan builds retrieval.

That gap matters more than anything else here. A trustworthy audit layer over weak retrieval is still weak research.

## 2. What is strong and should be kept

- Invariants I1–I14 are concrete and testable. The best of them are I1, I2, I4, I5, I8, I11 and I13.
- The effect protocol takes provider behaviour seriously. Its claims check out: both SDKs retry twice by default and neither sends an idempotency key (checked in source by the reviewer, links in `reviews/2026-12-06-architecture-same-family.md`).
- There are two axes, verdict and reproduction level. No "independent" label is allowed without a measured catch rate.
- The spec makes no novelty claim (ADR-012) and admits sample-size limits (docs/11 §2). That honesty should carry over into the README and any public claims.
- All 55 roles and 14 engines keep a written disposition. Workflows activate only what they name.

## 3. Defects (a coding agent would have to guess)

| # | Defect | Where | Effect if not fixed | Proposed fix |
|---|---|---|---|---|
| D1 | `effect_id = sha256(run_id, node_id, occurrence, input_revision)` omits the task. `locate_passages` fans out one task per claim, so every claim's first call gets the same id. `occurrence` is undefined. | docs/01 §6.1, attempt.schema | Unique-index violations or "same id, different digest" errors on the main workflow | ADR-015 |
| D2 | A definite pre-send failure may be retried "reusing the effect id", but the attempt state machine has no "failed, not sent" state, and the partial unique index allows only one non-REFUSED row per effect id. HTTP 429/5xx responses are not classified. | docs/01 §5–6, docs/13 §1 | The broker cannot implement its own retry rule | ADR-016 |
| D3 | The budget invariant gives verification tasks the reserved fraction, but no field marks a task as verification. | docs/13 §1, docs/01 §10, T-BUD-2 | The scheduler (H04) and broker (H05) must guess | ADR-017 |
| D4 | The workflow `on_failure: retry_once` conflicts with I5 (no blind retry). `tasks.max_attempts` has no source. | workflow.schema, I5 | Re-dispatch of ambiguous paid calls | ADR-018 |
| D5 | It is unclear whether node `budget.max_cost_usd` is per node or per fanned-out task. Node budgets in the brief sum to $2.90 of $3.00. Human approval waits (86,400 s) exceed run `max_wall_seconds` (900 s). | workflows/*.json | Runs refuse most calls or time out waiting for a human | ADR-017 (budgets), H04 note (wall clock excludes human waits) |
| D6 | `docs/07 §2b` (source independence and ancestry) is referenced by H13 but does not exist. Dossier lanes promise "disjoint source families" but declare `source_family: null`. | H13 §2, §5; deep-research-dossier.workflow.json | T-DR-3/7/8 have no spec to implement | Write §2b before H13 |
| D7 | H03b (LangGraph spike) depends on H02 but runs "the H05 fault fixtures", which do not exist before H05. Deterministic tasks have NULL `obligation_id`, and SQLite UNIQUE treats NULLs as distinct, so recompiling can duplicate them. | docs/14, docs/13 §1 | Spike cannot run as scheduled; duplicate tasks after recovery | Move H03b after H05; H04 enforces node uniqueness in code |
| D8 | **No retrieval layer.** There are no search or scholarly API adapters, no rate limiting, no caching, and no pinned text extraction. Locators are byte ranges, which are meaningless inside PDFs or HTML unless a versioned extractor is a declared dependency. | whole spec; `public_search` exists only as a grant enum | The first research product cannot be built from the spec | New handoff H07b (ADR-019) |
| D9 | The E1 decision rule (15-point gain with non-overlapping family-clustered CIs) is unreachable at the holdout size the task pack allows (docs/11 §2 vs §4.1). | docs/11 §4.1 | The likeliest written outcome is "treat the product as a prompt", whatever the truth | Owner decision before pre-registration: switch to a paired test with a stated minimum effect |
| D10 | Steps that need people outside the developer: a second labeler for 20% of H03 labels, two domain readers per E8 question, 5 developers (H12), 12 users (E6). | H03, H11, H12, H13 | The calendar slips on recruiting, not code | Plan recruiting now; mark these as owner tasks |
| D11 | Smaller inconsistencies: the audit report's recorded validator output says 68 test ids (now 71) and "4 workflow graphs" (5 exist); H08–H13 §9 failure conditions are thin; Inspect's `sandbox_agent_bridge()` routes model calls through Inspect's provider, bypassing the broker (I4, I5), so an exported arm is not the system under test. | docs/19, H08–H13, docs/11 §3 | Misleading audit; E1 arm (c) not comparable | Note in audit; run arm (c) through `ih`, use Inspect only for arms (a)/(b) or as a scorer |
| D12 | Found by the external review (B, C). E1–E8 statistics are under-specified: abstentions, cap vs realised spend, clustering unit, the E3 denominator, the E5 comparison and E8 sizing. The power table had an impossible cell. | docs/11 §2–5 | Pre-registration would freeze rules that can't be applied | Cell fixed (ADR-022). The rest is gate G4 |
| D13 | External review. Change severity contradicted itself (S3 vs S4 for policy changes), and 4xx was called pre-send. | docs/01 §6, §8; docs/07 §6 | Two implementations disagree on approval and charging | ADR-022 (fixed) |
| D14 | External review. Reproduction levels are not comparable across claim types: sourced R3 is one re-fetch, computational R3 is k≥3 reruns. Computational R2 (a clean replay) contradicts §7 (exact recompute). R5 doesn't imply R4. | docs/01 §7, docs/07 §3 | Users misread levels, and profiles accept the wrong evidence | Gate G3. v0.1 ships R0–R2 for sourced claims only |
| D15 | External review (A, confirmed by C). The fixed graph can't add a follow-up branch, and E3 can't detect a gap claim made stale by a new source. | docs/01 §10, docs/07 §2a, docs/11 E3 | The dossier can't chase a decisive contradiction, and gap claims go stale silently | Follow-up-slot experiment (ADR-021), gap-claim freshness (G2) |

## 4. Over-engineering for v0.1 (keep the design, defer the work)

| Item | Why it can wait | When it earns its place |
|---|---|---|
| Taint propagation (T-FLOW-2/3) | In the brief, the only destination is the model provider, which already sees everything | H13, when search queries can be derived from private text |
| in-toto statement + RO-Crate export | `bundle.json` plus `ih bundle verify` already verifies offline. A signature only means "the key holder signed" | v0.2, once someone outside asks for it |
| 32-cell fault matrix | Receivers R-a (dedup) and R-c (lookup) model features no v0.1 provider has. About 12 cells carry information | Full matrix when an adapter declares dedup or lookup |
| Per-task worker processes | v0.1 packages are declarative prompts only (ADR-010), so there is no untrusted code to isolate | When executable outside packages are admitted |
| R3–R5 levels | For sourced claims they only mean "bytes still stable". R4/R5 cannot be reached in v0.x | v0.3 computational claims |
| LangGraph spike (H03b) | Settles a disagreement about a dependency we are not adding | Optional, after H05 |

## 5. Realistic scope

The full plan as written is my estimate (not data) of 5–9 months part-time, not 14 weeks. The same-family reviewer reached the same range independently.

The re-ordered plan in `ROADMAP.md` aims to ship a first useful research product ("dossier-lite") after about 10–12 weeks of focused work. It keeps every trust property that users can see: anchored sentences, deterministic locator checks, "not checked" and "not covered" lists, coverage receipts, reserve-before-dispatch, no self-approval, and fixed graphs.

## 6. The review gate before H04

What ran first was a fresh-context review by the same model family, before H04. It found nothing FATAL.

The owner then ran the cross-family packet in a non-Anthropic model on 2026-12-06 (three chats, `spec/docs/00-decision/record/external-review/`). It also found **nothing FATAL**. The adjudication kept configuration D and required five areas to be specified before the components that depend on them are built. These are gates G1–G5 (ADR-021, ROADMAP). Its strongest criticism has two parts:
- the brief licenses only infrastructure claims, not product value;
- the fixed graph can't follow up a decisive contradiction.

Both agree with ADR-019's direction and are now explicit. Status: **gate met.**
