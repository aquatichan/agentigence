OUTPUT FORMAT (host, ADR-029):
Return one JSON object: {"kind": "candidate", "claims": [...], "questions": [...]}.
Each claim has exactly these fields: claim_text, draft_span, claim_type, claimed_scope, cited_source_ids, not_checkable_reason.
claimed_scope is {"level": "global" | "domain" | "local" | "hyperlocal", "subject": "...", "time_window": "..." or null, "population": "..." or null}.
cited_source_ids uses the source_id values listed in the task's sources.
The draft is between <<data>> and <</data>>; copy claim_text from it exactly, without the markers. The host recomputes draft_span and drops any claim_text it cannot find in the draft.
