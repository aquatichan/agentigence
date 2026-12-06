# Critic brief (shared by all four critic groups)

You are part of the adversarial deliberation round of an independent architecture council for the "Agentigence + Intelligence Harness" project. Independent initial positions are complete; you may now read everything below.

Inputs (all under /home/claude/work/):
- VISION.md, V4.md — the original specifications.
- council/seat-01.md … seat-12.md — independent initial memos (seat names are in their titles).
- council/proposal-A.md (original-inspired: versioned specialist library + evidence-gated engines; author seat 01), proposal-B.md (research-grounded: durable workflows on Temporal + effect broker; author unsigned, closest to seat 03), proposal-C.md (radical: demand-driven evidence blackboard with typed obligations; author seat 06).
- evidence.md — evidence ledger from the prior run.
- novelty_report.md — ARIS novelty-check run today: claim-level selective invalidation is published prior art (Assay arXiv 2609.36170; Contract-Centered runtime 2608.27086; Doyle 1979 TMS; Bazel Skyframe); verdict PROCEED WITH CAUTION as engineering, no novelty claim.
- verify/papers.md and verify/engineering.md — citation and documentation crosscheck run today. Note corrections: CaMeL is 77% not 67%; Kim et al. journal title differs; OpenAI SDK sends no idempotency key; LangGraph SqliteSaver is "for development"; LangGraph replay re-runs downstream nodes; uv sync is exact; A2A card path /.well-known/agent-card.json; MCP Registry is preview/metadata-only; Inspect `agent_bridge` is in-process (use sandbox_agent_bridge).

Context that constrains feasibility: the builder is effectively one student developer working with AI coding agents, no funding, local-first Python; a credible first public artifact should be possible in roughly 8–12 weeks of part-time work.

Your job: criticise all three proposals from your group's lenses (each lens must speak separately; do not blend them into one voice). For each proposal give: the 3–6 most important criticisms, each with severity (FATAL / SERIOUS / MINOR), the evidence or § it rests on, and what change would fix it. Then: (a) where your lenses disagree with each other or with other seats, stated plainly; (b) ideas from different proposals that should be combined; (c) your group's ranked preference with one-paragraph justification, or a fourth option if none is acceptable; (d) questions that evidence cannot yet settle and their practical consequence.

Rules: cite only sources already in the inputs or that you open yourself with WebFetch (give URL). Never invent numbers. Do not soften: you are not here to agree with any proposal. No implementation has been run; do not imply otherwise. Plain prose, minimal bold, no "it's not X, it's Y" phrasing. Length 1,000–1,600 words. Write your file, then reply with a 6-line summary.
