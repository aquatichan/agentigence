"""Generate the repository's JSON Schemas (draft 2020-12) into repo/schemas/.
Run: python3 -I build_schemas.py /home/claude/repo
"""
import json, sys, pathlib

ROOT = pathlib.Path(sys.argv[1])
OUT = ROOT / "schemas"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://agentigence.dev/schemas/v0/"  # placeholder namespace; not a live URL
D = "https://json-schema.org/draft/2020-12/schema"

def ref(name, frag=None):
    return {"$ref": f"{name}.schema.json" + (f"#/$defs/{frag}" if frag else "")}

def c(frag):
    return {"$ref": f"common.schema.json#/$defs/{frag}"}

def obj(props, required, extra=False, **kw):
    o = {"type": "object", "properties": props, "required": required, "additionalProperties": extra}
    o.update(kw)
    return o

def enum(*v):
    return {"enum": list(v)}

def arr(items, **kw):
    a = {"type": "array", "items": items}
    a.update(kw)
    return a

S = {}

# ---------------------------------------------------------------- common
S["common"] = {
    "title": "Common definitions",
    "$defs": {
        "id": {"type": "string", "pattern": "^[a-z][a-z0-9_]*_[0-9A-HJKMNP-TV-Z]{26}$",
               "description": "Typed ULID: <kind>_<26-char Crockford ULID>, e.g. claim_01J..."},
        "digest": {"type": "string", "pattern": "^sha256:[0-9a-f]{64}$"},
        "timestamp": {"type": "string", "format": "date-time"},
        "semver": {"type": "string", "pattern": "^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)(-[0-9A-Za-z.-]+)?$"},
        "package_id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$"},
        "package_ref": obj({"id": c("package_id"), "version": c("semver"), "digest": c("digest")}, ["id", "version", "digest"]),
        "money_usd": {"type": "number", "minimum": 0, "description": "USD; store as integer micro-dollars in SQLite (REAL here only for JSON). JSON Schema multipleOf is not used because binary floats fail it."},
        "verdict": enum("PASS", "WARN", "FAIL", "BLOCKED", "ERROR", "STALE", "NOT_APPLICABLE", "REVIEW_UNAVAILABLE", "PROVISIONAL"),
        "support_status": enum("supported", "partially_supported", "contradicted", "unsupported", "not_checked", "not_applicable"),
        "reproduction_level": {"enum": ["R0", "R1", "R2", "R3", "R4", "R5"],
            "description": "R0 asserted; R1 execution receipt; R2 deterministic replay of recorded outputs; R3 same-party re-execution within declared tolerance; R4 other party reproduces with author artifacts; R5 replicated with independent artifacts or externally validated. Assigned only by the controller."},
        "scope": obj({
            "level": enum("global", "domain", "local", "hyperlocal"),
            "subject": {"type": "string", "minLength": 1},
            "time_window": {"type": "string"},
            "population": {"type": "string"},
            "parent_scope_id": {"type": ["string", "null"]},
        }, ["level", "subject"]),
        "visibility": enum("private", "project", "public"),
        "flow_label": obj({
            "project_id": {"type": "string"},
            "visibility": c("visibility"),
            "permitted_destinations": arr({"type": "string"}, description="Destination classes data with this label may reach, e.g. 'local', 'provider:anthropic', 'public_export'."),
            "tainted_by_untrusted": {"type": "boolean", "description": "True when any byte was derived from retrieved or third-party content."},
        }, ["project_id", "visibility", "permitted_destinations", "tainted_by_untrusted"]),
        "model_identity": obj({
            "requested": {"type": "string"},
            "returned": {"type": ["string", "null"]},
            "provider_family": {"type": ["string", "null"]},
            "identity_source": enum("provider-reported", "host-attested", "requested", "caller-declared", "unknown"),
        }, ["requested", "returned", "provider_family", "identity_source"]),
        "locator": obj({
            "source_id": c("id"),
            "content_digest": c("digest"),
            "kind": enum("byte_range", "page_span", "table_cell", "line_range", "xpath"),
            "start": {"type": ["integer", "string"]},
            "end": {"type": ["integer", "string"]},
            "quote_digest": c("digest"),
        }, ["source_id", "content_digest", "kind", "start", "end"]),
    },
}

# ---------------------------------------------------------------- capability contract (package unit)
S["capability-contract"] = {
    "title": "Capability contract (the replaceable unit)",
    "description": "Declares one typed obligation predicate a package can discharge, with meaning-and-scope fixtures. Docs: 10-package-development.md §3.",
    **obj({
        "predicate": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$", "description": "e.g. passage_supports_claim, quantity_in_edition"},
        "predicate_version": c("semver"),
        "meaning": {"type": "string", "minLength": 40, "description": "Plain-language definition of what a true result asserts, including edge cases."},
        "parameters_schema": {"type": "object", "description": "Embedded JSON Schema for obligation parameters."},
        "result_schema": {"type": "object", "description": "Embedded JSON Schema for the typed result."},
        "result_kinds": arr(enum("candidate", "contrary_evidence", "missing_input", "failure", "abstain"), minItems=1, uniqueItems=True),
        "determinism": enum("deterministic", "stochastic"),
        "fixtures": obj({
            "meaning": {"type": "string", "description": "Path to meaning fixtures (positive, negative, wrong-unit, wrong-edition, scope-mismatch cases)."},
            "min_cases": {"type": "integer", "minimum": 10},
        }, ["meaning", "min_cases"]),
        "child_predicates": arr({"type": "string"}, description="Obligations this capability may PROPOSE. Proposals are logged; dispatch requires approval in v1."),
    }, ["predicate", "predicate_version", "meaning", "parameters_schema", "result_schema", "result_kinds", "determinism", "fixtures"]),
}

# ---------------------------------------------------------------- package manifest
S["package-manifest"] = {
    "title": "Package manifest (agentigence.yaml, as JSON)",
    "description": "Docs: 10-package-development.md §2. A manifest is a declaration, never a security boundary.",
    **obj({
        "schema_version": {"const": "0.1"},
        "package": obj({
            "id": c("package_id"),
            "type": enum("role", "checker", "tool_adapter", "evaluator", "task_pack", "workflow", "policy", "provider_adapter"),
            "version": c("semver"),
            "display_name": {"type": "string"},
            "description": {"type": "string"},
            "license": {"type": "string"},
            "maintainers": arr({"type": "string"}, minItems=1),
        }, ["id", "type", "version", "license", "maintainers"]),
        "lineage": obj({
            "parent": {"anyOf": [c("package_ref"), {"type": "null"}]},
            "change_summary": {"type": "string"},
            "changed_paths": arr({"type": "string"}),
            "inherits_results": {"const": False, "description": "Variants never inherit evaluation results."},
        }, ["parent", "inherits_results"]),
        "provides": arr({"type": "string", "description": "path to a capability-contract file"}),
        "execution": obj({
            "kind": enum("declarative_prompt", "deterministic_python", "subprocess", "wasm"),
            "entry": {"type": "string"},
            "trusted_first_party": {"type": "boolean"},
        }, ["kind", "entry", "trusted_first_party"]),
        "model_requirements": obj({
            "required_features": arr(enum("structured_output", "tool_use", "long_context", "vision")),
            "tested_models": arr({"type": "string"}),
        }, ["required_features"]),
        "requested_grants": arr(obj({
            "effect": enum("model_call", "read_source", "public_search", "write_artifact", "execute_sandboxed", "network_egress"),
            "audience": {"type": "string"},
            "max_cost_usd_per_attempt": c("money_usd"),
        }, ["effect", "audience"])),
        "resources": obj({
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 86400},
            "max_turns": {"type": "integer", "minimum": 1},
            "max_output_bytes": {"type": "integer", "minimum": 1},
        }, ["timeout_seconds"]),
        "dependencies": arr(c("package_ref")),
        "evaluation": obj({
            "conformance_fixtures": {"type": "string"},
            "known_failures": {"type": "string"},
            "results": arr({"type": "string", "description": "paths to eval-result files produced for THIS digest"}),
        }, ["conformance_fixtures"]),
    }, ["schema_version", "package", "lineage", "provides", "execution", "requested_grants", "resources", "evaluation"]),
}

# ---------------------------------------------------------------- role contract
S["role-contract"] = {
    "title": "Role contract (founding-library entry)",
    "description": "Docs: 03-role-registry.md, roles/*.md. A role is a contract over capability predicates, not a persona.",
    **obj({
        "role_id": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"},
        "v4_number": {"type": "integer", "minimum": 1, "maximum": 55},
        "name": {"type": "string"},
        "division": enum("A", "B", "C", "D", "E", "F"),
        "disposition": enum("launch", "controller_function", "merged", "catalogue", "deferred", "removed"),
        "disposition_note": {"type": "string"},
        "merged_into": {"type": ["string", "null"]},
        "mission": {"type": "string"},
        "in_scope": arr({"type": "string"}),
        "out_of_scope": arr({"type": "string"}),
        "inputs": arr({"type": "string"}),
        "outputs": arr({"type": "string"}),
        "predicates": arr({"type": "string"}),
        "grants": arr({"type": "string"}),
        "prohibited": arr({"type": "string"}),
        "model_tier": enum("none", "fast", "strong", "strongest"),
        "context_policy": enum("not_applicable", "fresh", "sealed_blind", "continuing", "zero_context"),
        "evaluation": arr({"type": "string"}),
        "failure_conditions": arr({"type": "string"}),
        "escalation": {"type": "string"},
        "release_phase": enum("v0.1", "v0.2", "v0.3", "later", "never"),
    }, ["role_id", "v4_number", "name", "division", "disposition", "mission", "in_scope", "out_of_scope", "inputs", "outputs", "grants", "prohibited", "model_tier", "context_policy", "evaluation", "failure_conditions", "escalation", "release_phase"]),
}

# ---------------------------------------------------------------- workflow
node = obj({
    "id": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"},
    "kind": enum("obligation", "deterministic", "gate", "join", "human"),
    "predicate": {"type": "string"},
    "package": c("package_ref"),
    "role_id": {"type": "string"},
    "context_policy": enum("not_applicable", "fresh", "sealed_blind", "continuing", "zero_context"),
    "inputs": arr({"type": "string", "description": "upstream node ids or 'input:<name>'"}),
    "branch_group": {"type": ["string", "null"], "description": "Nodes with the same group run in parallel with sealed findings until the group's join."},
    "source_family": {"type": ["string", "null"], "description": "Only for sealed evaluation arms that require disjoint families. Research lanes use retrieval_mandate instead."},
    "retrieval_mandate": {"anyOf": [obj({
        "scope_level": enum("global", "domain", "local", "hyperlocal", "any"),
        "source_types": arr(enum("scholarly", "official", "news", "web", "dataset", "code", "user_supplied", "any"), minItems=1),
        "stance": enum("any", "contrary_only"),
        "origin": enum("retrieved", "user_supplied"),
    }, ["scope_level", "source_types", "stance", "origin"]), {"type": "null"}], "description": "What a research lane is asked to find. Mandates may overlap; independence is computed on sources, not on lanes."},
    "budget": obj({"max_cost_usd": c("money_usd"), "max_wall_seconds": {"type": "integer", "minimum": 1}}, ["max_cost_usd", "max_wall_seconds"]),
    "on_failure": enum("fail_run", "mark_partial", "skip_with_reason", "retry_once"),
    "optional": {"type": "boolean", "description": "Predefined node the human may enable or disable at plan approval. Disabled nodes become SKIPPED with reason. Adding a new node requires a new workflow version."},
    "enabled_by_default": {"type": "boolean"},
}, ["id", "kind", "inputs", "budget", "on_failure"])
S["workflow"] = {
    "title": "Workflow package graph",
    "description": "Docs: 07-workflows.md. Graphs are fixed at compile time in v0.x; models cannot add nodes or edges.",
    **obj({
        "schema_version": {"const": "0.1"},
        "workflow_id": {"type": "string"},
        "version": c("semver"),
        "inputs": arr(obj({"name": {"type": "string"}, "schema": {"type": "string"},
            "required": {"type": "boolean", "description": "false = the run may start without it"},
            "required_by_nodes": arr({"type": "string"}, description="Nodes that cannot run without this input even when it is optional for the run"),
            "on_missing": enum("refuse_run", "refuse_plan_approval_if_dependent_enabled", "skip_dependent_nodes"),
            "min_items": {"type": "integer", "minimum": 0}},
            ["name", "schema", "required", "required_by_nodes", "on_missing"])),
        "nodes": arr(node, minItems=1),
        "gates": arr(obj({
            "id": {"type": "string"},
            "after": arr({"type": "string"}, minItems=1),
            "policy": {"type": "string", "description": "assurance policy id, e.g. brief.v1"},
            "blocking_verdicts": arr(c("verdict")),
        }, ["id", "after", "policy", "blocking_verdicts"])),
        "outputs": arr({"type": "string"}, minItems=1),
        "run_budget": obj({"max_cost_usd": c("money_usd"), "max_wall_seconds": {"type": "integer", "minimum": 1}, "reserved_verification_fraction": {"type": "number", "minimum": 0, "maximum": 0.9}}, ["max_cost_usd", "max_wall_seconds", "reserved_verification_fraction"]),
        "completion": {"type": "string", "description": "Plain statement of when the run is COMPLETED vs PARTIAL."},
    }, ["schema_version", "workflow_id", "version", "inputs", "nodes", "gates", "outputs", "run_budget", "completion"]),
}

# ---------------------------------------------------------------- obligation
S["obligation"] = {
    "title": "Obligation (typed unit of required evidence/work)",
    **obj({
        "obligation_id": c("id"),
        "run_id": c("id"),
        "predicate": {"type": "string"},
        "parameters": {"type": "object"},
        "scope": c("scope"),
        "acceptance_policy": {"type": "string"},
        "freshness": obj({"max_age_days": {"type": ["integer", "null"]}, "requires_live_check": {"type": "boolean"}}, ["max_age_days", "requires_live_check"]),
        "origin": enum("workflow_root", "workflow_node", "proposed_by_producer", "human"),
        "status": enum("open", "leased", "discharged", "unmet", "capability_gap", "blocked", "proposed_pending_approval", "rejected"),
        "proposed_by_attempt": {"type": ["string", "null"]},
        "flow_label": c("flow_label"),
    }, ["obligation_id", "run_id", "predicate", "parameters", "scope", "acceptance_policy", "origin", "status", "flow_label"]),
}

# ---------------------------------------------------------------- task
S["task"] = {
    "title": "Task (compiled node instance)",
    **obj({
        "task_id": c("id"),
        "run_id": c("id"),
        "node_id": {"type": "string"},
        "obligation_id": {"type": ["string", "null"]},
        "state": enum("BLOCKED", "READY", "LEASED", "RUNNING", "WAITING_FOR_APPROVAL", "REVIEW_REQUIRED", "RETRY_WAIT", "UNCERTAIN", "COMPLETED", "FAILED", "SKIPPED", "CANCELLED", "STALE"),
        "lease": {"anyOf": [obj({"token": {"type": "integer", "minimum": 1}, "holder": {"type": "string"}, "expires_at": c("timestamp"), "target_revision": {"type": "integer", "minimum": 0}}, ["token", "holder", "expires_at", "target_revision"]), {"type": "null"}]},
        "input_digests": arr(c("digest")),
        "package": c("package_ref"),
        "context_policy": enum("not_applicable", "fresh", "sealed_blind", "continuing", "zero_context"),
        "budget": obj({"max_cost_usd": c("money_usd"), "max_wall_seconds": {"type": "integer"}, "max_attempts": {"type": "integer", "minimum": 1, "maximum": 5}}, ["max_cost_usd", "max_wall_seconds", "max_attempts"]),
        "grant_ids": arr(c("id")),
        "skip_reason": {"type": ["string", "null"]},
    }, ["task_id", "run_id", "node_id", "state", "input_digests", "package", "context_policy", "budget", "grant_ids"]),
}

# ---------------------------------------------------------------- attempt / effect ledger
S["attempt"] = {
    "title": "Attempt (effect ledger row)",
    "description": "Docs: 01-master-architecture.md §6. One row per logical effect. Retries reuse effect_id and reservation.",
    **obj({
        "attempt_id": c("id"),
        "effect_id": {"type": "string", "description": "hash(run_id, node_id, occurrence, input_revision) — stable logical identity"},
        "request_digest": c("digest"),
        "task_id": c("id"),
        "effect_class": enum("billable_read", "external_mutation", "local_deterministic"),
        "receiver": {"type": "string", "description": "e.g. anthropic.messages, mock.receiver, filesystem.artifacts"},
        "receiver_dedup": obj({"supports_idempotency_key": {"type": "boolean"}, "window_seconds": {"type": ["integer", "null"]}, "supports_lookup": {"type": "boolean"}}, ["supports_idempotency_key", "window_seconds", "supports_lookup"]),
        "state": enum("INTENDED", "RESERVED", "DISPATCHED", "ACKNOWLEDGED", "SETTLED", "UNCERTAIN", "UNRESOLVABLE", "ABANDONED", "REFUSED"),
        "reservation_usd": c("money_usd"),
        "settled_usd": {"anyOf": [c("money_usd"), {"type": "null"}]},
        "grant_id": c("id"),
        "policy_revision": {"type": "integer", "minimum": 0},
        "provider_request_id": {"type": ["string", "null"]},
        "model": {"anyOf": [c("model_identity"), {"type": "null"}]},
        "usage": {"type": ["object", "null"]},
        "response_artifact_id": {"type": ["string", "null"]},
        "lease_token": {"type": "integer", "minimum": 1},
        "created_at": c("timestamp"),
        "updated_at": c("timestamp"),
    }, ["attempt_id", "effect_id", "request_digest", "task_id", "effect_class", "receiver", "receiver_dedup", "state", "reservation_usd", "grant_id", "policy_revision", "lease_token", "created_at", "updated_at"]),
}

# ---------------------------------------------------------------- grant
S["grant"] = {
    "title": "Capability grant (issued only by the controller)",
    **obj({
        "grant_id": c("id"),
        "principal": {"type": "string", "description": "task_id or human principal"},
        "audience": {"type": "string", "description": "receiver this grant is valid for"},
        "effect": enum("model_call", "read_source", "public_search", "write_artifact", "execute_sandboxed", "network_egress", "publish", "approve_gate"),
        "input_digest": {"anyOf": [c("digest"), {"type": "null"}]},
        "allowed_flow_destinations": arr({"type": "string"}),
        "cost_cap_usd": c("money_usd"),
        "uses_remaining": {"type": "integer", "minimum": 0},
        "expires_at": c("timestamp"),
        "issued_policy_revision": {"type": "integer", "minimum": 0},
    }, ["grant_id", "principal", "audience", "effect", "allowed_flow_destinations", "cost_cap_usd", "uses_remaining", "expires_at", "issued_policy_revision"]),
}

# ---------------------------------------------------------------- event
S["event"] = {
    "title": "Event (append-only log entry)",
    **obj({
        "seq": {"type": "integer", "minimum": 1},
        "event_id": c("id"),
        "run_id": c("id"),
        "type": {"type": "string", "pattern": "^[a-z_]+\\.[a-z_]+$"},
        "actor": {"type": "string", "description": "controller | human:<id> | task:<id>"},
        "at": c("timestamp"),
        "subject_id": {"type": "string"},
        "from_state": {"type": ["string", "null"]},
        "to_state": {"type": ["string", "null"]},
        "reason": {"type": "string"},
        "payload": {"type": "object"},
        "prev_hash": {"anyOf": [c("digest"), {"type": "null"}]},
        "hash": c("digest"),
    }, ["seq", "event_id", "run_id", "type", "actor", "at", "subject_id", "reason", "prev_hash", "hash"]),
}

# ---------------------------------------------------------------- artifact
S["artifact"] = {
    "title": "Artifact (content-addressed, immutable)",
    **obj({
        "artifact_id": c("id"),
        "digest": c("digest"),
        "media_type": {"type": "string"},
        "bytes": {"type": "integer", "minimum": 0},
        "produced_by_task": {"type": ["string", "null"]},
        "produced_by_attempt": {"type": ["string", "null"]},
        "parents": arr(c("digest")),
        "flow_label": c("flow_label"),
        "retention": enum("keep", "redact_on_export", "delete_after_run", "never_export"),
        "created_at": c("timestamp"),
    }, ["artifact_id", "digest", "media_type", "bytes", "parents", "flow_label", "retention", "created_at"]),
}

# ---------------------------------------------------------------- source
S["source"] = {
    "title": "Source record",
    **obj({
        "source_id": c("id"),
        "kind": enum("paper", "specification", "dataset", "web_page", "repository", "document", "standard", "other"),
        "title": {"type": "string"},
        "identifier": {"type": "string", "description": "DOI, arXiv id, URL or local path"},
        "retrieved_at": c("timestamp"),
        "content_digest": c("digest"),
        "edition": {"type": ["string", "null"]},
        "existence_check": enum("verified", "unverified", "not_found"),
        "source_family": {"type": "string", "description": "Used to assign disjoint families to sealed evaluation branches."},
        "canonical_id": {"type": "string", "description": "One identity per work: normalized DOI/arXiv id/URL, else content digest. Duplicates across lanes collapse to it."},
        "retrieved_by": arr({"type": "string"}, description="Node ids (lanes) that retrieved this canonical source."),
        "ancestry": obj({
            "author_group": {"type": ["string", "null"]}, "publisher": {"type": ["string", "null"]},
            "data_origin": {"type": ["string", "null"], "description": "Dataset or primary study the source's evidence comes from"},
            "derived_from": arr({"type": "string"}, description="canonical_ids this source cites as its evidence for the relevant finding"),
        }, ["author_group", "publisher", "data_origin", "derived_from"]),
        "quality": enum("primary", "peer_reviewed", "official_doc", "institutional", "secondary", "unverified_commentary"),
        "flow_label": c("flow_label"),
    }, ["source_id", "kind", "title", "identifier", "retrieved_at", "content_digest", "existence_check", "source_family", "canonical_id", "retrieved_by", "ancestry", "quality", "flow_label"]),
}

# ---------------------------------------------------------------- claim
S["claim"] = {
    "title": "Claim (atomic, with support, reproduction level and dependencies)",
    "description": "Docs: 01-master-architecture.md §7. support_status comes from checker verdicts; reproduction_level is computed by the controller from records only.",
    **obj({
        "claim_id": c("id"),
        "run_id": c("id"),
        "revision": {"type": "integer", "minimum": 1},
        "text": {"type": "string", "minLength": 1},
        "claim_type": enum("observation", "computation", "inference", "assumption", "forecast", "recommendation", "abstention"),
        "claimed_scope": c("scope"),
        "evidence_scope": c("scope"),
        "support_status": c("support_status"),
        "reproduction_level": c("reproduction_level"),
        "evidence": arr(obj({"locator": c("locator"), "relation": enum("supports", "contradicts", "qualifies", "context")}, ["locator", "relation"])),
        "depends_on": arr(obj({
            "kind": enum("source", "artifact", "package", "scorer", "policy", "grant", "claim", "model", "human_instruction"),
            "ref": {"type": "string"},
            "digest": c("digest"),
        }, ["kind", "ref", "digest"]), description="Declared read-set. Completeness holds only for brokered inputs."),
        "verdict_ids": arr(c("id")),
        "objection_ids": arr(c("id")),
        "status": enum("current", "stale", "narrowed", "unresolved", "withdrawn"),
        "supersedes": {"type": ["string", "null"]},
        "date_sensitive": {"type": "boolean"},
    }, ["claim_id", "run_id", "revision", "text", "claim_type", "claimed_scope", "evidence_scope", "support_status", "reproduction_level", "evidence", "depends_on", "verdict_ids", "objection_ids", "status", "date_sensitive"]),
}

# ---------------------------------------------------------------- review / verdict
S["review"] = {
    "title": "Review verdict with independence profile",
    **obj({
        "review_id": c("id"),
        "subject_ids": arr({"type": "string"}, minItems=1),
        "subject_digests": arr(c("digest"), minItems=1),
        "audit_kind": enum("source_existence", "locator_match", "entailment", "numeric_recompute", "experiment_integrity", "result_to_claim", "report_to_evidence", "citation", "kill_argument", "scope_drift", "coherence"),
        "verdict": c("verdict"),
        "per_claim": arr(obj({"claim_id": {"type": "string"}, "support_status": c("support_status"), "reason": {"type": "string"}}, ["claim_id", "support_status", "reason"])),
        "deterministic": {"type": "boolean"},
        "independence": obj({
            "executor": c("model_identity"),
            "reviewer": {"anyOf": [c("model_identity"), {"type": "null"}]},
            "fresh_context": {"type": "boolean"},
            "saw_executor_conclusions": {"type": "boolean"},
            "independent_retrieval": {"type": "boolean"},
            "read_primary_artifacts": {"type": "boolean"},
            "recomputed": {"type": "boolean"},
            "shared_source_families": arr({"type": "string"}),
            "shared_prompt_template_digest": {"anyOf": [c("digest"), {"type": "null"}]},
            "measured_catch_rate": {"type": ["number", "null"], "minimum": 0, "maximum": 1, "description": "From withheld-fact fixtures; null means 'independent' may not be claimed."},
        }, ["executor", "reviewer", "fresh_context", "saw_executor_conclusions", "independent_retrieval", "read_primary_artifacts", "recomputed", "shared_source_families", "measured_catch_rate"]),
        "attempt_id": {"type": ["string", "null"]},
        "created_at": c("timestamp"),
    }, ["review_id", "subject_ids", "subject_digests", "audit_kind", "verdict", "deterministic", "independence", "created_at"]),
}

S["objection"] = {
    "title": "Objection",
    **obj({
        "objection_id": c("id"),
        "claim_ids": arr({"type": "string"}, minItems=1),
        "raised_by": {"type": "string"},
        "kind": enum("counterexample", "missing_evidence", "scope_inflation", "method", "citation", "arithmetic", "omission", "other"),
        "statement": {"type": "string"},
        "evidence": arr(c("locator")),
        "status": enum("open", "resolved_narrowed", "resolved_rejected_with_evidence", "accepted_withdrawn", "unresolved_disclosed"),
        "resolution_note": {"type": ["string", "null"]},
    }, ["objection_id", "claim_ids", "raised_by", "kind", "statement", "status"]),
}

S["change-request"] = {
    "title": "Change request (human or source change)",
    **obj({
        "change_id": c("id"),
        "run_id": c("id"),
        "origin": enum("human", "source_revision", "package_revision", "policy_revision", "grant_revocation", "scorer_revision"),
        "severity": enum("S0", "S1", "S2", "S3", "S4"),
        "severity_basis": enum("structural_diff", "human_declared"),
        "description": {"type": "string"},
        "changed_refs": arr(obj({"kind": {"type": "string"}, "ref": {"type": "string"}, "old_digest": {"anyOf": [c("digest"), {"type": "null"}]}, "new_digest": {"anyOf": [c("digest"), {"type": "null"}]}}, ["kind", "ref", "old_digest", "new_digest"])),
        "impact": obj({"stale_claim_ids": arr({"type": "string"}), "reopened_task_ids": arr({"type": "string"}), "estimated_rework_usd": c("money_usd")}, ["stale_claim_ids", "reopened_task_ids", "estimated_rework_usd"]),
        "approval_id": {"type": ["string", "null"]},
        "status": enum("received", "impact_computed", "awaiting_approval", "applied", "rejected"),
    }, ["change_id", "run_id", "origin", "severity", "severity_basis", "description", "changed_refs", "status"]),
}

S["approval"] = {
    "title": "One-use approval bound to an exact action",
    **obj({
        "approval_id": c("id"),
        "approver": {"type": "string", "pattern": "^human:"},
        "action": {"type": "string"},
        "subject_id": {"type": "string"},
        "input_digest": c("digest"),
        "destination": {"type": ["string", "null"]},
        "max_cost_usd": c("money_usd"),
        "policy_revision": {"type": "integer", "minimum": 0},
        "granted_at": c("timestamp"),
        "expires_at": c("timestamp"),
        "consumed_by_event": {"type": ["integer", "null"]},
    }, ["approval_id", "approver", "action", "subject_id", "input_digest", "max_cost_usd", "policy_revision", "granted_at", "expires_at"]),
}

# ---------------------------------------------------------------- lockfile, run bundle
S["lockfile"] = {
    "title": "Catalogue lock (frozen per run)",
    **obj({
        "schema_version": {"const": "0.1"},
        "generated_at": c("timestamp"),
        "packages": arr(c("package_ref"), minItems=1),
        "python_lock_digest": c("digest"),
        "policy_digest": c("digest"),
    }, ["schema_version", "generated_at", "packages", "python_lock_digest", "policy_digest"]),
}

S["run-bundle"] = {
    "title": "Run bundle manifest (bundle.json)",
    "description": "Docs: 13-data-model-and-api.md §6. Also emitted as ro-crate-metadata.json (RO-Crate 1.2) and an in-toto Statement over this file.",
    **obj({
        "schema_version": {"const": "0.1"},
        "run_id": c("id"),
        "mode": enum("simulation", "replay", "fresh_live"),
        "workflow": c("package_ref"),
        "lock_digest": c("digest"),
        "started_at": c("timestamp"),
        "ended_at": c("timestamp"),
        "final_state": enum("COMPLETED", "PARTIAL", "FAILED", "CANCELLED"),
        "files": arr(obj({"path": {"type": "string"}, "digest": c("digest"), "export": enum("included", "redacted", "private_reference")}, ["path", "digest", "export"]), minItems=1),
        "event_log_head": c("digest"),
        "checkpoint_signature": {"type": ["string", "null"], "description": "Detached signature over event_log_head; meaning limited by key custody."},
        "spend": obj({"settled_usd": c("money_usd"), "held_usd": c("money_usd"), "unresolvable_charged_usd": c("money_usd")}, ["settled_usd", "held_usd", "unresolvable_charged_usd"]),
        "claims_by_level": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
        "open_objections": {"type": "integer", "minimum": 0},
        "not_checked": arr({"type": "string"}),
        "incomplete_tasks": arr({"type": "string"}),
    }, ["schema_version", "run_id", "mode", "workflow", "lock_digest", "started_at", "final_state", "files", "event_log_head", "spend", "claims_by_level", "open_objections", "not_checked", "incomplete_tasks"]),
}

# ---------------------------------------------------------------- evaluation
S["eval-suite"] = {
    "title": "Evaluation suite (frozen task pack)",
    **obj({
        "suite_id": {"type": "string"},
        "version": c("semver"),
        "frozen_digest": c("digest"),
        "preregistration_digest": c("digest"),
        "split": obj({"development": {"type": "string"}, "holdout": {"type": "string"}, "grouping_key": {"type": "string", "description": "e.g. source_family; splits are by group"}}, ["development", "holdout", "grouping_key"]),
        "task_count": obj({"development": {"type": "integer", "minimum": 0}, "holdout": {"type": "integer", "minimum": 1}}, ["development", "holdout"]),
        "scorer": obj({"kind": enum("deterministic", "rubric_human", "model_judge"), "package": c("package_ref"), "answer_key_custodian": {"type": "string"}}, ["kind", "package", "answer_key_custodian"]),
        "primary_endpoint": {"type": "string"},
        "secondary_endpoints": arr({"type": "string"}),
        "arms": arr(obj({"arm_id": {"type": "string"}, "workflow": c("package_ref"), "description": {"type": "string"}}, ["arm_id", "workflow", "description"]), minItems=2),
        "budget_per_task": obj({"max_cost_usd": c("money_usd"), "max_wall_seconds": {"type": "integer"}}, ["max_cost_usd", "max_wall_seconds"]),
        "repeats": {"type": "integer", "minimum": 1},
        "decision_rule": {"type": "string"},
        "inspect_export": {"type": ["string", "null"]},
    }, ["suite_id", "version", "frozen_digest", "preregistration_digest", "split", "task_count", "scorer", "primary_endpoint", "arms", "budget_per_task", "repeats", "decision_rule"]),
}

S["eval-result"] = {
    "title": "Evaluation result (per arm, per task, per repeat; never aggregated-only)",
    **obj({
        "suite": obj({"suite_id": {"type": "string"}, "version": c("semver"), "frozen_digest": c("digest")}, ["suite_id", "version", "frozen_digest"]),
        "assurance": enum("contributor_reported", "locally_reproduced", "independently_reproduced"),
        "rows": arr(obj({
            "task_id": {"type": "string"},
            "group": {"type": "string"},
            "arm_id": {"type": "string"},
            "repeat": {"type": "integer", "minimum": 0},
            "outcome": enum("success", "failure", "abstain_justified", "abstain_unjustified", "over_budget", "aborted", "infra_outage"),
            "score": {"type": ["number", "null"]},
            "cost_usd": c("money_usd"),
            "wall_seconds": {"type": "number", "minimum": 0},
            "human_minutes": {"type": "number", "minimum": 0},
            "bundle_digest": c("digest"),
        }, ["task_id", "group", "arm_id", "repeat", "outcome", "cost_usd", "wall_seconds", "bundle_digest"]), minItems=1),
        "analysis": obj({"method": {"type": "string"}, "estimate": {"type": "number"}, "ci95": arr({"type": "number"}, minItems=2, maxItems=2), "decision": enum("advance", "inconclusive_keep_simpler", "reject")}, ["method", "estimate", "ci95", "decision"]),
    }, ["suite", "assurance", "rows"]),
}

# ---------------------------------------------------------------- ideation + experiments
S["candidate"] = {
    "title": "Ideation candidate",
    **obj({
        "candidate_id": c("id"),
        "lens": {"type": "string"},
        "problem": {"type": "string"},
        "hypothesis": {"type": "string"},
        "mechanism": {"type": "string"},
        "mechanism_cluster": {"type": ["string", "null"]},
        "closest_prior_work": arr(c("locator")),
        "difference_from_prior": {"type": "string"},
        "decisive_observation": {"type": "string"},
        "minimum_test": {"type": "string"},
        "estimated_cost_usd": obj({"low": c("money_usd"), "high": c("money_usd")}, ["low", "high"]),
        "novelty_status": enum("unchecked", "unresolved", "overlap_found", "no_overlap_found_within_search"),
        "status": enum("proposed", "merged", "excluded_infeasible", "finalist", "pilot_top", "pilot_random", "piloted", "reproduced"),
        "lineage": arr({"type": "string"}),
    }, ["candidate_id", "lens", "problem", "hypothesis", "mechanism", "decisive_observation", "minimum_test", "novelty_status", "status", "lineage"]),
}

S["experiment"] = {
    "title": "Experiment contract (sealed before execution)",
    **obj({
        "experiment_id": c("id"),
        "hypothesis": {"type": "string"},
        "independent_variable": {"type": "string"},
        "dependent_variable": {"type": "string"},
        "baseline": {"type": "string"},
        "inputs": arr(obj({"ref": {"type": "string"}, "digest": c("digest")}, ["ref", "digest"]), minItems=1),
        "metric_definitions": {"type": "string"},
        "tolerance": obj({"absolute": {"type": ["number", "null"]}, "relative": {"type": ["number", "null"]}}, ["absolute", "relative"]),
        "repeats": {"type": "integer", "minimum": 1},
        "seeds": arr({"type": "integer"}),
        "stopping_rule": {"type": "string"},
        "exclusion_rule": {"type": "string"},
        "success_criterion": {"type": "string"},
        "failure_criterion": {"type": "string"},
        "environment": {"type": "string", "description": "lockfile digest + container/image digest"},
        "budget": obj({"max_cost_usd": c("money_usd"), "max_cpu_seconds": {"type": "integer"}, "max_memory_mb": {"type": "integer"}}, ["max_cost_usd", "max_cpu_seconds", "max_memory_mb"]),
        "sealed_digest": c("digest"),
        "approval_id": {"type": ["string", "null"]},
    }, ["experiment_id", "hypothesis", "independent_variable", "dependent_variable", "baseline", "inputs", "metric_definitions", "tolerance", "repeats", "stopping_rule", "exclusion_rule", "success_criterion", "failure_criterion", "environment", "budget", "sealed_digest"]),
}

for name, body in S.items():
    doc = {"$schema": D, "$id": BASE + name + ".schema.json"}
    doc.update(body)
    (OUT / f"{name}.schema.json").write_text(json.dumps(doc, indent=2) + "\n")
print(len(S), "schemas written to", OUT)
