# ADR-019 Product-first order: a retrieval handoff, and dossier-lite before evaluation

- Context: In the spec's plan, H13 (the first research product) depends on H11 (evaluation experiments, including a one-shot holdout). No handoff builds retrieval: there are no search or scholarly adapters and no pinned text extraction. The owner's brief asks for "a genuinely useful deep-research product early" and calls claim verification "an infrastructure milestone". ADR-013 already says to cut infrastructure before cutting H13. This ADR applies that rule in advance instead of after a slip.
- Decision (requires owner approval):
  1. Add **H07b Retrieval**. Scholarly APIs (OpenAlex, Crossref, arXiv) and one web-search adapter, all through the broker under `public_search` and `read_source` grants. Text extraction is pinned and versioned, and its package digest is a declared dependency of every locator. Canonical source identity (DOI, arXiv id, normalized URL) feeds T-DR-7.
  2. **H05-slim**: keep reservation, DISPATCHED-before-send, UNCERTAIN/UNRESOLVABLE, `max_retries=0` and the provider-destination check. Run the fault matrix on K1–K6 × {R-b, R-d}. Move taint propagation and T-FLOW-2/3 to the full H13.
  3. **H06**: R0–R2 only. R3–R5 come with v0.3 computational claims.
  4. **H10-slim**: renderer, `bundle.json` and `ih bundle verify`. in-toto and RO-Crate move to v0.2.
  5. **H13-lite** depends on H08 + H07b + H10-slim, not H11. Lanes: literature and negative evidence, plus an optional single-investigator arm for the E8 pilot. Then dedup, evidence map, gap map, and the existing check-and-render back half.
  6. Then H03 (dev split first) and H11 (E2 in CI, E1 dev pilot). The holdout runs only after the owner picks a reachable decision rule. Then H09 and the full H13 (all lanes, taint, T-DR-3/6/7/8), then H12. H03b moves after H05 and stays optional.
- What does not change: invariants I1–I14, the launch roles, the role and engine library, the formats, the gates, and every acceptance test (some move to a later milestone; none is dropped).
- Alternatives: (a) The spec's order. Its risk: months of infrastructure before anything a researcher would use, and an E1 gate the power table says cannot be passed. (b) Dossier first on a thinner runtime, with no claim-support-brief. Rejected: seeded claims are still the cheapest way to debug the shared back half.
- Consequences: The first research product moves from about week 20+ (realistic reading of the spec's plan) to about week 10–12 (estimate, not data). Evaluation evidence for the checker arrives later. Public claims about the checker wait for M4.
- Evidence: ASSESSMENT.md D8 and D9; independent review §A and §E; ADR-013's cut order.
- Status: **Accepted by the owner on 2026-12-06** (decision card: "Reorder + start H04 now"; the cross-family review runs in parallel, and a FATAL finding pauses work).
- Review trigger: if M2 slips past week 8, cut H10-slim to a plain markdown brief before touching H07b.
