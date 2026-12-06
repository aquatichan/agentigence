# Architecture review before H04 (same model family; NOT the cross-family gate)

Reviewer: a fresh-context Claude agent. It had no access to the authors' reasoning, and it followed the substance of Prompts A and B in `spec/docs/00-decision/cross-family-review-packet.md`. It checked three external facts in source:

- The Anthropic SDK defaults to 2 retries: https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/_constants.py
- The OpenAI client sends no idempotency header: https://raw.githubusercontent.com/openai/openai-python/main/src/openai/_client.py
- Inspect's agent bridge routes model calls through Inspect's own provider: https://inspect.aisi.org.uk/agent-bridge.html

## Grades

| Decision | Grade |
|---|---|
| Single investigator default | SOUND (but the dossier's four default parallel lanes contradict ADR-006 before E8 has run) |
| claim-support-brief before dossier | SERIOUS: sound as a test bed, wrong as a gate (H11 → H13) |
| Embedded SQLite, not Temporal | SOUND |
| Scope as metadata | ADDRESSABLE: the scope fields are free strings, so the "deterministic" drift gate needs an LLM relation |
| 7 launch roles | SOUND |
| R0–R5 computed by controller | ADDRESSABLE: for sourced claims R2/R3 only mean byte stability, and readers will misread them |
| No "independent" label without catch rate | SOUND |
| Ideation 10 + 2 pilots | SOUND |
| Per-task worker processes | ADDRESSABLE |
| Effect broker | SERIOUS: right principle, but identity and retry cannot be implemented as written (D1, D2) |
| Flow labels with taint in v0.1 | SERIOUS (sequencing): matters only once search exists |
| in-toto + RO-Crate in v0.1 | ADDRESSABLE: can wait |
| 32-cell fault matrix | ADDRESSABLE: about 12 cells carry information |
| Inspect export | ADDRESSABLE: the bridge bypasses the broker, so an exported arm is not the system under test |

## Strongest case against D (summary)

A user picks a research tool for what it retrieves. D spends H04–H11 on accounting and audit machinery while retrieval is never specified. The first research product is also gated on an evaluation whose decision rule the spec's own power table says cannot be met.

## Verdict

Nothing FATAL blocks H04. Patch D1, D3, D4 and D5 first, because they sit inside H04's scope. They are now ADRs 015–018. The recommended re-ordering is ADR-019.

The full defect list (D1–D9) is folded into `../ASSESSMENT.md` §3.
