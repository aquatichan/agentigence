# Agentigence package development and publishing

Formats: [package-manifest](../schemas/package-manifest.schema.json), [capability-contract](../schemas/capability-contract.schema.json), [lockfile](../schemas/lockfile.schema.json). Worked example: [../examples/packages/passage-locator/](../examples/packages/passage-locator/) and an outside-author variant manifest in the same directory.

## 1. What can be a package (v0.x)

| Type | v0.1 | Notes |
|---|---|---|
| `checker` | yes | Discharges one predicate (e.g. `passage_supports_claim`). The first swap target. |
| `role` | first-party only | Prompt plus contract for a launch role. |
| `evaluator` | yes, deterministic only | Scorers for task packs. |
| `task_pack` | yes | Frozen evaluation suites ([11-arena-and-evaluation.md](11-arena-and-evaluation.md)). |
| `workflow` | first-party only | Fixed graphs ([07-workflows.md](07-workflows.md)). |
| `tool_adapter`, `provider_adapter` | first-party only | Code inside the trusted base. |
| `policy` | yes (declarative) | Assurance and integrity rules. |
| memory adapter, domain pack, deployment profile | later | Vision §4 types; deferred. |

Execution kinds: `declarative_prompt` (a prompt plus contract, run by the first-party worker host), `deterministic_python` (first-party only in v0.1), `subprocess` (outside authors in v0.1: read-only mount, no network, resource limits, labelled **uncontained**), `wasm` (later, with fuel or epoch interruption, since Wasmtime guests otherwise run unbounded).

## 2. Manifest

`agentigence.yaml` (or `.json`) validates against the manifest schema. Rules:

- `package.id` is `namespace/name`. Versions follow semver. Published versions are immutable, and a changed byte means a new version.
- `lineage.parent` pins an immutable parent version and digest. `inherits_results` must be `false`: **variants never inherit evaluation results** (seat 10). A child is re-run beside its parent in one batch, on a holdout its author did not see, plus the parent's known-failure fixtures.
- `requested_grants` is a request. The controller issues the actual grants after intersecting with project policy. A manifest is never a security boundary (Vision §6).
- `evaluation.results` may list only result files produced for **this digest**.

## 3. Capability contracts and semantic fixtures

A type-correct result can still mean something different. The council judged this the hardest problem (seat 06). So every contract carries:

1. `meaning`: a plain-language definition of a true result, including edge cases (≥40 characters, enforced by the schema).
2. At least 10 meaning fixtures, which must include positive, negative, wrong-unit, wrong-edition, scope-narrower, scope-wider and fabricated-source cases (see the sample in the example package).
3. `child_predicates`: what it may **propose**. Proposals are logged and require approval in v0.x.

Conformance (`ih pkg conform <dir>`): run every fixture with k=3 repeats for stochastic packages. Pass when every deterministic expectation holds and the stochastic agreement rate is ≥ the threshold the contract declares (default 0.9). Output an [eval-result](../schemas/eval-result.schema.json) with `assurance=contributor_reported`.

## 4. Lifecycle

```
draft → validate (schema) → conform (fixtures) → lock (digest) → compare (paired, equal budget, vs parent or generalist) → publish (git tag + digest) → [reproduced by another party]
```

Status labels shown to users, each with its evidence: `schema-valid`, `conformance-pass@<digest>`, `compared@<suite>:<decision>`, `reproduced-by:<principal>`, `deprecated`, `quarantined`. There is no single "verified" badge (Vision §9.3 asked for a definition; this is it).

## 5. Distribution (v0.x)

- **Local directory registry.** `packages/` in the project, referenced by digest from `ih.lock.json`.
- **Git index.** A public repository `agentigence/index` with one JSON file per package version (id, version, digest, source URL, license, contract predicates, result file links). Installation fetches by URL and verifies the digest. This matches the Claude Code plugin-marketplace pattern (a git repo plus a manifest with ref/sha pinning), so a package can also be offered there.
- No hosted Hub until the decision report §7 criteria pass. MCP Registry listings may be linked for tool adapters. They are metadata only and unvetted.

## 6. Signing and provenance

Releases carry a SHA-256 digest in the index. Optional: a Sigstore bundle over the package archive, and an in-toto Statement with SLSA provenance (`predicateType: https://slsa.dev/provenance/v1`, current spec v1.2) when built in CI. A signature establishes who published the bytes. It says nothing about quality or behaviour.

## 7. The outside-author swap test (portability claim)

This is the only evidence for the portability claim (Vision §19, seat 07):

1. A developer unfamiliar with the project receives only the quickstart, the `passage_supports_claim` contract and fixtures.
2. They author a variant (declarative, or an uncontained no-network subprocess).
3. `ih pkg conform` passes. The variant is swapped into `claim-support-brief` by changing only the lockfile.
4. The same swap works in a second consuming workflow (`computational-claim-check`'s locator step or a citation-support fixture set) without host patches.
5. A third person runs the paired comparison offline from the exported bundles and gets the same result rows.

Recorded: cold install time, active time, help requests, host patches needed (target 0), semantic mismatches escaping fixtures. Thresholds are in [15-acceptance-tests.md §6](15-acceptance-tests.md).

## 8. Contribution process

1. Open an issue naming the predicate and the failure case that motivates the package (from the capability-gap log or a known-failure list).
2. Submit the package directory. CI runs schema validation, conformance and a permission diff.
3. A package maintainer reviews it. The benchmark maintainer runs the paired comparison on the holdout (the contributor never sees the holdout).
4. The result is published with its denominators, including failures. Negative results stay listed.

Roles and custody are in [12-security-governance.md §9](12-security-governance.md).
