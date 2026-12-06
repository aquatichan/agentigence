# H06 completion report

- Commits:
  - 6e8ab53: gate ADRs 024/025.
  - aec0ab2: the implementation.
  - The review-fix commit that adds this report.
- Scope:
  - The claim ledger, with revisions, evidence and declared dependencies.
  - Deterministic checkers: source existence from records, locator bytes, and number/unit/edition.
  - R0–R2 levels per ADR-024.
  - The pure gate engine, with `brief.v1` and `export.v1` per ADR-025.
  - The controller hook `LedgerGates`. It replaces H04's "gates not evaluated → PARTIAL" placeholder.
- Tests run: the whole suite (415), offline inside `unshare -rn`, Python 3.13, all pass. ruff, ruff format and mypy --strict (src and tests) are clean. The models are up to date and the spec self-check passes. CI results are linked from PROGRESS.md.

| Test id | Where | Result |
|---|---|---|
| T-INV-3 | `test_t_inv_3_computation_claim_without_execution_record_is_r0`, `test_m6_t_inv_3_execution_assertion_never_renders_as_current` | pass |
| T-INV-5 | `test_t_inv_5_semantic_reproduced_text_does_not_raise_level`, `test_forged_check_record_in_a_snapshot_does_not_count` | pass |
| T-INV-6 | `tests/gates/test_scope.py::test_t_inv_6_*` and the dimension tables | pass |
| T-EV-1 | `test_r1_needs_an_existence_record`, `test_b1_*` (model output, 404, 500) | pass |
| T-EV-2 | `test_r2_breaks_on_mismatched_quote_digest_and_opens_citation_objection`, `test_b2_*`, `test_m4_*` | pass |
| T-EV-3 | `test_t_ev_3_*`, `test_m5_t_ev_3_needs_a_real_conversion`, `test_m5_numeric_false_passes` | pass |
| T-IND-1/2 | `test_t_ind_1_*`, `test_t_ind_2_*`, `test_m8_*` | pass |
| T-BUN-2 | `test_t_bun_2_levels_recomputed_from_bundle_json_equal_stored` | pass, in part (see open issues) |
| ADR-024 fixtures | `tests/ledger/test_levels.py`, one passing case and one case that breaks a single clause | pass |
| ADR-025 | `tests/gates/test_gates.py` (aggregation over all verdict pairs, brief.v1, export.v1, export decision, controller wiring) | pass |

- Tests not run, and why:
  - **T-EV-4** ("every material claim in the brief has a support status and an R-level") needs the brief workflow end to end. That is H08.
- Deviations from the handoff:
  1. Policies are JSON files at `src/intelligence_harness/policies/*.json`, not `policies/*.yaml`. The project has no YAML dependency, and workflows are already JSON. They ship in the package.
  2. Checker manifests live at `src/intelligence_harness/packages/*/agentigence.json`, so they ship in the wheel. A checker's digest covers its manifest and its code (ADR-024 amendment).
  3. Checks are recorded by the controller with a `check.recorded` event, not as `local_deterministic` attempts (ADR-024 amendment).
  4. The rendered-document format (`brief-document.v1`) is defined here, because the anchor check needs it. Rendering itself is H08/H10-slim.
  5. Schema v3 has no migration from v2. Pre-release databases must be recreated.
- Measurements: about 2,000 lines of source and 1,600 lines of tests added. Model spend is $0, because H06 makes no LLM calls.
- Open issues and risks:
  - **The number checker is a lexical heuristic.** It now fails closed on what it cannot read on the claim side (ERROR, so the claim is `not_checked`). It has not been measured against real documents. Numbers written as words and compound units are not parsed.
  - **The execution-assertion rule is a word list.** A renderer could phrase around it. The structural rule that a computation claim never renders as current does not depend on wording.
  - **T-BUN-2 is partial.** The bundle snapshot holds no attempts or ingest events, so R1(a) is trusted from the source record and not re-verified offline. This is fixed when the bundle carries those records (H10-slim/H12).
  - **No automatic STALE on a source change.** That is invalidation, H09 (gate G2).
  - **No review is labelled "independent" in v0.1,** because no catch-rate evaluations exist yet (I9).
- Review: [docs/reviews/2026-12-06-H06-review.md](../reviews/2026-12-06-H06-review.md). 2 blockers and 8 majors were found and fixed with regression tests.
