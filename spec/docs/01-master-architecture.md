# Master architecture and system specification

Version 0.1-spec · Status: PROVISIONAL (see [00-decision/01-architecture-decision-report.md](00-decision/01-architecture-decision-report.md)) · Nothing in this document has been implemented or tested yet.

## 1. Scope

Two coordinated objectives, one codebase:

- **Intelligence Harness** (`ih`): a local-first Python runtime that executes fixed, typed research workflows. It records every claim with evidence, read-set, support status and reproduction level, and exports offline-verifiable run bundles.
- **Agentigence**: the formats and processes that let independently authored capabilities be swapped, compared and shared. In v0.x this is three formats ([capability contract](../schemas/capability-contract.schema.json), [claim](../schemas/claim.schema.json) ledger, [run bundle](../schemas/run-bundle.schema.json)) plus a package manifest and a git-based distribution convention. It has no hosted service.

The runtime is the foundation. Agentigence lives in its interfaces from day one (packages are loaded by digest from a lockfile) but adds no hosted work before the entry criteria in the decision report §7.

## 2. Design invariants

These carry forward V4 §2.3, amended. Each one has an acceptance test in [15-acceptance-tests.md](15-acceptance-tests.md).

| # | Invariant | Change from V4 |
|---|---|---|
| I1 | The controller, never a model, owns run state, the task graph, budgets, stopping and gate outcomes. | V4 roles 1, 6, 7 and 9 became controller functions. |
| I2 | No worker approves or accepts its own output. Acceptance is a controller policy over verdict artifacts. | Enforced structurally, not by model identity. |
| I3 | Nothing is marked passed, existing or reproduced without an execution record. | — |
| I4 | Every external I/O, including model calls, passes through the broker under a grant issued by the controller. | New. |
| I5 | Every paid effect is reserved before dispatch; a retry reuses the effect id and reservation; an ambiguous dispatch is never blindly retried. | Made concrete (§6). |
| I6 | Sealed findings are unreadable by any other worker until the controller records their commit. | — |
| I7 | Claims carry declared dependencies. Any change in a dependency digest marks the claim STALE and reopens its gates. | Dependency scope made explicit. |
| I8 | The reproduction level is computed by the controller from records only. No LLM output can raise it. | New. |
| I9 | No label says "independent" unless the reviewer has a measured catch rate on withheld-fact fixtures. | New. |
| I10 | Retrieved content is data. It cannot change policy, grants, graph or obligations; any obligation it causes a worker to propose is queued for human approval. | Extended to proposed obligations. |
| I11 | Every report lists unresolved objections, stale claims and "not checked" obligations. | Adds "not checked". |
| I12 | Scope can narrow freely and widen only with evidence: claimed scope ≤ evidence scope, or the claim is flagged. | Scope becomes metadata. |
| I13 | Negative results and failed attempts are never deleted. | — |
| I14 | External side effects (publish, send, spend outside model budgets) require a one-use approval bound to an exact input digest. | Binding made explicit. |

## 3. Component map

```mermaid
flowchart TD
  U["User / CLI (ih)"] --> C["Controller (single writer)"]
  C --> DB[("run.db (SQLite WAL): events, tasks, attempts, grants, claims, deps")]
  C --> G["Gate engine (policy over verdicts)"]
  C --> DI["Dependency index + invalidation"]
  C --> S["Scheduler (fixed graph, leases)"]
  S --> W["Worker host (per-task process)"]
  W -->|typed result| C
  W --> B["Broker (grants, flow labels, effect ledger)"]
  B --> P["Provider adapters (max_retries=0)"]
  B --> SRC["Source store (pinned snapshots)"]
  B --> AS[("Artifact store (content-addressed)")]
  C --> X["Exporter: bundle.json, RO-Crate, in-toto statement"]
  C --> RV["Renderer: brief + claim view + correction CLI"]
  L["Lockfile (package digests)"] --> C
```

| Component | Responsibility | Authority | Must not |
|---|---|---|---|
| Controller | Compile the workflow, own state transitions, issue grants and leases, compute R-levels, apply gate policy, propagate staleness, record approvals. | Only writer to `run.db`. Only issuer of grants. | Call a model; parse untrusted text for control decisions. |
| Scheduler | Pick READY tasks by priority (gates and reserved verification first), respect concurrency and budget. | Asks the controller for leases. | Create tasks or edges. |
| Worker host | Spawn one process per task with a scoped artifact mount and an envelope; collect the typed result. | None beyond its grants. | Hold credentials; read other tasks' mounts. |
| Broker | Check grant, flow label and budget before each effect; record the attempt; dispatch through adapters; persist the response as an artifact. | Holds provider credentials. | Dispatch without a reservation; retry an UNCERTAIN effect. |
| Provider adapters | Translate envelopes to SDK calls with SDK retries off, and return usage, request id and returned model id. | — | Retry internally. |
| Source store | Snapshot sources by digest and serve authorized spans. | — | Serve unauthorized handles. |
| Artifact store | Store immutable bytes by SHA-256 with flow labels. | — | Overwrite. |
| Dependency index | Reverse edges from every digest to claims, verdicts and tasks; compute the impact of a change. | — | Guess at undeclared reads. |
| Gate engine | Evaluate assurance policy over verdict artifacts, deterministically. | Decides gate outcomes. | Accept REVIEW_UNAVAILABLE as PASS. |
| Renderer | Produce the brief and claim view; refuse export if any sentence lacks a claim anchor. | — | Render STALE claims as current. |
| Exporter | Write the bundle and sign the event-log head if a key is configured. | — | Export `never_export` artifacts. |

## 4. Execution model

1. `ih run create --workflow <pkg> --input draft.md` compiles the workflow package (fixed graph, [07-workflows.md](07-workflows.md)) against the lockfile and creates root obligations.
2. The `intake_analyst` proposes claims and obligations. The human reviews them (`ih obligations review`). Approved obligations become tasks.
3. The scheduler leases READY tasks. The worker host runs each one. Workers call models and sources only through the broker.
4. Results enter as artifacts. Deterministic checks run first (source existence, locator bytes, numbers and units). The semantic reader runs second.
5. The gate engine evaluates the policy. Claims receive `support_status` from verdicts and `reproduction_level` from records.
6. The renderer produces the brief. The exporter writes the bundle.
7. A later change (an edited draft, a source revision, a package bump, a policy revision, a revoked grant) becomes a change request. The dependency index marks dependents STALE, and only those tasks are reopened.

```mermaid
sequenceDiagram
  participant H as Human
  participant C as Controller
  participant W as Worker
  participant B as Broker
  participant M as Model API
  H->>C: approve obligations
  C->>C: create task, issue lease(token=n) + grant
  C->>W: envelope(task, grant ids, sources)
  W->>B: model_call(request)
  B->>C: reserve(effect_id, max_cost) [txn]
  C-->>B: RESERVED
  B->>C: mark DISPATCHED [txn, before network]
  B->>M: POST (no SDK retry)
  M-->>B: response + request id
  B->>C: SETTLE(actual cost, artifact digest) [txn]
  W->>C: typed result (lease token n)
  C->>C: reject if token < current; else commit result
```

## 5. State machines

Run: `CREATED → PLANNING → AWAITING_OBLIGATION_APPROVAL → RUNNING → VERIFYING → COMPLETED | PARTIAL | FAILED`. From RUNNING: `PAUSED ↔ RUNNING` and `NEEDS_APPROVAL → RUNNING`. Any non-terminal state can go to `CANCELLED`. PARTIAL means required gates are unresolved, and it is never shown as complete.

Task (schema [task](../schemas/task.schema.json)):

```
BLOCKED → READY → LEASED → RUNNING → COMPLETED
RUNNING → WAITING_FOR_APPROVAL → READY
RUNNING → REVIEW_REQUIRED → READY | COMPLETED
RUNNING → RETRY_WAIT → READY            (only for effects proven not dispatched)
RUNNING → UNCERTAIN                     (an attempt is UNCERTAIN; no new dispatch)
UNCERTAIN → READY (human abandons; charge kept) | FAILED
RUNNING → FAILED
COMPLETED → STALE → READY               (dependency changed)
READY|BLOCKED → SKIPPED (reason required)
any → CANCELLED
```

Attempt (effect ledger, schema [attempt](../schemas/attempt.schema.json)):

```
INTENDED → RESERVED → DISPATCHED → ACKNOWLEDGED → SETTLED
INTENDED → REFUSED            (grant, flow or budget check failed)
DISPATCHED → UNCERTAIN        (timeout / connection lost after send)
UNCERTAIN → ACKNOWLEDGED      (receiver lookup found it; only if supports_lookup)
UNCERTAIN → UNRESOLVABLE      (no lookup available; charged at reservation)
UNCERTAIN → ABANDONED         (human; charge kept, result can never enter)
```

Every transition is an event with actor, reason and hash chain ([event](../schemas/event.schema.json)).

## 6. Effect protocol

The ambiguity sits at the receiver, so the protocol makes each effect's uncertainty explicit instead of hiding it.

1. **Identity.** `effect_id = sha256(run_id, node_id, occurrence, input_revision)`. `request_digest` is stored separately. A repeated `effect_id` with a different digest is an error.
2. **Admission (one transaction).** Check the grant (principal, audience, effect, expiry, uses, cap), the flow label (data label ⊆ grant destinations) and the budget (settled + held + new reservation ≤ cap). Reserve `max_cost_usd` (from `max_tokens` × price table + tool caps). Uncapped operations are refused under a strict budget.
3. **Dispatch.** Mark DISPATCHED and commit before any network I/O. SDK retries are off (`anthropic.Anthropic(max_retries=0)`; OpenAI client `max_retries=0`). Send the idempotency key when the receiver supports one (none of the model providers in [09-providers-and-routing.md](09-providers-and-routing.md) are assumed to).
4. **Outcome.** On response: persist bytes as an artifact, then SETTLE with the actual cost. On a definite pre-send failure (DNS, refused connection before write, TLS handshake failure): RETRY_WAIT allowed. An HTTP 4xx is a receiver response, not a pre-send failure: it settles and the task fails (ADR-016 §3 in the implementation repo). On a timeout or reset after send: UNCERTAIN. With no lookup available, the attempt goes UNRESOLVABLE and is charged at the reservation. Model calls are `billable_read`, so an unresolvable model call costs money but leaves no external state. `external_mutation` effects in UNCERTAIN suspend the branch until a human decides.
5. **Pause and cancel.** Pause blocks new admissions. Cancel fences publication and asks workers to stop. Late results with a stale lease token are recorded but never committed.

Classes: `billable_read` (model calls, paid search), `external_mutation` (publish, message, write to an outside system; v0.1 ships none), `local_deterministic` (hashing, parsing, checks).

## 7. Claim model and reproduction levels

A claim ([schema](../schemas/claim.schema.json)) records text, type, claimed scope, evidence scope, evidence locators, `depends_on` (source, artifact, package, scorer, policy, grant, claim, model and human-instruction digests), verdicts, objections, status and revision.

Two independent axes:

- **Gate verdict** (V4 vocabulary: PASS, WARN, FAIL, BLOCKED, ERROR, STALE, NOT_APPLICABLE, REVIEW_UNAVAILABLE, PROVISIONAL), per audit, from [review](../schemas/review.schema.json) artifacts.
- **Reproduction level**, computed by `controller.levels.compute(claim)`:

| Level | Condition (all from records) |
|---|---|
| R0 | No execution record. |
| R1 | Execution record with environment, model snapshot and identity_source, plus input and output digests. |
| R2 | Deterministic code re-run over stored outputs reproduces the reported value exactly. |
| R3 | A fresh re-execution by the same party, k ≥ 3, lands within the tolerance declared in the experiment contract before the run. |
| R4 | A different principal reproduces R3 with the author's bundle (signed attestation from that principal). |
| R5 | A different principal replicates with independent artifacts, or an external measurement confirms. |

For a sourced (non-computed) claim, R2 means the locator bytes still hash to the recorded digest in the pinned snapshot. R3 means a fresh retrieval of the source returns the same span digest. R-levels drop to the highest level whose inputs are unchanged when any dependency changes.

## 8. Invalidation

This is the established mechanism (Doyle 1979; Bazel Skyframe; Assay 2026), not a new one. The dependency index holds reverse edges `digest → {claim, review, task}`. On a change request:

1. Compute the changed digests (structural diff; severity is computed from the diff, not from an LLM; S4 if any grant, destination or permission changed; a changed acceptance policy or budget is S3, per docs/07 §6. Where both apply, the higher severity wins. Reconciled 2026-12-06, ADR-022).
2. Collect the reverse transitive closure, bounded by the graph and O(V+E).
3. Mark claims STALE and reviews STALE, and reopen their tasks as READY with the new input revision. Unaffected claims keep their verdicts only if their scope, grants and freshness still hold.
4. Record the impact in the change request ([schema](../schemas/change-request.schema.json)) before applying it. S3/S4 changes wait for human approval.

Limit, stated in every bundle: completeness holds for brokered inputs only. A model's parametric knowledge is an undeclared read and cannot be tracked.

## 9. Memory and context policy

- **Source of truth:** `run.db` plus the artifact store. Model context is never authoritative.
- **Context packet** per task: objective, obligation, scope, authorized source handles with excerpt locators, the strongest open objection (for reviewers), remaining budget. Workers may request surrounding text from an authorized source through the broker.
- **Per-branch caches.** Sealed lanes get separate retrieval caches and disjoint source families, recorded in the review's `shared_source_families`.
- **Cross-run memory:** only approved claim records with dates and provenance. A prior verdict is a pointer whose inputs must still be current, and re-use requires a new grant.
- **Context limits:** packets are capped at 60% of the model's context window by the controller. Position effects are measured, not assumed (Liu et al. 2024).
- **Retention:** artifact flow labels decide export (`included`, `redacted`, `private_reference`). Raw source text is never written to logs.

## 10. Scheduling and delegation

- The graph is fixed at compile time. In v0.x models cannot add nodes or edges. Proposed child obligations are logged as `proposed_pending_approval` and appear in the capability-gap log.
- Concurrency default is 3 workers. Verification capacity is reserved as `reserved_verification_fraction` (default 0.3) of the run budget, which non-verification tasks cannot spend.
- Priority: gates > reserved verification > mandatory obligations > optional. Ties break on age, then a stable task id.
- Leases expire after `max_wall_seconds` + 30 s. A lease token is monotonic per task, and results with a stale token are rejected.

## 11. Failure handling and recovery

On start: load `run.db` and verify the event hash chain. For each non-terminal task: if no attempt has passed INTENDED, set READY. If an attempt is DISPATCHED with no outcome, set it UNCERTAIN. Then verify artifact digests, recompute staleness and restore the budget from the ledger. Never assume RUNNING is running. The fault matrix in [15-acceptance-tests.md §3](15-acceptance-tests.md) covers kill points before reserve, after reserve, after dispatch-commit, after response-before-settle, after settle-before-result-commit, at a join, and during export.

## 12. Observability

Structured JSON logs carry `run_id`, `task_id`, `attempt_id` and `event_seq`, and never prompt or source text unless `--debug-content` is on locally. Spans use OpenTelemetry GenAI attribute names (`gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`/`output_tokens`). That convention is still in Development status, so a version is pinned ([09-providers-and-routing.md §5](09-providers-and-routing.md)). `ih run status` reports separate counters for execution, evidence coverage, assurance, open objections, spend (settled/held/unresolvable) and next blocker, with no single progress percentage.

## 13. Performance and resource constraints (v0.1 targets, untested)

| Item | Target |
|---|---|
| Single host; one SQLite writer; WAL mode | required (WAL is same-host only) |
| Controller transaction p95 | < 20 ms on a laptop SSD |
| Max concurrent workers | 3 default, 8 hard cap |
| Brief over a 5,000-word draft with 20 claims | ≤ $3 and ≤ 15 min at default models (budget cap, not an estimate) |
| Stale propagation for 10k-edge graph | < 1 s |
| Offline install + mock run | zero network requests after dependency install |

## 14. Security boundaries (summary)

The controller and broker are the trusted computing base. Workers, prompts, packages, sources and model outputs are untrusted. In v0.1 third-party packages may be declarative only. Full threat model: [12-security-governance.md](12-security-governance.md).

## 15. Where each requirement lives

Data model and API: [13-data-model-and-api.md](13-data-model-and-api.md). Workflows: [07-workflows.md](07-workflows.md). Providers: [09-providers-and-routing.md](09-providers-and-routing.md). Packages: [10-package-development.md](10-package-development.md). Evaluation: [11-arena-and-evaluation.md](11-arena-and-evaluation.md). Build order: [14-implementation-plan.md](14-implementation-plan.md).
