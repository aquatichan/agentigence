# ADR-024 Assurance predicates R0–R2, defined by the records they require (gate G3 for H06)

- Context: The external review (C, required change 3) found that the reproduction levels in docs/01 §7 are stated as prose, and that docs/07 §4 gives R2 a different meaning from docs/01 §7. It asked for rerun counts, tolerance, principal identity, which dependency changes revoke which levels, and a direct receipt check for any profile that needs an outside replay. ADR-021 made this gate G3. H06 implements `compute_level`, so the predicates must be fixed first. ASSESSMENT §4 already defers R3–R5 to v0.3.

- Decision:

  1. **Inputs.** `compute_level(claim, records)` is a pure function. Its only inputs are these record kinds:
     - source records with `existence_check` and `content_digest`;
     - attempts from the effect ledger;
     - **check records**. A check record is a review with `deterministic: true` that the controller wrote from a first-party checker run. "First-party" means the checker's package digest is in the controller's checker allowlist, and the run was a `local_deterministic` attempt with the controller as actor.

     The ledger API refuses `deterministic: true` from any other writer. The function never reads semantic reviews, objection text, claim text or model output, so an LLM cannot raise a level (I8, T-INV-5). It does not trust the `deterministic` flag alone. It checks where the record came from.

  2. **Sourced claims.** These are claims of type `observation`, `inference` or `recommendation` with at least one `supports` locator. Below, "support locators" means a claim's evidence entries with `relation = supports`.

     | Level | Predicate (every clause must hold) |
     |---|---|
     | R0 | Default. It also applies when the claim has no support locators. |
     | R1 | For every support locator:<br>(a) its source has `existence_check = verified`, and that value comes from a record: a SETTLED retrieval attempt, or a `source.ingested` event for a local file, carrying the same `content_digest` as the locator;<br>(b) the source digest appears in the claim's `depends_on`. |
     | R2 | R1 holds. In addition, for every support locator there is a check record with `audit_kind = locator_match` and `verdict = PASS`, where:<br>(a) its subject digests include the locator's `content_digest`;<br>(b) its computed span digest equals the locator's `quote_digest`;<br>(c) its checker package digest equals the checker digest in the claim's `depends_on`. |

     Notes on the R2 predicate:
     - Rerun count: one. The check slices stored bytes and hashes them, so it is deterministic.
     - Tolerance: exact byte equality.
     - Principal: the controller. Principal identity first matters at R4.
     - Coverage: a claim with three support locators reaches R2 only if all three pass. The level is the minimum over the claim's support locators.

     A check record is keyed by (locator, `content_digest`, checker digest). It does not depend on the claim text, so a new claim revision with the same locators reuses the existing check records.

  3. **What R2 means for a sourced claim, stated in every bundle and brief legend.** The cited bytes exist in the pinned snapshot and say what the quote digest says. R2 says nothing about whether those bytes support the claim. That is the support status, which comes from the gate verdicts and is a separate axis. For an `inference`, R2 covers the premises' citations, not the inference.

  4. **Claims with no evidence chain.** Claims of type `assumption`, `forecast` and `abstention` are always R0. That level is correct, and the brief labels them by type, not as unreproduced.

  5. **Computational claims.** In v0.1, nothing produces execution records for computed values, so every claim of type `computation` is R0. The anchor check flags any sentence that asserts a pass, a result or a reproduction without an execution record (I3, T-INV-3). The predicates below are fixed now so that v0.3 does not redefine them:
     - R1: there is an execution record with environment digest, model snapshot, `identity_source`, input digests and output digests.
     - R2: a deterministic recomputation over the *stored* outputs reproduces the reported value exactly. This follows docs/01 §7.
     - R3: k ≥ 3 fresh re-executions by the same principal land within the tolerance sealed in the experiment contract before the first run.

     A single clean-container replay is a re-execution, so it gives R3 evidence with k = 1, not R2. docs/07 §4 is corrected to say this. It previously said a passing replay gives R2.

  6. **Cap.** In v0.1, `compute_level` never returns more than R2. Any profile or policy that needs an outside replay (R4 or higher) must check for the outside principal's signed replay receipt directly. It must not test `level >= R4`.

  7. **Revocation.** The level is computed against the claim's current revision and its `depends_on`. A dependency change affects the level as follows:

     | Change | Effect on the level | Effect on the claim |
     |---|---|---|
     | Source digest changes (re-snapshot returns different bytes) | Recomputed against the new revision. The old locators point at the old digest, so the level is R0 until new locators and checks exist | STALE (docs/01 §8) |
     | Stored snapshot bytes lost or corrupted | Unchanged, because records still hold. `ih bundle verify` reports the mismatch, and verify fails | None until verify fails |
     | Checker package digest changes | R2 → R1 until the check is re-run with the new checker | Gates re-evaluated |
     | Model, prompt or semantic-reviewer change | None. These are not inputs to the level | Semantic verdicts STALE |
     | Policy, budget or grant change | None | Gates re-evaluated (S3 or S4 per docs/01 §8) |
     | New claim revision, same locators | Check records reused | — |

  8. **Bundle check (T-BUN-2).** The bundle carries every record kind listed in point 1. Recomputing levels from the bundle must give the stored levels exactly. `ih bundle verify` also re-runs each locator check against the bundled bytes where the licence allowed them to be exported. If the bytes were not exported, verify says "R2 not re-checkable: bytes not exported" and does not pass that clause silently.

- Conformance fixtures (H06, `tests/ledger/test_levels.py`). Each predicate clause has one passing fixture and one fixture that breaks only that clause:
  - R0 with no locators;
  - R1 missing an existence record;
  - R1 with a digest absent from `depends_on`;
  - R2 with a non-first-party check;
  - R2 with a `deterministic: true` review written by a worker, which the API refuses;
  - R2 with a mismatched `quote_digest`;
  - R2 with one locator of three unchecked;
  - a checker digest bump causing R2 → R1;
  - a semantic "reproduced" text that does not raise the level (T-INV-5);
  - a computation claim with no execution record, which stays R0 and is flagged (T-INV-3);
  - the cap at R2;
  - bundle recomputation equal to the stored levels (T-BUN-2).

- Alternatives:
  - (a) Drop R-levels for sourced claims and show only the support status. Rejected. "The bytes are still there and still match" is a useful, cheap, machine-checkable fact, and the bundle needs it.
  - (b) Give sourced claims R3 for a fresh re-retrieval. Deferred. ASSESSMENT §4 notes this only shows the bytes stayed stable, and it needs a network effect per locator.

- Consequences:
  - The docs/07 §4 wording changes (spec edit, recorded here).
  - The ledger API needs a writer check on check records.
  - The brief legend must state point 3.

- Status: Proposed 2026-12-06, implemented in H06. It is within the gate's remit and changes no owner-level scope. The owner can object.

## Amendment (implementation, 2026-12-06)

- **Point 1, provenance.** Point 1 said a check runs as a `local_deterministic` attempt. In H06 it does not. An attempt row needs a task and a grant, and the controller's own checks have neither. Instead, `Ledger.run_checks` writes the review with `writer = controller` and the checker's package id and digest, and records a `check.recorded` event in the same transaction. Three things enforce this:
  - a database trigger refuses `deterministic = 1` unless the writer is the controller and a checker digest is present;
  - `Ledger.add_review` (the worker path) refuses `deterministic = True`;
  - `compute_level` also re-checks the digest against the current allowlist.
- **Checker digest.** It is `sha256` over the canonical manifest and the bytes of the checker's entry module. Editing the checker's code therefore revokes R2, as the table in point 7 says.
- **After the H06 review.**
  - **R1(a).** Only an attempt made under a `read_source` grant can make a source verified. The output of a `model_call` is never a source (review B1).
  - **R2(b).** A check record holds the span digest computed from the stored bytes. Each claim's `quote_digest` is compared with it every time, including when the record is reused. The record's own verdict only says whether the span resolved (review B2).
  - **Independence (I9).** A worker's review never carries its own identity or catch rate. The reviewer's identity comes from its SETTLED attempt, or is `caller-declared`. `measured_catch_rate` stays null until evaluation records exist, so no review is labelled "independent" in v0.1 (review M8).
