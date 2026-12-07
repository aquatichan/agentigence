# Provider integration and model routing

Facts below were checked against official documentation on 2026-12-05 ([00-decision/record/verification/engineering.md](00-decision/record/verification/engineering.md)). Re-check them before each release, since SDK behaviour changes.

## 1. Adapter rules (all adapters)

1. Disable SDK retries. The broker owns retry decisions (master architecture §6).
2. Report `receiver_dedup` honestly. For hosted model APIs v0.1 assumes `supports_idempotency_key=false, supports_lookup=false` unless verified for that endpoint.
3. Return the provider request id, the returned model id (not just the requested alias), usage, and a definite pre-send vs post-send failure classification.
4. Compute `price()` as maximum exposure: a local upper bound on input tokens × the dearest input rate the request can trigger, plus `max_tokens` × output price, plus any tool fees. v0.1 bounds input tokens by UTF-8 bytes plus framing, and refuses requests whose cost the bytes cannot bound (images, documents, server tools, regional or fast pricing). Reconciled 2026-12-07, ADR-027 in the implementation repo. The price table is a versioned file under `config/prices.yaml` with a date. Each settled amount records the price-table digest.
5. Never log prompt or response text by default.

| Adapter | Package | Retry setting | Verified facts that matter |
|---|---|---|---|
| `AnthropicMessagesAdapter` | `anthropic` | `Anthropic(max_retries=0)` or `client.with_options(max_retries=0)` | Default is 2 retries on connection errors, 408, 409, 429, ≥500 and timeouts. Default timeout 10 min. A response header `x-should-retry` can override. Request id exposed on responses. No documented lookup of lost requests. |
| `OpenAIResponsesAdapter` | `openai` | `OpenAI(max_retries=0)` | Default is 2 retries. **No idempotency header is sent**: the SDK's internal key is not transmitted, so a retried POST can execute twice. Dedup is ours. |
| `OllamaAdapter` (local) | HTTP | n/a | Structured outputs via `format` with a JSON schema; not supported on Ollama's cloud offering. Local calls are `local_deterministic` for budgets (cost 0) but are not deterministic in output. |
| `MockAdapter` | built-in | n/a | Deterministic fixtures keyed by request digest; can simulate timeout-after-send, 429, malformed JSON and slow responses. |
| `ClaudeAgentSDKWorker` (v0.2, optional extra) | `claude-agent-sdk` | n/a (CLI loop) | Runs in its own worker process, never in the controller. Permission order: hooks → deny rules → ask rules → mode → allow rules → `can_use_tool`. A bare name in `disallowed_tools` removes the tool. `allowed_tools` is ignored under `bypassPermissions`, which is forbidden in our config. Auto-approved calls never reach `can_use_tool`, so enforcement goes in a `PreToolUse` hook that calls the broker. Use `permission_mode="dontAsk"` with an explicit allowlist. Internal model calls are opaque, so the worker declares `opaque_internal_calls=true` and is budgeted by a hard cap plus post-hoc usage. |

Installation (corrects V4 §24 task 3, which made the "optional" SDK a required dependency):

```bash
uv add pydantic pydantic-settings typer rich pyyaml jsonschema anthropic
uv add --optional claude-agent claude-agent-sdk
uv add --dev pytest pytest-asyncio ruff mypy hypothesis
uv sync --locked                       # base CI: note `uv sync` is exact and removes extras not named
uv sync --locked --extra claude-agent  # worker job only
```

## 2. Routing

Routing is configuration, not a role property. `config/routing.yaml` maps tiers to model ids, and the controller records the returned id.

```yaml
schema_version: "0.1"
tiers:
  fast:      {provider: anthropic, model: "<pinned fast model id>"}
  strong:    {provider: anthropic, model: "<pinned strong model id>"}
  strongest: {provider: anthropic, model: "<pinned strongest model id>"}
  reader_alt: {provider: openai, model: "<pinned id>"}   # optional cross-family reader
policies:
  evidence_auditor: {tier: strong, prefer_family_different_from: investigator}
  default: {tier: strong}
pin_policy: "dated snapshot ids only; aliases rejected at compile time for evaluation runs"
```

Model ids are deliberately left as placeholders, because current snapshot names change. `ih doctor` refuses an evaluation run whose routing uses an undated alias. Since the 4.6 generation, Anthropic's dateless ids are themselves pinned snapshots, so the implemented rule is "pinned snapshot", not "dated": a dated id, or a dateless id listed in `pinned_snapshots` with the provider page that says it is pinned; never an id containing `latest` (ADR-027, 2026-12-07). v0.1 has no evaluation run mode yet, so `ih doctor` only warns; the evaluation runner (H11) enforces the rule.

## 3. Cross-family review: how it is labelled

`prefer_family_different_from` changes routing only. It never changes labels. A review can carry the "independent" label only when all of these hold:

- the reviewer's `identity_source` is `provider-reported` or `host-attested`, and its `provider_family` differs from the executor's;
- `fresh_context=true` and `saw_executor_conclusions=false`;
- `measured_catch_rate` is non-null, from the withheld-fact fixtures in [11-arena-and-evaluation.md §4.4](11-arena-and-evaluation.md).

Otherwise the review is shown as "second reader (same family)", "second reader (different family, unmeasured)", and so on.

## 4. Evaluating across models and providers

Model and provider are blocking factors. The same tasks run with pinned dated snapshots, k repeats, and all arms in one batch window (to limit snapshot drift). Historical scores are never compared. Packages declare `tested_models`. A result row records the returned model id, and rows whose returned id differs from the pinned one are excluded and reported.

## 5. Observability conventions

Use the OpenTelemetry GenAI semantic conventions (status: Development; source of truth moved to `github.com/open-telemetry/semantic-conventions-genai`). Pin the version in `pyproject.toml`. Attribute names: `gen_ai.provider.name` (not the deprecated `gen_ai.system`), `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`. Message content capture stays off.

## 6. Interop adapters (later)

| Standard | Use | Status |
|---|---|---|
| MCP | Tool adapters may call MCP servers through the broker. The MCP Registry is metadata-only, in preview, and does no security scanning. Treat listings as unvetted. | v0.2 |
| A2A v1.0.0 | Export a capability as an Agent Card at `/.well-known/agent-card.json` (§8.2) for discovery only. | later |
| Inspect AI | Task packs export as Inspect tasks. Use `sandbox_agent_bridge()`, never the in-process `agent_bridge()`, for untrusted agents. `sandbox="local"` provides no isolation. A custom `compose.yaml` drops the default `network_mode: none`, so set it explicitly. Logs default to `.eval` files. | v0.1 |
