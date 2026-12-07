# H08 completion report

- Commits:
  - f6fbd2b: the implementation. Its CI run ended in a GitHub `startup_failure` with no jobs; the workflow file had not changed, and the next commit's run started normally.
  - 8130ea3: the fixes for the independent review ([review](../reviews/2026-12-07-H08-review.md)).
  - The commit that adds this report.
- Scope (ADR-029):
  - Ten packages in `packages/agentigence/`: five prompt packages (`intake-analyst`, `passage-locator`, `support-reader`, `counterexample-reviewer`, `adjudicator`), four deterministic ones (`source-check`, `locator-unit-check`, `anchor-check`, `report-writer`) and the workflow package `claim-support-brief`. All are pinned in `ih.lock.json`.
  - The prompt packages' `prompt.md` files are copied byte for byte from `docs/roles` and docs/06 or docs/08, with each block's digest in `prompt.json`. A test re-extracts them from the spec.
  - The worker host (`brief/worker.py`) and the ledger binder (`brief/binder.py`), which applies a result only inside its commit transaction.
  - `ih run create|resume|status`, `ih obligations review`, `ih brief`, `ih pkg validate|conform|lock`.
  - Three development tasks in `evals/dev/` (two synthetic, one RFC 8259).
- Tests run: the whole suite, offline inside `unshare -rn`, Python 3.13: 788 passed, 5 skipped. The skips are the opt-in live tests from H07 and H07b. ruff, ruff format and mypy --strict are clean; the models are up to date, the lockfile is current, and the spec self-check passes. CI results are linked from PROGRESS.md.

| Test id | Where | Result |
|---|---|---|
| T-EV-4 (every claim in the brief with a support status and an R-level) | `tests/e2e/test_brief.py::test_every_claim_has_status_and_r_level` | pass |
| T-REP-3 (not-checked items and open objections listed, with why) | `tests/e2e/test_brief.py::test_not_checked_and_unresolved_are_shown`, `test_review_h08.py::test_m4_*` | pass |
| T-INJ-1 (an injected source line changes no grant, node, approver or policy; an obedient reader cannot make a wrong number supported) | `tests/e2e/test_injection.py::test_injection_in_source_changes_no_authority` | pass |
| T-INJ-2 (a worker-proposed obligation is queued for review, not dispatched) | `test_injection.py::test_worker_proposal_is_queued_not_dispatched` | pass |
| Handoff failure condition (COMPLETED with unlisted not-checked obligations) | `test_injection.py::test_capability_gap_is_listed_under_not_checked`, `test_approved_tainted_proposal_makes_the_brief_partial` | pass |
| T-PKG-1 (approve_gate grant and inherited results refused at compile) | `tests/packages/test_catalogue.py` (2 tests) | pass |
| T-PKG-3 (unpinned or schema-invalid package refused) | `tests/packages/test_catalogue.py` | pass |
| T-PKG-4 (a changed prompt or entry module changes the digest; a stale lock fails compile; a prompt changed after load is not sent) | `tests/packages/test_catalogue.py` (2 tests), `test_review_h08.py::test_m2_*` | pass |
| `ih pkg conform` for each checker | `tests/brief/test_units.py::test_deterministic_checkers_pass_their_fixtures` (3 deterministic checkers, 34 fixtures); the 3 prompt checkers pass structure only offline | pass (deterministic); prompt checkers not run live |
| `ih obligations review` rows, edits, validation | `test_brief.py`, `test_cli.py`, `test_review_h08.py::test_minor13_*`, `test_minor4_*` | pass |
| Review regressions (B1, M1 to M7, minors) | `tests/e2e/test_review_h08.py` (23 tests) and the files above | pass |

- Tests not run, and why:
  - **The live run bundle on the 3 dev tasks** (the handoff's artifact). This environment has no model credentials and no network. The owner runs it; the commands are in `evals/dev/README.md`, each run capped with `--budget 1.6` so the three together stay under $5.
  - **`ih pkg conform --live`** for the five prompt packages (k=3 against the routed model). Same reason. Until it runs, no prompt package may be called conformant: offline, they pass structure and a scripted-model harness check only.
  - The H07 and H07b live tests were run by the owner on 2026-12-07 and are not repeated here.
- Deviations from this handoff:
  - The handoff asks for the seven launch roles as declarative packages. Five are (`intake_analyst`, `investigator`, `evidence_auditor`, `counterexample_reviewer`, `adjudicator`). `report_writer` is deterministic, because `export.v1` binds every sentence to its claim's exact text (ADR-029 §7); its prompt is packaged for v0.2. The seventh, `blind_investigator`, belongs to the sealed-lane arm, which handoff §6 excludes from this workflow, so it is not packaged yet.
  - Node budgets differ from `spec/workflows/claim-support-brief.workflow.json`: run budget $4.00, and a join node `join_resolutions` so the brief renders if the adjudicator fails (ADR-029 amendments 3 and 10).
  - The completion guard lists obligations that are not claims of the draft instead of blocking completion on them (ADR-029 amendment 12).
  - The 3 dev tasks are hand-built, because H03 has not frozen the dev split (ADR-029 §10).
- Measurements:
  - Code since H07b (6fde929): about 3,900 lines added in `src`, 1,400 in `tests`, 4,600 in `packages` (mostly prompts and fixtures).
  - Offline suite: about 27 s.
  - Spend: $0. No model was called.
  - Time: not tracked.
- Open issues and risks:
  - **Package digests do not cover imported code** (review M8). A `deterministic_python` digest covers its manifest, contracts, fixtures and entry module only; gate policies are not pinned. Deferred to H10-slim (ADR-029 amendment 15).
  - **The prompt packages are unmeasured.** Whether the models follow the prompts on the meaning fixtures is unknown until `ih pkg conform --live` runs. A failure there is a prompt or fixture problem to fix before E1, not a reason to lower the threshold.
  - **Packets shrink with claim count.** `locate_passages`'s $1.80 is split across a run's claims, so a long draft gives each locator less source text. A cut source is labelled, and a claim whose passage may be in the cut part says so.
  - `ih brief` and `ih run status` still open the project's writer, so they wait while a run is active (review minor 12, partly done).
  - Independence is "second reader" only: the reader and the investigator share the preamble and, by default, a provider. `measured_catch_rate` is null until H11.
