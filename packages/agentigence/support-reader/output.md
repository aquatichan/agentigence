OUTPUT FORMAT (host, ADR-029):
Return one JSON object: {"kind": "candidate", "support_status": "supported" | "partially_supported" | "contradicted" | "unsupported", "scope_relation": "same" | "evidence_narrower" | "evidence_wider" | "different", "reason": "<= 60 words, quoting at most 15 words", "decisive_locator": {"source_id": ..., "start": ..., "end": ...} or null}.
Copy decisive_locator from the passage you relied on. Return {"kind": "abstain", "reason": "..."} only if no passage can be read.
