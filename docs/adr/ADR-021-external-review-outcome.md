# ADR-021 Keep configuration D; gate handoffs on the external review's required fixes

- Context: The owner ran the cross-family review packet in a non-Anthropic model (three chats, 2026-12-06; files in `spec/docs/00-decision/record/external-review/`). A argued for rejecting D in favour of a bounded adaptive runtime. B defended D's decisions and listed ten places a coding agent would have to guess. C adjudicated: keep D's broker, claim ledger and SQLite runner, use the brief as an infrastructure milestone, test the research workflow separately, and fix five areas before building the components they affect. No point was graded FATAL.
- Decision:
  1. D stays the foundation. The decision report's status moves from PROVISIONAL to "accepted, cross-family reviewed (external chats, single model family outside Anthropic)".
  2. C's five required changes become specification gates, G1–G5 in `docs/reviews/2026-12-06-cross-family-triage.md`. A handoff does not start coding until its gates are written down as an ADR or a spec section, with tests named:
     - G1 recovery and commit → H05
     - G2 completion, export and invalidation → H06, H07b, H09 and H10-slim
     - G3 assurance predicates → H06, H08 and H10-slim
     - G4 benchmark repair → before the H03 split freezes and before H11
     - G5 first runnable milestones → H08 and H13-lite
  3. Each milestone states which claims it licenses (ROADMAP). The brief (M2) licenses infrastructure conformance only. A product-effectiveness claim needs M3 and its pilot. A portability claim needs M6.
  4. A's adaptive-runtime idea becomes an experiment. Dossier-lite gets one controller-owned follow-up slot: a compiled node whose single obligation (a typed search or check, preset budget) is proposed at run time and approved by a human. The E8 pilot compares frozen and follow-up arms at equal spend. If the slot shows no value on the pilot, it is removed. A general replanner is considered only if it clearly helps.
  5. The novelty addendum records the prior work the review found. ADR-012 stands.
- Alternatives: (a) Adopt A's runtime now. Rejected, as C ruled: there is no comparative evidence for it, and it would discard working, tested H01–H04. (b) Treat the review as advisory and proceed unchanged. Rejected: B and C found real spec contradictions, now fixed in ADR-022.
- Consequences: H05 starts with an effect-recovery ADR (G1) before broker code. Owner input is needed for G4 (the E1 rule) and on whether outside-author portability gates the first release.
- Status: Accepted 2026-12-06. This follows C's ruling, which the coordinator relayed with the owner's upload. The owner can object.
