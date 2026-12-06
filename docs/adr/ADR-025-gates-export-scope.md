# ADR-025 Gates on the export path, what a PARTIAL run may render, and a computable scope order (gate G2, H06 part)

- Context: External review C (required change 2) asked for these points to be specified before code:
  1. evidence and anchor gate outcomes on the export path;
  2. when a run is partial, and which claims it may render or export as current;
  3. a scope comparison that covers unknown, overlapping and incomparable scopes.

  ADR-021 made this gate G2. G2 has other parts that belong to other handoffs: atomic invalidation and fencing (H09), gap-claim freshness (H07b and H13-lite), and export classes (H10-slim). This ADR covers only what H06 builds: the gate engine, the export policy and the scope check. The H04 controller currently ends any gated run PARTIAL with the reason "gates not evaluated". H06 replaces that placeholder.

- Decision:

  1. **A gate is a pure function with a recorded input.** It is computed as `evaluate(policy, ledger_snapshot) -> GateResult(verdict, per_claim[], reasons[])`.
     - `ledger_snapshot` is the set of current claim revisions, with their check records, reviews and objections. Its digest is the sha256 of a canonical JSON of their ids and digests.
     - The controller records a `gate.evaluated` event carrying the gate id, the policy digest, the snapshot digest and the result.
     - The same inputs always give the same result, and a bundle can recompute it.

  2. **Aggregation.** Per-claim outcomes are combined in this fixed order:
     - Any FAIL makes the gate FAIL.
     - Otherwise, the first of ERROR, BLOCKED, STALE, REVIEW_UNAVAILABLE and PROVISIONAL that appears is the gate verdict, in that order. The gate is then *unresolved*.
     - Otherwise, any WARN makes the gate WARN.
     - Otherwise the gate is PASS. NOT_APPLICABLE counts as PASS.

     REVIEW_UNAVAILABLE never maps to PASS or WARN.

  3. **A claim that fails is not a gate that fails.** A deterministic check that fails on a claim sets that claim's `support_status`, for example to `contradicted` or `unsupported`. It does not fail the run. `brief.v1` fails only when the ledger breaks the policy, for example when a claim is `supported` while one of its deterministic checks FAILs, or while it has an open counterexample objection with evidence. That is an integrity fault, so the run ends FAILED. Unresolved gates end the run PARTIAL. PASS and WARN allow COMPLETED.

  4. **Export path.** Two exports exist:
     - the *report export*, which is the rendered brief;
     - the *bundle export*, which is the audit record.

     Both look up the newest `gate.evaluated` record for each required gate (`evidence_gate` and `export_gate`). Each is fenced against the current ledger: if the snapshot digest in the record differs from the current ledger digest, the gate is re-evaluated before export. An exporter never uses a stale verdict.

     | Run outcome | Report export | Bundle export |
     |---|---|---|
     | COMPLETED (all required gates PASS or WARN, `export_gate` PASS or WARN) | Allowed. WARN reasons are listed in the header | Allowed, `completion: complete` |
     | PARTIAL | Allowed only with `completion: partial`. The header says "PARTIAL, not complete" and names each unresolved gate and its reason | Allowed, `completion: partial` |
     | FAILED | Refused | Allowed, `completion: failed` (audit only) |
     | `export_gate` FAIL (anchor check failed) | Refused, whatever the run outcome | Allowed. The bundle records the refusal |

  5. **What renders as current.** A claim appears in the main body of a report only if all of these hold:
     - its status is `current`;
     - its latest revision is in the snapshot the gate evaluated;
     - its support status came from checks;
     - every per-claim outcome required by the policy is PASS or WARN.

     Every other claim appears only in a fixed section, chosen by its state:

     | Claim state | Section |
     |---|---|
     | `not_checked` | Not checked |
     | Has an open or `unresolved_disclosed` objection | Unresolved |
     | `stale` | Stale, not current |
     | Narrowed | Narrowed, with the narrowed scope |
     | Withdrawn | Withdrawn |

     The anchor check (`export_gate`) fails the export if:
     - a claim outside the current set appears in the body;
     - any factual sentence lacks an anchor;
     - a computation claim without an execution record (ADR-024 §5) is stated as a result.

     These rules are the same for COMPLETED and PARTIAL runs. A PARTIAL run renders fewer claims as current. It does not render them with weaker rules.

  6. **Scope order.** `compare(claimed, evidence)` returns one of EQUAL, NARROWER, WIDER, OVERLAPPING, INCOMPARABLE or UNKNOWN. It compares four dimensions, then combines them.

     - **level:** the order is `hyperlocal < local < domain < global`.
     - **subject:** two subjects are EQUAL after Unicode NFKC normalisation, case folding and whitespace collapse. A `parent_scope_id` chain in the run's scope registry can make one subject NARROWER than another. Otherwise the subjects are INCOMPARABLE. No model judges whether two subjects are the same.
     - **time_window:** an ISO 8601 interval `start/end`, where each end is a year, a year and month, or a full date, and `..` marks an open end. Each end is widened to its full precision (2024 means 2024-01-01 to 2024-12-31). The result is interval containment: equal, inside (NARROWER), contains (WIDER), overlapping, or disjoint (INCOMPARABLE). A string that does not parse gives UNKNOWN.
     - **population:** EQUAL after the same normalisation as subject, or NARROWER through the registry. Otherwise INCOMPARABLE.
     - **Missing values,** for time_window and population:
       - present on both sides: compare as above;
       - missing on both sides: EQUAL;
       - present only on the evidence side: WIDER, because an unqualified claim asserts more than bounded evidence shows;
       - present only on the claim side: UNKNOWN, because the evidence does not say what it covers.
     - **Combining dimensions:**
       - any INCOMPARABLE gives INCOMPARABLE;
       - otherwise any WIDER gives WIDER, even if another dimension is narrower;
       - otherwise any OVERLAPPING gives OVERLAPPING;
       - otherwise any UNKNOWN gives UNKNOWN;
       - otherwise any NARROWER gives NARROWER;
       - otherwise EQUAL.

     Policy (I12, T-INV-6):

     | Result | Gate outcome | Objection |
     |---|---|---|
     | EQUAL or NARROWER | PASS | None |
     | WIDER | FAIL for that claim's scope check; the claim cannot stay `supported` | `scope_inflation` |
     | OVERLAPPING, INCOMPARABLE or UNKNOWN | WARN | `scope_unverified` (new objection kind), listed in the brief |

     A human resolves a WIDER result with `ih claim narrow`, which creates a new revision with a narrower claimed scope. A human resolves INCOMPARABLE by adding a registry link or by narrowing.

     The WARN level for UNKNOWN is deliberate. Most sources do not state a population or a time window. Failing on that would block nearly every brief and teach users to ignore the gate. The cost is that a WARN brief can carry claims whose scope was not shown to match the evidence. The brief lists every such claim, so the gap is disclosed, not hidden.

- Schema change: `objection.kind` gains `scope_unverified`. The models are regenerated.

- Conformance tests (H06):
  - `tests/gates/test_aggregate.py`: a table over every verdict pair, including REVIEW_UNAVAILABLE never giving PASS.
  - `tests/gates/test_scope.py`: a table over each dimension and each missing-value case, the combination rule, and T-INV-6.
  - `tests/gates/test_export_path.py`:
    - a stale gate record is re-evaluated before export;
    - a PARTIAL run renders only current claims and carries the partial header;
    - a FAILED run gets no report;
    - an anchor failure refuses the report but not the bundle;
    - a stale claim in the body fails the anchor check;
    - a claim that fails its check is not a gate that fails.
  - The controller test: the "gates not evaluated → PARTIAL" placeholder is replaced, and COMPLETED needs every required gate PASS or WARN.

- Alternatives:
  - (a) Have a model judge subject and population equivalence. Rejected: an LLM output would then decide a gate outcome (I1). A model may *propose* a registry link, which a human approves.
  - (b) Treat UNKNOWN scope as FAIL. Rejected for the reason in point 6. It can be revisited if the E-series fixtures show scope mismatches that WARN lets through.
  - (c) Refuse report export for PARTIAL runs. Rejected: the product would then produce nothing useful whenever one review is unavailable. Rendering fewer claims under the same rules, under a visible header, is the honest middle ground.

- Status: Proposed 2026-12-06, implemented in H06. It fills a gate the external review opened and does not change product scope. The owner can object.

## Amendment (implementation, 2026-12-06)

- **`blocking_verdicts`.** The workflow's per-gate `blocking_verdicts` list cannot weaken point 2. Every verdict other than PASS, WARN and NOT_APPLICABLE leaves the gate unresolved, whether the list names it or not.
- **WIDER scope, made consistent with point 3.** A WIDER claim keeps its objection open and is capped at `partially_supported`. It appears in the Unresolved section until a human narrows it. The gate FAILs only if the ledger still marks such a claim `supported`, which is an integrity fault.
- **Disclosed objections.** `scope_unverified` objections are created as `unresolved_disclosed`. A claim with only disclosed objections can appear in the body. Each disclosed objection must be named in a `discloses` list on a body sentence, or the anchor check fails (I11). An `open` objection still moves its claim to Unresolved.
- **The rendered document format** (`brief-document.v1`) is defined in `src/intelligence_harness/gates/export.py`. The anchor check reads its structure, not prose.
- **After the H06 review.**
  - **Unsupported and contradicted claims** go to the Unresolved section, never the body. Each one also carries an open citation or arithmetic objection opened by the controller (review M4).
  - **The anchor check binds content as well as structure (review M6).**
    - Every sentence outside the header and legend has exactly one anchor and reproduces that claim's text exactly. The `factual` flag is ignored.
    - The header and legend come only from fixed templates.
    - An anchor to an older revision is a FAIL.
    - A body claim whose text asserts that something passed, ran or was reproduced fails, because v0.1 has no execution records (I3).
  - **A FAIL evidence gate refuses the report** whatever the run's state (review M7).
  - **The export fence** compares the policy digest as well as the snapshot digest (review m3).
  - **A malformed policy or document** gives an ERROR verdict instead of an exception (review m11).
