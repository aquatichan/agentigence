# ADR-029 Claim-support brief: role bindings, packages, the reviewer evidence packet, and the ledger binder (H08; gates G5 and G3 reviewer packet)

- **Context:**
  - Gate G5 (ADR-021) requires the brief's roles and bindings to be fixed before H08 is coded. Gate G3 requires the zero-context reviewer's evidence packet to be fixed too.
  - H06 built the ledger, the checkers, `brief.v1` and `export.v1`. H07 and H07b built the model adapters and the retrieval receivers. Nothing yet turns a worker's result into ledger records, and the controller never loads a package: it compares digests in the workflow with the lockfile and nothing else.
  - `export.v1` (H06 review M6) requires every sentence outside the header and legend to reproduce its claim's text exactly. A model that writes the brief's prose cannot pass that rule except by copying claim text, so a model renderer adds cost and risk and no content.
  - The development split of the benchmark does not exist yet (H03). The handoff's "3 dev tasks" need inputs from somewhere.

- **Decision:**

  1. **Bindings.** One row per node of `claim-support-brief@0.1.0`. "Binder" is controller code that runs inside the commit transaction of the node's result (§4). Model tiers come from `routing.yaml`; the binding names the tier, never a model.

     | Node | Role | Package (`agentigence/…`) | Execution | Tier | Grants (from the manifest, capped by the node budget) | What the binder writes |
     |---|---|---|---|---|---|---|
     | `snapshot_sources` | — | `source-check` | deterministic, in the worker host | — | `read_source` on `http.fetch` | One source per list entry: ingested files, fetched URLs from the attempt row only, unretrievable entries as `unverified`. Non-text media get a derived text source (ADR-028 §3). |
     | `extract_claims` | `intake_analyst` | `intake-analyst` | declarative prompt | strong | `model_call` | One ledger claim per accepted item, not checked, mapped 1:1 to the obligation the host proposed for it (`obligation_claims`, schema v5). |
     | `approve_obligations` | human | — | `ih obligations review` | — | — | Edits revise the claim with the human as actor (§6). |
     | `locate_passages` | `investigator` | `passage-locator` | declarative prompt | strong | `model_call` | A claim revision with the located evidence, the evidence scope, and dependencies on the sources, the package and the prompt. The obligation becomes `discharged` or `unmet` with the reason. |
     | `deterministic_checks` | — | `locator-unit-check` | deterministic, in the binder | — | — | `Ledger.run_checks` for the claim (locator bytes, numbers, units, edition). |
     | `semantic_support` | `evidence_auditor` | `support-reader` | declarative prompt, zero context | strong | `model_call` | One `entailment` review with `per_claim` status, scope relation and reason. Independence comes from provider-reported identities (§5). |
     | `counterexamples` | `counterexample_reviewer` | `counterexample-reviewer` | declarative prompt, fresh | strong | `model_call` | Up to 3 objections per claim, each with a located quote, or `missing_evidence` labelled as resting on the granted sources only (the reviewer has no search grant; amendment 16). |
     | `join_evidence` | — | — | join | — | — | nothing |
     | `propose_resolutions` | `adjudicator` | `adjudicator` | declarative prompt | strongest | `model_call` | One `resolution.proposed` event per proposal. Nothing is applied. |
     | `render_brief` | `report_writer` | `report-writer` | deterministic in v0.1 (§7) | — | — | The `brief-document.v1` object and its markdown, as artifacts. |
     | `anchor_check` | — | `anchor-check` | deterministic, in the binder | — | — | `export.v1` on the rendered document. A FAIL fails the task, and the node is `fail_run`. |

     The sealed-lane arm and the ideation and computational workflows are excluded (handoff §6).

  2. **Packages and the lock.**
     - Packages live in `packages/agentigence/<name>/`. Each has `agentigence.json` (validated against `package-manifest.schema.json`), its capability contracts, `prompt.md` for prompt packages, `fixtures/`, and `KNOWN_FAILURES.md`. The workflow is itself a package, `agentigence/claim-support-brief`, whose workflow file carries the real package digests.
     - **Package digest:** sha256 of the canonical JSON `{"files": {path: sha256(bytes)}, "entry": sha256(entry module bytes) | null}` over every file in the directory, `__pycache__` excluded. For a `deterministic_python` package the entry module's bytes are included, so editing the checker's code changes the digest.
     - **Load rule (T-PKG-1, T-PKG-3, T-PKG-4):** the catalogue loads a package only if its manifest is schema-valid, it is pinned in the lockfile, and its recomputed digest equals the pin. Otherwise the load is refused, and compilation fails with every reason. The manifest schema already refuses `approve_gate` (not in the effect enum) and `inherits_results: true` (`const false`). The loader also refuses a requested grant outside the role contract's grants in `spec/data/roles.json`.
     - `ih.lock.json` at the repository root pins the workflow and every package. `ih pkg lock` regenerates it. A test fails when it is out of date, like `tools/gen_models.py --check`.
     - Each prompt package's `prompt.md` is the role's system prompt from `docs/roles/*.md`, copied byte for byte, followed by the workflow block from docs/06 §3 or docs/08 §2–§4 where one exists. `prompt.json` records the digest of each copied block and the spec file it came from. A test re-extracts the blocks from the spec and compares.

  3. **The model quotes; the host locates.**
     - Investigators, readers and counterexample reviewers return verbatim quotes, never byte offsets. The host finds each quote in the pinned bytes of an authorized source: first exactly, then with whitespace runs collapsed. It then builds a `byte_range` locator whose `quote_digest` is the digest of the bytes it found.
     - A quote that is found nowhere, or in a source the task was not given, produces no locator. The result is recorded as the role's failure case ("locator does not match source bytes"; "objection without locator").
     - R2 still means only that the cited bytes exist and match the span. Whether they support the claim is the reader's call, checked by `brief.v1`.

  4. **Workers never write the ledger.** A worker returns a result envelope. The binder checks the result first:
     - authorized sources only;
     - claim text verbatim in the draft;
     - the result shape of the node's contract.

     If any check fails, the commit records `task.result_rejected` with the problems and fails the task under the node's `on_failure`. Only a result that passes is applied, in the same transaction as the commit. A stale lease therefore cannot write to the ledger, and a crash leaves either the result and its ledger records or neither.

  5. **Reviewer evidence packet (gate G3).** The host builds it from the ledger snapshot. It is stored as an artifact, and its digest is a dependency of the review.
     - **`semantic_support` (zero context).** The packet holds:
       - the claim's text, type and claimed scope;
       - each supporting passage: its locator, the source title, edition, identifier and content digest, and the span with up to 600 bytes of text on each side, cut at line boundaries;
       - the deterministic results for the claim: locator and number/unit/edition verdicts with their reasons;
       - the strongest objection the controller itself has recorded on the claim, or null.

       It never holds the draft, other claims, the investigator's notes or scope note, any model identity, other reviews, or any counterexample (the two branches run without seeing each other, docs/07 §1).
     - **`counterexamples` (fresh).** The packet holds the claim, its passages as above, the text of every source in the run up to the size cap, and the texts of the run's other claims, for context only.
     - **Independence record.** The executor is the model the provider reported for the investigator's attempt on this claim. The reviewer is the model reported for the reader's attempt. `fresh_context` is true. `saw_executor_conclusions` is false. `independent_retrieval` is false. `read_primary_artifacts` is true. `shared_prompt_template_digest` is the preamble digest, because both roles share it. `measured_catch_rate` is null until H11 measures it. The UI label is therefore "second reader", never "independent" (T-IND-1/2).
     - **Data delimiters.** Every source excerpt goes between `<<data>>` and `<</data>>`. Delimiter strings inside the data are replaced by escaped forms, so a source cannot close its own block. The host truncates source text to fit (docs/06 §2); the size rule is amendment 2.
     - **Prompt assembly.** The prompt is: the fixed preamble (docs/06 §1), then the package prompt, then the task JSON (envelope fields, contract result schema, packet). The preamble, prompt and packet digests are recorded on the attempt's request and in the result's dependencies.
     - **Repair.** A model reply that is not one JSON object valid against the contract gets one repair call, with the validator errors appended (docs/06 §4). After that the host returns `failure`.

  6. **Obligation review.**
     - `ih obligations review RUN` prints one plain-language row per pending obligation: number, claim, scope, sources, and "will check: yes" or "no (reason)". It writes the same rows to an editable JSON file.
     - `ih obligations review RUN --apply FILE --approver NAME` applies the file. In it a person can change the claim text, the scope fields, the cited sources and "will check".
     - An edit revises the ledger claim (actor `human:NAME`) and replaces the obligation's parameters in one transaction. The before and after are recorded in an `obligation.edited` event.
     - "Will check: no" rejects the obligation. Its claim stays in the ledger as not checked, so the brief must list it.
     - Proposals from workers other than the intake analyst are shown apart, marked as derived from source content (tainted). They are never mapped to a claim. Approving one yields a task that the binder refuses, so it ends up listed as not checked.

  7. **`render_brief` is deterministic in v0.1 (deviation from the handoff's "seven declarative packages").**
     - The document comes from the snapshot and `export.plan`. Each claim's text goes, verbatim and anchored, into its planned section.
     - The markdown adds labelled fields from ledger records: support status, R-level, claimed and evidence scope, the decisive passage with its context and source version, the checks run, objections with their author and status, and resolution proposals marked "proposed, not applied".
     - Model-written text (objection statements, proposals) is shown attributed and quoted, never as the brief's own sentence.
     - `report_writer`'s prompt is still copied into its package, for v0.2. The manifest says `deterministic_python`.
     - Reason: `export.v1` binds every sentence to its claim's exact text (§Context). A model step could only copy text, and every copy it got wrong would fail the anchor check.

  8. **Completion guard (the handoff's failure condition).** The brief's gate evaluator adds one rule to `LedgerGates`: every obligation of the run must map to a ledger claim, except a worker proposal that was never approved. If one does not, the run cannot complete. The export gate's I11 rule already requires every claim that is not current to be listed, so "COMPLETED with unlisted not-checked obligations" needs both rules to fail together. The test drives it from both sides.

  9. **Conformance (`ih pkg conform`).**
     - It validates the manifest and contracts. It checks the fixture count against `min_cases` (at least 10) and that the docs/10 §3 case kinds are present. It runs deterministic fixtures for real (amendment 14).
     - For a prompt package it runs each fixture k=3 times through the routed model. It passes when agreement with the expected outcome and agreement across repeats are both at least the threshold (default 0.9). It writes an `eval-result` with `assurance=contributor_reported`.
     - Offline, prompt packages are run only against a scripted receiver. That tests the harness, not the package. The result says so (`arm_id: scripted`), and it is never reported as conformance.

  10. **Development tasks.** Until H03 freezes the dev split, `evals/dev/` holds three hand-built tasks. Two use synthetic local sources, labelled synthetic in their titles. One uses a stable public document fetched live. Each has a seeded-defect key: a wrong number, a scope wider than its source, a claim no source supports, and an injection line. These tasks are for the live run only and are not part of E1.

  11. **H07b carry-overs.**
      - **5xx on a free read (amends ADR-023).** A 5xx answer from a first-party receiver that is cost-free for the request and declares `side_effect_free` (http.fetch, Crossref, arXiv: GET only) settles as a definite answer at 0. It is returned to the worker and is not UNRESOLVABLE. Other receivers keep the ADR-023 rule.
      - **Fetch time.** `http.fetch` gets a total deadline of 60 s across redirects and the body read. Past it, the request is `Uncertain` if bytes were sent, otherwise `NotSent` (in the broker, see amendment 7).
      - **Wiring.** `ih run` builds its fetch receiver through `RecordingReceiver` when `--record DIR` is given, and replays with `--replay DIR`.
      - **Deferred, with reasons:**
        - The 30-day gap freshness goes to the dossier policy in H13-lite, because the brief has no gap claims.
        - Extraction outside the write lock goes to H10-slim, because v0.1 has a single writer process and the lock blocks only that process.
        - DNS rebinding stays a known gap (ADR-028 §1).

- **Consequences:**
  - A worker cannot change the graph, grants, gates or ledger except through a result the binder accepts. Injected text in a source (T-INJ-1) can at most change one model answer, which the checks then judge.
  - The brief's prose is the draft's own claim text. Readability is limited to what labelled fields can carry, until a renderer can be checked against something weaker than exact text.
  - Schema v5 adds `obligation_claims`. As before, there is no migration, because no v4 database exists outside tests.
  - Spend for the live run: about 6 model calls per claim (plus repairs) on the strong tier, and 1 on the strongest. The three dev tasks have 4 or 5 claims each.

- **Tests:**
  - T-EV-4, T-REP-3, the zero-context reader packet and data wrapping: `tests/e2e/test_brief.py`, full runs on a scripted model.
  - T-INJ-1, T-INJ-2 and the completion guard: `tests/e2e/test_injection.py`.
  - T-PKG-1, T-PKG-3, T-PKG-4, the lockfile, the prompt copies and the fixture counts: `tests/packages/test_catalogue.py`.
  - Quotes, delimiters, the preamble, packet budgets, source lists and scripted conformance: `tests/brief/test_units.py`.
  - The CLI (`ih obligations review`, `ih run status`, `ih brief`, `ih pkg`): `tests/e2e/test_cli.py`.
  - The 5xx rule, the deadline and a timed-out free read: `tests/retrieval/test_h08_carryovers.py`.
  - Deterministic conformance for `locator-unit-check`, `anchor-check` and `source-check`: `tests/brief/test_units.py`.
  - Regressions for the H08 review findings: `tests/e2e/test_review_h08.py`.

- **Amendments made during implementation (2026-12-07).** Each was found by running the first offline end-to-end brief.
  1. **Workflow pin.** A workflow package's digest is the sha256 of its `*.workflow.json` file. Its manifest is not pinned; the workflow file names every other package by digest, so the file is what has to be pinned.
  2. **Packet size (replaces the 60% of context rule in §3).** The packet is cut to what the task's own budget can reserve. The broker reserves the maximum exposure, counting one token per byte (ADR-027), so the host uses the same count. A cut source carries a `truncated` note, and if the locator then finds nothing, the claim's "why not checked" says the passage may be in the part not shown.
  3. **Node budgets (deviation from `spec/workflows/claim-support-brief.workflow.json`; superseded in part by amendment 10).** An expanding node's budget is split across its obligations, so with the spec's $1.00 for `locate_passages`, five claims left about 16 KB of source per claim and RFC 8259 (28 KB) was cut. The package's workflow now has `locate_passages` $1.60, `semantic_support` $0.50, `counterexamples` $0.50, and `render_brief` $0 (it is deterministic). The total stays $3.00. Known limit: packets still shrink as the number of claims grows; at 40 claims a locator sees about 4 KB per source.
  4. **Contrary passages are the claim's cited evidence.** The located passage is recorded with relation `supports` either way, because it is the cited passage the claim is checked against; whether it supports the claim is the support status. A contrary passage also opens a counterexample objection. Recording it as `contradicts` left a wrong number with no passage, no number check and status `not_checked`.
  5. **The intake reads the bound sources,** not the `sources` run input, because `extract_claims` receives only the draft and the snapshot's result.
  6. **Pending proposals hold the run.** A run whose tasks are all terminal but which still has worker-proposed obligations awaiting review goes back to `AWAITING_OBLIGATION_APPROVAL` instead of finishing. Without this, a tainted proposal made after review was never shown to anyone and the run completed (the H08 failure condition). The review lists such rows as tainted with "will check" off.
  7. **A free read that fails in flight settles at 0** with status 0, like the 5xx rule in §11, instead of becoming `Uncertain` and waiting for a human. Outside the broker the receiver still raises `Uncertain`.
  8. **A failed task's reason is kept.** `commit_result` now records the worker's failure note in the task's transition reason.
  9. **Read-only commands open no receivers.** `ih obligations review`, `ih run status` and `ih brief` need no credentials and can send nothing.

- **Amendments from the H08 review (2026-12-07, `docs/reviews/2026-12-07-H08-review.md`).**
  10. **Budgets and the join (replaces the figures in amendment 3).** `extract_claims` $0.40, `locate_passages` $1.80, `semantic_support` $0.60, `counterexamples` $0.60, `propose_resolutions` $0.60, `render_brief` $0; run budget $4.00. The intake's $0.20 could not hold a call plus its worst-case repair. A join node, `join_resolutions`, now sits between `propose_resolutions` and `render_brief`, so the brief still renders, without proposals, when the adjudicator fails. `--budget` on `ih run create` is a hard cap below these allowances.
  11. **Exact pricing of the packet (replaces the byte count in amendment 2; review M1).** The host prices each call with the same exposure function the broker uses (`anthropic.validate`, `max_exposure`), and reserves the worst-case repair first: the first call gets the task allowance minus the repair's price, and the repair gets the allowance minus what the first call cost. The source text is cut by a binary search over its length until the priced request fits. A task whose packet cannot fit returns `failure` with "the packet does not fit the task budget". The scripted model is priced the same way, so offline runs go through the broker's exposure check.
  12. **Completion: listed, not blocked (replaces §8; review B1 and M5).** An obligation that maps to no claim (a worker proposal, approved or not, or a capability gap) is listed in the brief under "Not checked: obligations that are not claims of the draft", with its status and, for a gap, the reason. The completion guard fails the gate only when the rendered document leaves such an obligation out. Completion is false, and the run ends PARTIAL, when any approved proposal is open, discharged or unmet, because the brief cannot show it as a claim. A proposal that arrives after review holds the run at `AWAITING_OBLIGATION_APPROVAL` as soon as it is committed (amendment 6 held it only when all tasks were terminal). The guard records its event once per distinct finding.
  13. **What was checked is what is pinned.**
      - Prompt bytes are read once, with the files that make the digest, and kept on the `Package`; a later change on disk is not sent (review M2).
      - A binder error rolls back to a savepoint, records `task.result_rejected` with the exception, and fails the task without retry. Nothing from that result is applied, and a resume does not crash on it again (review M3).
      - Every task with a package writes a `deps` row for it. A claim revision from `locate_passages` depends on the package, the input draft digest and the preamble. The reader's review depends on its package, the preamble and the packet digest (review M6).
      - The binder rebuilds the reader's zero-context packet at commit. A result whose packet differs from it in claim, passages or keys, or whose digest does not match, is refused. Whether there was a passage to read is the host's finding, not the model's (review minors 8 and 9).
  14. **Deterministic conformance (review M7).** `locator-unit-check`, `anchor-check` and `source-check` each keep `fixtures/deterministic.json` with at least 10 cases, positive and negative. `ih pkg conform` runs them through the same functions the ledger and gates call and reports `conformance-pass (deterministic, N fixtures)`. A checker with no runner, or fewer than 10 cases, fails. `report-writer` and the workflow package have no meaning fixtures and say so.
  15. **Limit of the package digest (review M8, not fixed in H08).** A `deterministic_python` digest covers its manifest, contracts, fixtures and one entry module. It does not cover that module's imports, the code that calls it (`Ledger.run_checks`, `brief/worker.py:_snapshot`), or the gate policy files (`policy_digest` is the null digest). Editing that code changes no pin. The claim in §2 that "editing the checker's code changes the digest" holds only for the entry module. A manifest of first-party modules per package, and pinned gate policies, are deferred to H10-slim, where export classes need the policy pin anyway. **Closed by ADR-030 §9** (2026-12-08): package and checker digests now cover the first-party import closure (checkers also pin the level code), and the lock pins every gate policy. Still not pinned: `Ledger.run_checks` and the worker host that call the checkers (ADR-030 §9).
  16. **Smaller fixes from the review.**
      - A quote that occurs more than once in the pinned bytes is refused ("quote more of the passage") instead of binding to its first occurrence. Unicode spaces (NBSP, U+2000 to U+200A, U+202F, U+3000) match whitespace.
      - Delimiter-like strings are escaped in any case and spacing.
      - The repair message carries the model's previous reply as data, bounded to 4,000 bytes.
      - Model and source text in the markdown brief has control characters removed and markdown escaped; every open or disclosed objection is listed, and closed ones are capped at 3 with a count. The review table prints each field on one line with control characters removed.
      - A `missing_evidence` objection without a quote is recorded as resting on the granted sources only. A "search" the model reports is not recorded.
      - The review file may cite only sources bound to the run. An edited claim text that is no longer in the draft is accepted with a warning.
      - `ih run create` lists destinations and local files and asks before it opens any receiver or reads credentials. A `path` in a sources spec must be relative and stay inside the spec's folder.
      - The hop count and the fetch deadline are per thread. The deadline is checked between body chunks; one stalled read is bounded by the client's read timeout.
