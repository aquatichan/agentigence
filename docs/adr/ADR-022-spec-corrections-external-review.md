# ADR-022 Spec corrections found by the external review

- Context: B and C pointed to contradictions inside the spec. Each one was checked against the text (`docs/reviews/2026-12-06-cross-family-triage.md`, "What I checked").
- Decision (applied to `spec/` in the same commit):
  1. **Change severity.** docs/01 §8 said "S4 if any grant or policy edge changed". docs/07 §6 says a changed acceptance policy is S3. The rule now: a change to a grant, destination or permission is S4. A change to an acceptance policy or budget is S3. When one change request touches both, the higher severity wins.
  2. **Power table.** docs/11 §2 listed a 30-point gain at 25% discordance. A paired gain cannot exceed discordance, so that cell is marked impossible. The text now says that 20 tasks at 25% discordance cannot detect any possible gain. The other cells were recomputed with the same normal approximation, and all match.
  3. **4xx.** docs/01 §6 put "4xx validation" among pre-send failures. That now defers to ADR-016 §3: a 4xx is a response, it settles, and the task fails.
- Not changed here, because each needs a design decision and is gated instead:
  - The computational R2 rule versus docs/01 §7 (G3, v0.3).
  - E1, E3, E5 and E8 statistics (G4).
- Status: Accepted. These are corrections of internal contradictions, with no change of intent.
