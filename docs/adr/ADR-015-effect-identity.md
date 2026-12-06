# ADR-015 Effect identity includes the task and a call sequence

- Context: docs/01 §6.1 defines `effect_id = sha256(run_id, node_id, occurrence, input_revision)` but never defines `occurrence`. A node that fans out (for example `locate_passages`, one task per claim) gives every task the same id for its first call. The result is either a violation of the `attempts_effect` unique index or the spec's own "same id, different digest" error.
- Decision: `effect_id = sha256(canonical_json([run_id, task_id, input_revision, call_seq]))`. `call_seq` is the 0-based index of the effect within one execution of the task at that input revision. When a task re-executes after recovery, its calls get the same ids in the same order. If a re-executed call's `request_digest` differs from a recorded one with the same id, the broker refuses it (`effect.refused`, reason `request_changed_on_replay`) and the task goes to REVIEW_REQUIRED. It does not raise a crash.
- Alternatives: (a) Put `obligation_id` in place of `task_id`. Rejected: deterministic tasks have no obligation. (b) Include the lease token. Rejected: a new lease would mint new ids and defeat dedup across a crash.
- Consequences: The attempt schema's `effect_id` description changes (wording only; the type is unchanged). Stochastic workers that build different prompts on replay surface as REVIEW_REQUIRED instead of silently paying twice.
- Evidence: the fan-out in docs/07 §1; the `UNIQUE(run_id, node_id, obligation_id)` constraint in docs/13 §1; independent review D1.
- Status: Proposed. It changes the meaning of an interface field, so per docs/02 it is reported to the owner. Adopted in H05 unless the owner objects.
- Review trigger: any provider offers server-side idempotency keys, in which case `effect_id` becomes the key we send.
