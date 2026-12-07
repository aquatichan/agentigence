# ADR-027 Provider adapters: what a call may contain, how it is priced, and what counts as a pinned model (H07)

- **Context:**
  - H07 asks for three adapters (Anthropic Messages, OpenAI Responses, Ollama) with SDK retries off, maximum-exposure pricing, the returned model recorded, failures classified as pre-send or post-send, and a routing table that refuses undated aliases for evaluation runs (docs/09 §1–2).
  - Building them ran into five places where the spec, the providers' current behaviour or the broker did not fit together:
    1. docs/09 §2 says "dated snapshot ids only; aliases rejected". Anthropic's current model ids have no date. The models overview (fetched 2026-12-07) says: "Every Claude model ID is a pinned snapshot, including the dateless IDs used from the 4.6 generation on." A date-only rule would refuse every current Claude model, and would accept nothing better.
    2. docs/09 §1 says input tokens are "counted locally". No Claude tokenizer is published. The provider's `count_tokens` endpoint is a network call.
    3. Some request features have costs that the request bytes cannot bound: images and PDFs (token cost depends on rendering), server tools (web search costs $10 per 1,000 searches), US-only inference (1.1×), fast mode (2×), and OpenAI calls that continue stored server-side state.
    4. The broker refuses every zero reservation (H05). Local Ollama calls cost nothing (docs/09 §1), so they could never be admitted.
    5. No official OpenAI per-token price page could be read on 2026-12-07. The openai.com pricing page served seat prices only, and secondary sources disagreed with each other.

- **Decision:**

  1. **Pinned snapshots (amends docs/09 §2).** An evaluation run accepts a routed model id only if it is pinned:
     - an id ending in a valid `-YYYYMMDD` date is pinned;
     - a dateless id is pinned only if `routing.yaml` lists it under `pinned_snapshots.<provider>`, with a `source` that quotes the provider page saying so;
     - an id containing `latest` is never pinned.
     `Routing.check_evaluation()` implements this check, and `row_usable` excludes a result row whose returned model differs from the routed id (docs/09 §4). v0.1 has no evaluation run mode yet, so nothing calls them. The evaluation runner (H11) must call both before and during a holdout run. Until then, `ih doctor` warns about unpinned ids. Dated forms are per provider: `-YYYYMMDD` for Anthropic and `-YYYY-MM-DD` for OpenAI. No Ollama id is pinned by its name, because tags can be re-pointed.

  2. **Input bound by bytes.** The reservation's input token count is an upper bound, not an estimate: the UTF-8 byte length of the JSON-serialised prompt parts, plus 1,024 tokens per request and 16 per message, block or tool. Byte-level BPE gives at most one token per byte for text, so this bounds text input. It over-reserves, by roughly 3–4× for English prose. Settlement uses the provider's reported usage, so only headroom is lost, not money. A later handoff may add an opt-in exact count via `count_tokens`, treated as its own broker effect.

  3. **Only boundable requests are sent, and the receiver's price binds admission.**
     - The broker calls the receiver's `price()` during admission. It refuses a request that cannot be priced, and refuses a reservation below the receiver's maximum exposure.
     - A receiver without `price()` (the mocks) keeps the caller's reservation.
     - `invoke()` validates the request again before sending. A request outside the limits below raises before any I/O, and `invoke()` reports it as `NotSent`. So do NaN or Infinity in the JSON and nesting deeper than 64.
     - Every accepted top-level field is a parameter of the installed SDK's `create()`, and a test checks this.
     - Anthropic accepts text, tool-use and tool-result blocks, and client tools only.
       - Replayed `thinking` and `redacted_thinking` blocks are refused. With display "omitted", a block is a signature whose bytes say nothing about the tokens it is billed as.
       - Sampling parameters are refused, because the installed SDK has none.
       - `inference_geo`, `speed`, `stream`, `service_tier`, `container` and `mcp_servers` are refused.
       - An `output_config` counts toward the bound with its bytes plus a 1,024-token schema allowance. That allowance is unmeasured; the live test is where to measure it.
     - Anthropic caps `max_tokens` at 21,000, below the SDK's ten-minute non-streaming limit.
     - If the request asks for caching, input is priced at the 1-hour cache-write rate.
     - Haiku 5.5 is priced at the tier its input bound reaches.
     - OpenAI accepts text input and function tools only.
       - It requires an explicit `store: false` and `service_tier: "default"`.
       - It refuses `previous_response_id`, `conversation` and replayed `reasoning` items.
       - A function output must be text.
     - Ollama requires an explicit `stream: false` and refuses cloud models.

  4. **Cost-free receivers.** The broker admits a zero reservation only for an instance of `OllamaAdapter`. The decision is by class, not by the receiver's own claim.
     - The adapter refuses a base URL whose host is not loopback, ignores proxy environment variables, does not follow redirects, and refuses model names that mark Ollama cloud models.
     - That narrows the risk without removing it. A signed-in local daemon can serve a cloud model under a local alias, and a tunnel or proxy can listen on a loopback port. Pointing the adapter at such a server is an operator error that the adapter cannot detect.
     - Every other receiver's zero reservation is still refused.

  5. **Settlement rules.**
     - An HTTP error response settles at 0. The broker's existing rules still apply: 429/529 are rate-limited, and ≥500 is uncertain and charged at the reservation.
     - A 2xx response is priced from reported usage at the model that answered.
     - Three cases are charged the full reservation and flagged:
       - an unknown returned model (`unpriced_returned_model`);
       - an unparseable body (`unparsed_response`);
       - unexpected server-tool use.
     - A returned model that differs from the requested one is flagged `returned_model_differs`.
     - A cost above the reservation is recorded as it was charged, never capped. The adapter flags `exceeded_reservation` against its own price, and the broker writes an `effect.over_reservation` event against the actual reservation.
     - A missing `usage`, or a non-standard `inference_geo`, `speed` or `service_tier`, is flagged and charged at least the reservation.
     - Each settlement records the price-table digest and date in `usage_json`.

  6. **No unverified prices.** The shipped price table lists the four current Claude models, from the pricing page fetched 2026-12-07. It lists no OpenAI models. The OpenAI adapter refuses any model the table does not price. A project can add a priced entry in `<project>/config/prices.yaml` once a price is verified.

  7. **Configuration location.** `prices.yaml` and `routing.yaml` ship as package data in `src/intelligence_harness/config/`. The gate policies follow the same pattern, so an installed wheel has them. A project overrides either file with `<project>/config/<name>.yaml`. Both are YAML, as the spec names them, so `pyyaml` becomes a runtime dependency (docs/09 §1 lists it).

  8. **No second send, and no text in logs or traces.**
     - The adapters refuse client middleware and beta headers. Middleware can re-send a request; a beta header can turn on server-side model fallback.
     - Before every send they check again that `max_retries` is 0.
     - The clients do not follow redirects. A 3xx is a response, because a redirect would re-POST the prompt to another host.
     - An httpx2 request hook counts hops. A failure is `NotSent` only when no hop started, or when the single hop failed while connecting. Any other exception, from the SDK or the transport, is `Uncertain`.
     - Clients are built with `open_telemetry=False` (Anthropic), so `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` cannot export prompts.
     - A filter drops DEBUG and INFO records on the SDK and transport loggers that exist when an adapter is built or invoked: `anthropic*`, `openai*`, `httpx2*` and `httpcore2*`. At DEBUG the Anthropic SDK logs "Request options", which include the prompt. A logger that an SDK creates in the middle of a call is not covered until the next call. Records at WARNING or above pass.
     - Exception texts carry only the error class name.
     - T-LOG-1 has a positive control: with the filter removed, the prompt reaches the log.

- **Consequences:**
  - Gated on owner follow-ups: the OpenAI cross-family reader (`reader_alt`) cannot run until someone verifies an OpenAI price. That blocks a cross-family second reader, which is already labelled "unmeasured" (I9).
  - Workers in H08 must build requests inside these limits. That covers the claim-support brief, which sends text and receives text.
  - Retrieval (H07b) that wants Anthropic's web search tool needs a per-use fee line in the price table first. That is a follow-up, not part of this ADR.
  - Contract fixtures are synthetic, shaped from the API references. The live test (opt-in, $1 cap) checks the fields against a real response. Recordings should replace the fixtures after the first live run.
  - Not covered: OpenAI workload-identity authentication replays a POST after a 401, outside `max_retries`. A 401 is not billed. v0.1 builds no such client.
- **Status:** Proposed 2026-12-07 (H07), revised after the H07 review. Amends docs/09 §1 rule 4 (input bound) and §2 (pin policy).
