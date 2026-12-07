-- run.db schema, copied verbatim from spec/docs/13-data-model-and-api.md §1.
-- Additions below the marked line enforce invariants the spec states in prose
-- (I13: failed attempts are never deleted; artifacts are immutable). They are
-- recorded as deviations in docs/handoffs/H02-report.md.
-- db.py applies this file inside one transaction: it strips the leading PRAGMA
-- line, sets journal_mode=WAL first, and sets user_version last, so a crash
-- during creation cannot leave a half-built database marked as current.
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
CREATE UNIQUE INDEX attempts_effect ON attempts(effect_id) WHERE state NOT IN ('REFUSED','NOT_SENT');  -- ADR-016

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

-- ---- additions (not in docs/13 DDL; enforce I13 and artifact immutability) ----
CREATE TRIGGER attempts_no_delete BEFORE DELETE ON attempts BEGIN SELECT RAISE(ABORT,'attempts are never deleted (I13)'); END;
CREATE TRIGGER artifacts_no_update BEFORE UPDATE ON artifacts BEGIN SELECT RAISE(ABORT,'artifacts are immutable'); END;
CREATE TRIGGER artifacts_no_delete BEFORE DELETE ON artifacts BEGIN SELECT RAISE(ABORT,'artifacts are immutable'); END;
CREATE INDEX events_by_run ON events(run_id, seq);
-- INSERT OR REPLACE deletes the old row without firing DELETE triggers (unless
-- recursive_triggers is on) and never fires UPDATE triggers. Block it explicitly.
CREATE TRIGGER events_no_replace BEFORE INSERT ON events
  WHEN EXISTS (SELECT 1 FROM events WHERE seq = NEW.seq OR event_id = NEW.event_id)
  BEGIN SELECT RAISE(ABORT,'append-only'); END;
CREATE TRIGGER attempts_no_replace BEFORE INSERT ON attempts
  WHEN EXISTS (SELECT 1 FROM attempts WHERE attempt_id = NEW.attempt_id)
  BEGIN SELECT RAISE(ABORT,'attempts are never replaced (I13)'); END;
CREATE TRIGGER artifacts_no_replace BEFORE INSERT ON artifacts
  WHEN EXISTS (SELECT 1 FROM artifacts WHERE digest = NEW.digest OR artifact_id = NEW.artifact_id)
  BEGIN SELECT RAISE(ABORT,'artifacts are immutable'); END;
-- A terminal attempt never changes again (I13: a failed attempt cannot be rewritten as settled).
CREATE TRIGGER attempts_terminal_frozen BEFORE UPDATE ON attempts
  WHEN OLD.state IN ('SETTLED','REFUSED','UNRESOLVABLE','ABANDONED','NOT_SENT')
  BEGIN SELECT RAISE(ABORT,'terminal attempts are immutable (I13)'); END;
-- Negative results are never deleted (I13).
CREATE TRIGGER claims_no_delete BEFORE DELETE ON claims BEGIN SELECT RAISE(ABORT,'claims are never deleted (I13)'); END;
CREATE TRIGGER reviews_no_delete BEFORE DELETE ON reviews BEGIN SELECT RAISE(ABORT,'reviews are never deleted (I13)'); END;
CREATE TRIGGER objections_no_delete BEFORE DELETE ON objections BEGIN SELECT RAISE(ABORT,'objections are never deleted (I13)'); END;
-- ---- H04 amendments (ADR-017; review D7) ----
-- budget_class: which share of the run budget a task draws on.
ALTER TABLE tasks ADD COLUMN budget_class TEXT NOT NULL DEFAULT 'work' CHECK (budget_class IN ('work','verification'));
-- optional: predefined node the human may disable at plan approval (scheduler priority).
ALTER TABLE tasks ADD COLUMN optional INTEGER NOT NULL DEFAULT 0;
-- UNIQUE(run_id,node_id,obligation_id) does not constrain NULL obligations; this does.
CREATE UNIQUE INDEX tasks_node_key ON tasks(run_id, node_id, COALESCE(obligation_id, ''));
-- run inputs by name (digest of the bytes supplied at run creation)
CREATE TABLE run_inputs (run_id TEXT NOT NULL REFERENCES runs, name TEXT NOT NULL, digest TEXT NOT NULL,
  PRIMARY KEY (run_id, name));
-- committed task results, one per task per input revision (I3: COMPLETED needs a committed artifact)
CREATE TABLE task_results (task_id TEXT NOT NULL REFERENCES tasks, input_revision INTEGER NOT NULL,
  artifact_digest TEXT NOT NULL REFERENCES artifacts(digest), kind TEXT NOT NULL, committed_event INTEGER NOT NULL,
  PRIMARY KEY (task_id, input_revision));
CREATE TRIGGER task_results_no_update BEFORE UPDATE ON task_results BEGIN SELECT RAISE(ABORT,'results are immutable'); END;
CREATE TRIGGER task_results_no_delete BEFORE DELETE ON task_results BEGIN SELECT RAISE(ABORT,'results are immutable'); END;
-- v3 (H06, ADR-024, ADR-025): ledger provenance. Who wrote a review and with which checker decides
-- whether it can count as a check record; sources name the record that proves their bytes.
ALTER TABLE sources ADD COLUMN run_id TEXT REFERENCES runs;
ALTER TABLE sources ADD COLUMN retrieval_kind TEXT CHECK (retrieval_kind IN ('attempt','ingest','extraction'));
ALTER TABLE sources ADD COLUMN retrieval_ref TEXT;
ALTER TABLE sources ADD COLUMN retrieval_digest TEXT;
ALTER TABLE reviews ADD COLUMN run_id TEXT REFERENCES runs;
ALTER TABLE reviews ADD COLUMN writer TEXT NOT NULL DEFAULT 'worker' CHECK (writer IN ('controller','worker'));
ALTER TABLE reviews ADD COLUMN checker_id TEXT;
ALTER TABLE reviews ADD COLUMN checker_digest TEXT;
ALTER TABLE reviews ADD COLUMN result_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE objections ADD COLUMN run_id TEXT REFERENCES runs;
ALTER TABLE claims ADD COLUMN depends_json TEXT NOT NULL DEFAULT '[]';
CREATE TABLE scope_links (run_id TEXT NOT NULL REFERENCES runs, child TEXT NOT NULL, parent TEXT NOT NULL,
  approved_by TEXT NOT NULL, PRIMARY KEY (run_id, child));
CREATE TRIGGER reviews_deterministic_provenance BEFORE INSERT ON reviews
  WHEN NEW.deterministic = 1 AND (NEW.writer <> 'controller' OR NEW.checker_id IS NULL OR NEW.checker_digest IS NULL)
  BEGIN SELECT RAISE(ABORT,'a deterministic review needs the controller as writer and a checker digest (ADR-024)'); END;
CREATE TRIGGER reviews_frozen BEFORE UPDATE ON reviews
  WHEN NEW.review_id IS NOT OLD.review_id OR NEW.audit_kind IS NOT OLD.audit_kind OR NEW.verdict IS NOT OLD.verdict
    OR NEW.deterministic IS NOT OLD.deterministic OR NEW.independence_json IS NOT OLD.independence_json
    OR NEW.per_claim_json IS NOT OLD.per_claim_json OR NEW.attempt_id IS NOT OLD.attempt_id
    OR NEW.created_at IS NOT OLD.created_at OR NEW.run_id IS NOT OLD.run_id OR NEW.writer IS NOT OLD.writer
    OR NEW.checker_id IS NOT OLD.checker_id OR NEW.checker_digest IS NOT OLD.checker_digest
    OR NEW.result_json IS NOT OLD.result_json OR NEW.stale < OLD.stale
  BEGIN SELECT RAISE(ABORT,'reviews are immutable except for becoming stale'); END;
CREATE TRIGGER review_subjects_insert_once BEFORE INSERT ON review_subjects
  WHEN EXISTS (SELECT 1 FROM events WHERE subject_id = NEW.review_id AND type IN ('check.recorded','review.recorded'))
  BEGIN SELECT RAISE(ABORT,'review subjects are fixed when the review is recorded'); END;
CREATE TRIGGER review_subjects_no_update BEFORE UPDATE ON review_subjects
  BEGIN SELECT RAISE(ABORT,'review subjects are immutable'); END;
CREATE TRIGGER review_subjects_no_delete BEFORE DELETE ON review_subjects
  BEGIN SELECT RAISE(ABORT,'review subjects are immutable'); END;
ALTER TABLE sources ADD COLUMN requested_edition TEXT;
-- v4 (H07b, ADR-028): one source per work per run (T-DR-7); derived (extracted) sources name their extractor;
-- search receipts and dispositions for gap freshness (G2).
ALTER TABLE sources ADD COLUMN canonical_id TEXT;
ALTER TABLE sources ADD COLUMN retrieved_by_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE sources ADD COLUMN extractor_id TEXT;
ALTER TABLE sources ADD COLUMN extractor_digest TEXT;
CREATE UNIQUE INDEX sources_run_canonical ON sources(run_id, canonical_id) WHERE canonical_id IS NOT NULL;
CREATE TABLE search_receipts (receipt_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs,
  receiver TEXT NOT NULL, query_key TEXT NOT NULL, searched_at TEXT NOT NULL,
  artifact_digest TEXT NOT NULL REFERENCES artifacts(digest), attempt_id TEXT NOT NULL UNIQUE REFERENCES attempts,
  results_json TEXT NOT NULL);
CREATE TRIGGER search_receipts_no_update BEFORE UPDATE ON search_receipts
  BEGIN SELECT RAISE(ABORT,'receipts are immutable'); END;
CREATE TRIGGER search_receipts_no_delete BEFORE DELETE ON search_receipts
  BEGIN SELECT RAISE(ABORT,'receipts are immutable'); END;
CREATE TABLE search_dispositions (run_id TEXT NOT NULL REFERENCES runs, canonical_id TEXT NOT NULL,
  actor TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (run_id, canonical_id));
CREATE TRIGGER search_dispositions_no_delete BEFORE DELETE ON search_dispositions
  BEGIN SELECT RAISE(ABORT,'dispositions are never deleted'); END;
-- v5 (H08, ADR-029): each claim the intake analyst extracted, and the obligation the human reviews for it.
CREATE TABLE obligation_claims (obligation_id TEXT PRIMARY KEY REFERENCES obligations,
  run_id TEXT NOT NULL REFERENCES runs, claim_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
  UNIQUE (run_id, claim_id));
CREATE TRIGGER obligation_claims_no_update BEFORE UPDATE ON obligation_claims
  BEGIN SELECT RAISE(ABORT,'obligation-claim links are immutable'); END;
CREATE TRIGGER obligation_claims_no_delete BEFORE DELETE ON obligation_claims
  BEGIN SELECT RAISE(ABORT,'obligation-claim links are immutable'); END;
