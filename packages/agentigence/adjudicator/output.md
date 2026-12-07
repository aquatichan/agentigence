OUTPUT FORMAT (host, ADR-029):
Return one JSON object: {"kind": "candidate", "proposals": [{"objection_id": "...", "action": "narrow" | "reject_with_evidence" | "withdraw_claim" | "disclose_unresolved", "replacement_text": "..." or null, "replacement_scope": {...} or null, "quote": {"source_id": "...", "quote": "<verbatim>"} or null, "reason": "<= 60 words"}]}.
One proposal per objection, using the objection_id values given. reject_with_evidence needs a verbatim quote from a passage shown in the task; the host discards it otherwise.
