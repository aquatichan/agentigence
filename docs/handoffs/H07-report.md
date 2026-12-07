# H07 completion report

- Commits:
  - ed87740: the implementation.
  - The review-fix commit that adds this report.
- Scope:
  - `AnthropicMessagesAdapter`, `OpenAIResponsesAdapter` and `OllamaAdapter` on the broker's `Receiver` interface.
  - The price table (`config/prices.yaml`, with a date, a source and a digest) and the routing table (`config/routing.yaml`).
  - The broker now binds admission to the receiver's own maximum exposure, and admits a zero reservation for a loopback Ollama only.
  - `ih doctor` checks routing pins and the age of the price table.
  - ADR-027.
- Tests run: the whole suite, offline inside `unshare -rn`, Python 3.13. 572 passed and 1 skipped; the skip is the opt-in live test. ruff, ruff format and mypy --strict (src and tests) are clean. The spec self-check passes. CI results are linked from PROGRESS.md.

| Test id | Where | Result |
|---|---|---|
| T-BUD-4 (`max_retries == 0` for every SDK client) | `test_t_bud_4_*` in `tests/providers/test_adapters.py`; `test_m2_*` in `test_review_h07.py` | pass |
| H07 failure condition ("any SDK-level retry observed in a fault test") | `test_no_sdk_level_retry_in_any_fault`: 12 faults × 2 SDKs, each with exactly one request at the transport. A positive control shows the default SDK makes 3. | pass: no retry observed |
| T-LOG-1 (no prompt or source text in logs) | `tests/providers/test_logs_and_broker.py::test_t_log_1_*`, with a positive control showing the Anthropic SDK logs the prompt at DEBUG without the filter | pass |
| Adapter contract tests, against fixtures | `tests/providers/test_adapters.py`, `test_review_h07.py` | pass (fixtures are synthetic, see below) |
| Through the broker | `test_*_through_the_broker_*`, `test_b1_*`, `test_ollama_zero_reservation_*` | pass |
| Routing and price table | `tests/providers/test_pricing_routing.py` | pass |

- Tests not run, and why:
  - **The live test** (`tests/providers/test_live.py`, one Claude Haiku 5.5 call, capped at $1) did not run. This environment has no Anthropic credentials and no network. To run it: `ant auth login` (or set `ANTHROPIC_API_KEY`), then `IH_LIVE=1 uv run pytest tests/providers/test_live.py`.
- Deviations from the handoff (ADR-027):
  1. **Pinned snapshots, not dated ones.** Anthropic's current ids are dateless and documented as pinned. They count as pinned when they are listed with that source.
  2. **Input tokens are bounded by UTF-8 bytes**, not counted with the provider's tokenizer. This over-reserves by roughly 3–4×. Requests whose cost the bytes cannot bound are refused.
  3. **The config files ship as package data** in `src/intelligence_harness/config/`, with a per-project override in `<project>/config/`.
  4. **No OpenAI prices are shipped**, because none could be verified. The OpenAI adapter therefore refuses every model until a price is added.
  5. **The broker admits a zero reservation for `OllamaAdapter` only.**
  6. **The contract fixtures are synthetic.** They follow the API reference shapes. They are not recordings.
- Measurements: about 1,000 lines of source and 1,300 lines of tests added. Model spend is $0; no live call was made.
- Open issues and risks:
  - **The pin rule is not enforced yet.** There is no evaluation run mode. H11 must call `Routing.check_evaluation()` and `row_usable()`.
  - **The fixtures and the byte bound are unchecked against a live response.** The first live run should replace the fixtures with redacted recordings. It should also measure the tool-schema and `output_config` overheads with `count_tokens`.
  - **OpenAI is usable only after a verified price is added** to a project price table. Until then, a cross-family `reader_alt` cannot run.
  - **H07b retrieval needs a fee line** in the price table before it can use Anthropic's web search tool ($10 per 1,000 searches).
  - **Ollama:** a cloud model behind a local alias, or a tunnel on a loopback port, would be treated as free. This is an operator error that the adapter cannot detect.
  - **Gaps in log filtering:** a logger created in the middle of a call is missed until the next call, and records at WARNING or above pass.
