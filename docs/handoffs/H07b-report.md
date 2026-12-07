# H07b completion report

- Commits:
  - 18720c5: the implementation.
  - The review-fix commit that adds this report.
- Scope (ADR-028):
  - Receivers behind the broker:
    - `http.fetch` (`read_source`);
    - `openalex.works`, `crossref.works` and `arxiv.query` (`public_search`);
    - `tavily.search`, the default web search chosen by the owner on 2026-12-07;
    - `brave.web_search`, kept as the alternative.

    Each receiver is bound to its effect. Fees come from `prices.yaml`, with sources and dates.
  - Record and replay for every search outcome (`retrieval/recording.py`). Live search receivers are built through `search_receiver(make, recording)`.
  - Canonical identity: DOI, arXiv id without version, normalized URL, or content digest. One source per work per run (T-DR-7), with `retrieved_by` lanes.
  - Pinned extraction (`agentigence/extract-text`: plain, Markdown, HTML, PDF via pypdf). Derived sources are covered by the R1 amendment (ADR-024 §2).
  - Search receipts (`search-receipt.v1`), dispositions, and `Ledger.refresh_gaps` for gap freshness (G2).
  - Schema v4.
- Tests run: the whole suite, offline inside `unshare -rn`, Python 3.13. 702 passed and 5 skipped. The skips are the opt-in live tests: 1 from H07 and 4 for retrieval. ruff, ruff format and mypy --strict (src and tests) are clean. The spec self-check passes and the models are up to date. CI results are linked from PROGRESS.md.

| Test id | Where | Result |
|---|---|---|
| T-DR-7 (two lanes, one work, one source, both lanes recorded) | `tests/retrieval/test_ledger_retrieval.py::test_t_dr_7_*` | pass |
| T-EV-1 (search output is never a source) | `test_review_h07b.py::test_m2_search_output_cannot_be_fetched_as_a_source` | pass |
| G2 refresh test (adjudication C: versioned corpus, affected vs unaffected claim, earlier receipts unchanged, cost recorded) | `test_refresh_marks_only_the_gap_claim_whose_query_found_new_work` | pass |
| Receipt expiry, dispositions, unknown receipts | `test_receipts_expire_*`, `test_dispositioned_*`, `test_new_work_that_a_current_claim_cites_*`, `test_a_dependency_on_an_unknown_*` | pass |
| R1 for derived sources (all four conditions; each removal gives R0) | `test_derived_source_*`, `test_extraction_*` | pass |
| Exact replay with the original search time, at zero cost and with no key | `test_recorded_run_replays_exactly_*`, `test_m10_*` | pass |
| Receiver contracts (no retry, pacing, SSRF, redirects, size cap, fees, keys, shapes) | `tests/retrieval/test_receivers.py`, `test_review_h07b.py` | pass |
| Parsers and extraction determinism (a PDF built in the test) | `tests/retrieval/test_identity_results_extract.py` | pass |

- Tests not run, and why:
  - **The live retrieval tests** (`tests/retrieval/test_live_retrieval.py`) did not run, because this environment has no network. They cover:
    - a Crossref DOI lookup, recorded and replayed;
    - an arXiv id lookup and an OpenAlex DOI lookup;
    - one public page fetch;
    - one Tavily basic search (1 credit; skipped without `TAVILY_API_KEY`).

    Run them with `IH_LIVE=1`.
  - **The H07 live model test** has not run either (no credentials).
- Deviations from the handoff:
  1. **Gap-freshness objections use the existing kind `omission`**, with the reason (`new_evidence_unreviewed`, `receipt_expired`, `receipt_unknown`) at the start of the statement. Using the existing kind avoids a spec schema change.
  2. **`refresh_gaps` evaluates receipts already in the ledger.** Re-running the searches is the workflow's job (H08).
  3. **The 30-day limit is a code default.** H08 moves it into the `brief.v1` and `dossier.v1` policies.
  4. **One source per work keeps the first bytes** when two verified retrievals differ, and refuses a merge that would change a lane's edition.
- Measurements: about 1,500 lines of source and 1,600 lines of tests added. Spend: $0; no live call was made.
- Open issues and risks:
  - **A 5xx answer to a page fetch makes the task wait for a human.** The broker treats a 5xx as UNRESOLVABLE for every receiver. Real websites will hit this often, so H08 should add a broker rule for side-effect-free reads.
  - **Other gaps, deferred to H08:**
    - DNS rebinding;
    - the fetch timeout is per read, not total;
    - extraction runs inside the write transaction.
  - **Recordings are files the operator owns**, and they are not signed. H10-slim bundle integrity should cover them.
  - **Disposition by citation is generous.** Any current claim that cites a work marks it reviewed, whatever the claim says about the work.
  - **The fees are dated 2026-12-07.** `ih doctor` warns when the price table ages.
