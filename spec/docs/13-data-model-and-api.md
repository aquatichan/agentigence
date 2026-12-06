# Data model, interfaces and API

All JSON objects validate against [../schemas/](../schemas/) (JSON Schema 2020-12). IDs are typed ULIDs (`claim_01J…`). Digests are `sha256:<64 hex>`. Money is integer micro-dollars (`*_usd_micros`) in SQLite and USD numbers in JSON; convert at the boundary with `round(x * 1_000_000)`. No migration tooling beyond `PRAGMA user_version` in v0.1.

## 1. SQLite schema (`run.db`, WAL mode, single writer: the controller)

```sql
PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA user_version=1;

CREATE TABLE runs (
  run_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_digest TEXT NOT NULL,
  lock_digest TEXT NOT NULL, mode TEXT NOT NULL CHECK (mode IN ('simulation','replay','fresh_live')),
  state TEXT NOT NULL, budget_usd_micros INTEGER NOT NULL CHECK (budget_usd_micros > 0),
  reserved_verification_fraction REAL NOT NULL DEFAULT 0.3,
  policy_revision INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);

CREATE TABLE events (                       -- append-only; enforced by trigger below
  seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, run_id TEXT NOT NULL REFERENCES runs,
  type TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL, subject_id TEXT NOT NULL,
  from_state TEXT, to_state TEXT, reason TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}',
  prev_hash TEXT, hash TEXT NOT NULL);
CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;

CREATE TABLE obligations (
  obligation_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs, predicate TEXT NOT NULL,
  parameters_json TEXT NOT NULL, scope_json TEXT NOT NULL, acceptance_policy TEXT NOT NULL,
  origin TEXT NOT NULL, status TEXT NOT NULL, proposed_by_attempt TEXT, flow_label_json TEXT NOT NULL);

CREATE TABLE tasks (
  task_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs, node_id TEXT NOT NULL,
  obligation_id TEXT REFERENCES obligations, state TEXT NOT NULL, input_revision INTEGER NOT NULL DEFAULT 0,
  lease_token INTEGER NOT NULL DEFAULT 0, lease_holder TEXT, lease_expires_at TEXT,
  package_id TEXT NOT NULL, package_digest TEXT NOT NULL, context_policy TEXT NOT NULL,
  max_cost_usd_micros INTEGER NOT NULL, max_wall_seconds INTEGER NOT NULL, max_attempts INTEGER NOT NULL,
  skip_reason TEXT, UNIQUE (run_id, node_id, obligation_id));
CREATE TABLE task_inputs (task_id TEXT REFERENCES tasks, digest TEXT NOT NULL, PRIMARY KEY (task_id, digest));

CREATE TABLE grants (
  grant_id TEXT PRIMARY KEY, principal TEXT NOT NULL, audience TEXT NOT NULL, effect TEXT NOT NULL,
  input_digest TEXT, destinations_json TEXT NOT NULL, cost_cap_usd_micros INTEGER NOT NULL,
  uses_remaining INTEGER NOT NULL, expires_at TEXT NOT NULL, issued_policy_revision INTEGER NOT NULL,
  revoked_at TEXT);

CREATE TABLE attempts (                     -- effect ledger
  attempt_id TEXT PRIMARY KEY, effect_id TEXT NOT NULL, request_digest TEXT NOT NULL,
  task_id TEXT NOT NULL REFERENCES tasks, effect_class TEXT NOT NULL, receiver TEXT NOT NULL,
  receiver_dedup_json TEXT NOT NULL, state TEXT NOT NULL, reservation_usd_micros INTEGER NOT NULL,
  settled_usd_micros INTEGER, grant_id TEXT NOT NULL REFERENCES grants, policy_revision INTEGER NOT NULL,
  provider_request_id TEXT, model_json TEXT, usage_json TEXT, response_artifact TEXT,
  lease_token INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX attempts_effect ON attempts(effect_id) WHERE state NOT IN ('REFUSED');

CREATE TABLE artifacts (digest TEXT PRIMARY KEY, artifact_id TEXT UNIQUE NOT NULL, media_type TEXT NOT NULL,
  bytes INTEGER NOT NULL, produced_by_task TEXT, produced_by_attempt TEXT, flow_label_json TEXT NOT NULL,
  retention TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE artifact_parents (child TEXT REFERENCES artifacts, parent TEXT NOT NULL, PRIMARY KEY (child,parent));

CREATE TABLE sources (source_id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, identifier TEXT NOT NULL,
  retrieved_at TEXT NOT NULL, content_digest TEXT NOT NULL, edition TEXT, existence_check TEXT NOT NULL,
  source_family TEXT NOT NULL, quality TEXT NOT NULL, flow_label_json TEXT NOT NULL);

CREATE TABLE claims (claim_id TEXT NOT NULL, revision INTEGER NOT NULL, run_id TEXT NOT NULL REFERENCES runs,
  text TEXT NOT NULL, claim_type TEXT NOT NULL, claimed_scope_json TEXT NOT NULL, evidence_scope_json TEXT NOT NULL,
  support_status TEXT NOT NULL, reproduction_level TEXT NOT NULL, status TEXT NOT NULL, supersedes TEXT,
  date_sensitive INTEGER NOT NULL, PRIMARY KEY (claim_id, revision));
CREATE TABLE claim_evidence (claim_id TEXT, revision INTEGER, locator_json TEXT NOT NULL, relation TEXT NOT NULL);

CREATE TABLE deps (                         -- dependency index; reverse lookups by digest
  dependent_kind TEXT NOT NULL CHECK (dependent_kind IN ('claim','review','task')),
  dependent_id TEXT NOT NULL, dep_kind TEXT NOT NULL, dep_ref TEXT NOT NULL, dep_digest TEXT NOT NULL);
CREATE INDEX deps_by_digest ON deps(dep_digest);
CREATE INDEX deps_by_ref ON deps(dep_kind, dep_ref);

CREATE TABLE reviews (review_id TEXT PRIMARY KEY, audit_kind TEXT NOT NULL, verdict TEXT NOT NULL,
  deterministic INTEGER NOT NULL, independence_json TEXT NOT NULL, per_claim_json TEXT NOT NULL,
  attempt_id TEXT, stale INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE review_subjects (review_id TEXT REFERENCES reviews, subject_id TEXT, subject_digest TEXT);

CREATE TABLE objections (objection_id TEXT PRIMARY KEY, raised_by TEXT NOT NULL, kind TEXT NOT NULL,
  statement TEXT NOT NULL, evidence_json TEXT NOT NULL, status TEXT NOT NULL, resolution_note TEXT);
CREATE TABLE objection_claims (objection_id TEXT REFERENCES objections, claim_id TEXT);

CREATE TABLE change_requests (change_id TEXT PRIMARY KEY, run_id TEXT REFERENCES runs, origin TEXT NOT NULL,
  severity TEXT NOT NULL, severity_basis TEXT NOT NULL, description TEXT NOT NULL,
  changed_refs_json TEXT NOT NULL, impact_json TEXT, approval_id TEXT, status TEXT NOT NULL);

CREATE TABLE approvals (approval_id TEXT PRIMARY KEY, approver TEXT NOT NULL, action TEXT NOT NULL,
  subject_id TEXT NOT NULL, input_digest TEXT NOT NULL, destination TEXT, max_cost_usd_micros INTEGER NOT NULL,
  policy_revision INTEGER NOT NULL, granted_at TEXT NOT NULL, expires_at TEXT NOT NULL, consumed_by_event INTEGER);

CREATE TABLE capability_gaps (obligation_id TEXT PRIMARY KEY, predicate TEXT NOT NULL, reason TEXT NOT NULL, logged_at TEXT NOT NULL);
```

Budget invariant, checked inside every admission transaction:
`SUM(settled_usd_micros) + SUM(reservation_usd_micros WHERE state IN ('RESERVED','DISPATCHED','UNCERTAIN','ACKNOWLEDGED','UNRESOLVABLE')) + new_reservation ≤ budget_usd_micros × (1 − reserved_verification_fraction)` for non-verification tasks. Verification tasks may use the full `budget_usd_micros`. A SETTLED attempt counts only its settled amount; its reservation is released.

## 2. Python interfaces (package `intelligence_harness`)

```python
# ih/core/types.py  (pydantic v2 models generated from ../schemas; one class per schema)

# ih/control/controller.py
class Controller:
    def create_run(self, workflow: PackageRef, inputs: dict[str, Path], budget_usd: float, mode: RunMode) -> RunId: ...
    def approve_obligations(self, run_id: RunId, obligation_ids: list[str], approver: str) -> None: ...
    def lease_next(self, run_id: RunId, holder: str) -> Lease | None: ...
    def commit_result(self, task_id: str, lease_token: int, result: TypedResult) -> CommitOutcome: ...  # rejects stale tokens
    def submit_change(self, run_id: RunId, change: ChangeRequestIn) -> ChangeRequest: ...  # computes impact; S3/S4 wait for approval
    def apply_change(self, change_id: str, approval_id: str | None) -> None: ...
    def recover(self, run_id: RunId) -> RecoveryReport: ...
    def compute_level(self, claim_id: str) -> ReproductionLevel: ...      # deterministic; §7 of master architecture

# ih/broker/broker.py
class Broker:
    def effect(self, grant_id: str, task_id: str, lease_token: int, request: EffectRequest) -> EffectResult: ...
    # EffectRequest: receiver, effect_class, request_bytes, max_cost_usd, flow_label
    # raises Refused(reason) before any network I/O; returns EffectResult(state, artifact_digest, usage, model)

# ih/providers/base.py
class ModelAdapter(Protocol):
    receiver: str                                   # e.g. "anthropic.messages"
    dedup: ReceiverDedup                            # supports_idempotency_key, window_seconds, supports_lookup
    def price(self, model: str, max_tokens: int, input_tokens_est: int) -> float: ...   # max exposure
    def invoke(self, req: ModelRequest) -> ModelResponse: ...    # MUST NOT retry; raises Uncertain on post-send failure
    def lookup(self, request_id: str) -> ModelResponse | None: ...  # only if dedup.supports_lookup

# ih/packages/loader.py
def load_lock(path: Path) -> Lockfile: ...           # verifies every package digest; refuses mismatch
def compile_workflow(pkg: PackageRef, lock: Lockfile) -> CompiledGraph: ...  # rejects schema/permission escalation

# ih/deps/index.py
class DependencyIndex:
    def record(self, dependent_kind: str, dependent_id: str, deps: list[Dep]) -> None: ...
    def impact(self, changed: list[ChangedRef]) -> Impact: ...   # reverse transitive closure

# ih/gates/engine.py
def evaluate(policy: AssurancePolicy, verdicts: list[Review]) -> GateOutcome: ...   # pure function
```

Result envelope returned by every worker (validated by the controller against the capability contract's `result_schema`):

```json
{"task_id": "task_…", "lease_token": 3, "kind": "candidate",
 "result": {"...": "per contract"}, "locators": [{"source_id": "…", "content_digest": "sha256:…", "kind": "byte_range", "start": 10, "end": 220}],
 "proposed_obligations": [], "scope_note": "edition 2024 only", "notes": "≤ 500 chars"}
```

## 3. CLI (v0.1)

| Command | Effect |
|---|---|
| `ih init` / `ih doctor` | Create a project; check Python, SQLite WAL, lockfile, providers (without printing secrets), sandbox, offline mode |
| `ih run create --workflow <id@ver> --input name=path --budget 3.00 [--mode simulation\|replay\|fresh_live]` | Compile and create |
| `ih obligations review <run>` | Show proposed root obligations as editable plain-language items; approve or edit |
| `ih run start\|pause\|resume\|cancel <run>` | Lifecycle |
| `ih run status <run>` | Separate counters (no single percentage) |
| `ih claims <run> [--stale\|--unsupported\|--not-checked]` | Claim view |
| `ih claim narrow <claim> --text "…" [--scope …]` / `ih claim unresolve <claim>` | Correction with preview of downstream effects; creates a new revision |
| `ih change <run> --source <id> --file new.pdf` | Submit a source revision; prints impact before applying |
| `ih uncertain <run>` / `ih uncertain abandon <attempt>` | Review UNCERTAIN effects |
| `ih bundle export <run> [--sign key]` / `ih bundle verify <bundle>` | Offline export and verification |
| `ih pkg validate <dir>` / `ih pkg conform <dir>` / `ih pkg lock` | Package tooling ([10-package-development.md](10-package-development.md)) |
| `ih eval run <suite> --arm <id>` / `ih eval export-inspect <suite>` | Evaluation ([11-arena-and-evaluation.md](11-arena-and-evaluation.md)) |

Exit codes: 0 ok; 2 validation error; 3 refused by policy; 4 budget exhausted; 5 UNCERTAIN effects pending; 6 integrity failure.

## 4. HTTP API

None in v0.x. A read-only FastAPI layer over `run.db` may be added for a future viewer. It must not write.

## 5. Bundle layout

```
bundle-<run_id>/
  bundle.json               # run-bundle.schema.json
  ro-crate-metadata.json    # RO-Crate 1.2 view of the same files
  statement.intoto.json     # in-toto Statement v1 over bundle.json digest (optional signature)
  events.jsonl              # full hash-chained event log
  ledger/claims.jsonl  ledger/reviews.jsonl  ledger/objections.jsonl  ledger/attempts.jsonl
  artifacts/<sha256>        # included or redacted per flow label
  sources/<sha256>          # only if license permits; else private_reference entries
  report/brief.md           # every factual sentence anchored to a claim id
  lock.json  workflow.json
```

`ih bundle verify` checks: every file digest, the event hash chain to `event_log_head`, the signature if present (meaning limited to the key holder), that no claim marked current depends on a digest absent from the bundle, and that R-levels recompute to the stored values.

## 6. Instances

Validated example instances are in [../examples/instances/](../examples/instances/). [../tools/validate_repo.py](../tools/validate_repo.py) validates every example against its schema.
