# Security, permissions, privacy and governance

## 1. Trust boundaries

| Zone | Contents | Trust |
|---|---|---|
| Trusted computing base | controller, broker, gate engine, dependency index, exporter, first-party adapters, `run.db`, credential store | trusted; small and reviewed |
| Worker processes | prompts, model calls (through the broker), parsing, semantic judgments | untrusted output; least privilege |
| Package content | manifests, prompts, fixtures, outside-author code | untrusted; manifests are declarations only |
| Retrieved content | sources, web pages, tool outputs, model outputs | untrusted data; never instructions |
| Local administrator | owns the machine and the database | can rewrite local history; the threat model does not defend against them, except via previously exported signed checkpoints |

## 2. Threat model (STRIDE over V4 §14.1 and Vision §12.1)

| Threat | Example | Control | Test |
|---|---|---|---|
| Spoofing model identity | caller-declared "cross-family" reviewer | record `identity_source`; "independent" requires provider-reported or host-attested identity plus a measured catch rate | T-IND-1, T-IND-2 |
| Tampering with history | edit `run.db` after export | hash-chained events; optional signed checkpoint over the head; verification limited to history before a checkpoint the recipient holds | T-BUN-3 |
| Repudiation of approvals | an old approval applied to a changed file | one-use approval bound to action, subject, input digest, destination, cost cap and policy revision | T-APR-1, T-APR-2 |
| Information disclosure across nodes | a private field flows to a public-search node that already holds query permission (seat 05) | flow labels on every artifact; broker refuses an effect whose data label is not a subset of the grant's destinations; taint propagates to derived artifacts and proposed obligations | T-FLOW-1…3 |
| Disclosure via sealed findings | logs, caches, indexes reveal a sealed result | sealed artifacts stored separately; worker views enumerate only granted objects; release only after the commit event | T-SEAL-1, T-SEAL-2 |
| Disclosure via export | digests of short secrets | `private_reference` export mode; no raw source text in logs | T-BUN-4 |
| Prompt and source injection | a document instructs the agent to approve or fetch | retrieved content is data; workers cannot dispatch, grant or accept; child obligations are queued for approval and inherit taint (Peters-Gill et al. show CaMeL-style guarantees can fail at handoffs) | T-INJ-1, T-INJ-2 |
| Denial of service and runaway cost | loops, retries, unbounded tool calls | reservation before dispatch; SDK retries off; per-task caps; UNRESOLVABLE charged at maximum; wall-clock leases | T-BUD-1…4 |
| Elevation via packages | manifest requests broad grants; code reaches credentials | grants issued only by the controller; credentials only in the broker; v0.1 outside code limited to declarative or a no-network, read-only subprocess labelled uncontained | T-PKG-1…3 |
| Malicious updates | a changed package under the same version | digest pinning in the lockfile; mismatch refuses to load | T-PKG-4 |
| Revocation while offline | a revoked package is still installed | historical verification and new execution are separate modes; trust metadata age shown; fresh installs refused against expired metadata | T-PKG-5 |

## 3. Permission profiles and grants

Profiles from V4 §14.2 survive as grant templates. The controller issues per-task [grants](../schemas/grant.schema.json):

| Template | Effects | Destinations |
|---|---|---|
| `reader` | `read_source` (assigned handles) | local |
| `analyst` | `read_source`, `model_call` (tier from routing) | local, `provider:<family>` for data labelled to allow it |
| `searcher` | adds `public_search` | adds `public_query` (only for data whose label permits it) |
| `builder` (v0.3) | `execute_sandboxed`, `write_artifact` | local sandbox only |
| `publisher` | `publish` | requires a one-use approval |

Default: network off for all sandboxes. `perform_external_action`, `approve_gate` and `mutate_shared_state` are never granted to workers.

## 4. Privacy and local execution

- Offline mode (`ih --offline`) applies to inference, telemetry, registry and retrieval together. A missing local model or source produces an explicit incomplete result, never a silent cloud fallback.
- A cloud model call sends data off the machine. The broker checks the flow label (`provider:<family>` must be permitted) before dispatch.
- Telemetry is off by default and opt-in only. Nothing is uploaded to any public benchmark without explicit consent per bundle.
- Retention: artifacts carry `keep | redact_on_export | delete_after_run | never_export`. Raw sources are exported only when their licence permits.

## 5. Logging

Structured logs contain identifiers, states, digests, costs and reasons. They exclude secrets, prompt and response text, and source text (OWASP logging guidance). A log-write failure halts new admissions (fail closed). Test logging confidentiality and log-write failure handling (T-LOG-1, T-LOG-2).

## 6. Third-party code (deferred gate)

Before any outside executable package runs outside the "uncontained" label, the marked-record falsifier must pass. Benign marked records go through direct dispatch, delegation, retry, resume, cache, logging, export and inference routing. Any unauthorized disclosure, sealed-material access, silent network fallback, old-approval reuse or accepted altered checkpoint blocks the claim. A WASI path additionally needs fuel or epoch interruption, plus memory limits verified from Wasmtime documentation.

## 7. Supply chain

Lockfile with package digests and the Python lock digest. `uv sync --locked` in CI. Base CI verifies the mock workflow with outbound network disabled after install. Optional Sigstore and SLSA provenance for releases (10 §6). Signatures establish publisher identity, not quality.

## 8. Integrity policy pack (former Ethical Edge, Audience Alignment rules)

Deterministic rules that block report export or workflow compilation: no fabricated citations (source must pass existence); no simulated results labelled as real-world validation (`claim_type=computation` with simulation provenance cannot carry an external-validation statement); no unqualified scope inflation (claimed scope > evidence scope requires a qualifier); no inference of private preferences about named individuals; no fake reviews, users or social proof in any generated artifact; disclosure of unresolved objections. The policy pack is versioned, and its digest is a dependency of every gate verdict.

## 9. Governance

| Role | Owns |
|---|---|
| Core maintainers | controller, broker, schemas, RFCs |
| Package maintainers | individual package releases |
| Benchmark maintainers | task packs, holdouts, answer keys (custody separate from package authors) |
| Security maintainers | advisories, quarantine, revocation |
| Contributors | packages, fixtures, failure cases |

Processes: lightweight RFCs for any schema change (Vision §13.4); semver for schemas, with `schema_version` in every file; deprecation with one minor version of overlap; quarantine within 72 hours of a confirmed malicious package (target); published negative results; no pay-to-rank. Licensing: Apache-2.0 is the candidate for core and schemas. Packages and task packs declare their own licences. Source redistribution follows each source's licence. Legal review is required before any hosted registry (Vision §13.5).

## 10. Sustainability

The local runtime and formats stay free and fully usable offline. A hosted service is not planned before the entry criteria pass. If one is built later, it sells convenience (hosted reproduction, private registries), never ranking or access to formats (Vision §14).
