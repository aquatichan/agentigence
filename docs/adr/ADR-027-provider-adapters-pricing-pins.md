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
     `Routing.check_evaluation()` enforces this. `ih doctor` reports it. A result row whose returned model differs from the routed id is not usable (`row_usable`, docs/09 §4).

  2. **Input bound by bytes.** The reservation's input token count is an upper bound, not an estimate: the UTF-8 byte length of the JSON-serialised prompt parts, plus 1,024 tokens per request and 16 per message, block or tool. Byte-level BPE gives at most one token per byte for text, so this bounds text input. It over-reserves, by roughly 3–4× for English prose. Settlement uses the provider's reported usage, so only headroom is lost, not money. A later handoff may add an opt-in exact count via `count_tokens`, treated as its own broker effect.

  3. **Only boundable requests are sent.** Each adapter validates the request before admission (`price()`) and again before sending (`invoke()`). A request outside these limits raises before any I/O, and `invoke()` reports it as `NotSent`:
     - Anthropic accepts text, tool-use, tool-result and thinking blocks, and client tools only. It refuses `inference_geo`, `speed`, `stream`, `service_tier`, `container` and `mcp_servers`.
     - Anthropic caps `max_tokens` at 21,000, below the SDK's ten-minute non-streaming limit.
     - If the request asks for caching, input is priced at the 1-hour cache-write rate.
     - Haiku 5.5 is priced at the tier its input bound reaches.
     - OpenAI accepts text input and function tools only. It requires an explicit `store: false` and refuses `previous_response_id` and `conversation`.
     - Ollama requires an explicit `stream: false` and refuses cloud models.

  4. **Cost-free receivers.** The broker admits a zero reservation only for a receiver that declares `cost_free = True`. Only `OllamaAdapter` does, and it refuses any base URL whose host is not loopback. It also disables proxy environment variables, so a "local" call cannot reach a billed endpoint. Every other receiver's zero reservation is still refused.

  5. **Settlement rules.**
     - An HTTP error response settles at 0. The broker's existing rules still apply: 429/529 are rate-limited, and ≥500 is uncertain and charged at the reservation.
     - A 2xx response is priced from reported usage at the model that answered.
     - Three cases are charged the full reservation and flagged:
       - an unknown returned model (`unpriced_returned_model`);
       - an unparseable body (`unparsed_response`);
       - unexpected server-tool use.
     - A returned model that differs from the requested one is flagged `returned_model_differs`.
     - A cost above the reservation is recorded as it was charged and flagged `exceeded_reservation`. It is never silently capped.
     - Each settlement records the price-table digest and date in `usage_json`.

  6. **No unverified prices.** The shipped price table lists the four current Claude models, from the pricing page fetched 2026-12-07. It lists no OpenAI models. The OpenAI adapter refuses any model the table does not price. A project can add a priced entry in `<project>/config/prices.yaml` once a price is verified.

  7. **Configuration location.** `prices.yaml` and `routing.yaml` ship as package data in `src/intelligence_harness/config/`. The gate policies follow the same pattern, so an installed wheel has them. A project overrides either file with `<project>/config/<name>.yaml`. Both are YAML, as the spec names them, so `pyyaml` becomes a runtime dependency (docs/09 §1 lists it).

  8. **No text in logs or traces.**
     - Clients are built with `open_telemetry=False` (Anthropic), so `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` cannot export prompts.
     - A filter drops DEBUG and INFO records on every SDK logger: at DEBUG the SDKs log "Request options", which include the prompt.
     - Exception texts carry only the error class name.
     - T-LOG-1 has a positive control: with the filter removed, the prompt reaches the log.

- **Consequences:**
  - Gated on owner follow-ups: the OpenAI cross-family reader (`reader_alt`) cannot run until someone verifies an OpenAI price. That blocks a cross-family second reader, which is already labelled "unmeasured" (I9).
  - Workers in H08 must build requests inside these limits. That covers the claim-support brief, which sends text and receives text.
  - Retrieval (H07b) that wants Anthropic's web search tool needs a per-use fee line in the price table first. That is a follow-up, not part of this ADR.
  - Contract fixtures are synthetic, shaped from the API references. The live test (opt-in, $1 cap) checks the fields against a real response. Recordings should replace the fixtures after the first live run.
- **Status:** Proposed 2026-12-07 (H07). Amends docs/09 §1 rule 4 (input bound) and §2 (pin policy).
