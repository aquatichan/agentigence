# Council record

All raw documents are kept unedited in [record/](record/). The originals' own text is not modified anywhere in this repository. Corrections to council memos are recorded in [../17-bibliography-evidence-ledger.md](../17-bibliography-evidence-ledger.md) (for example, seat 05's CaMeL figure).

## Seats and independence

| Seat | Lens | Written by | Blind to peers? | File |
|---|---|---|---|---|
| 01 | Multi-agent systems | prior run | per its own statement | [seat-01](record/council/seat-01.md) |
| 02 | Autonomous scientific research | prior run | per its own statement | [seat-02](record/council/seat-02.md) |
| 03 | Distributed systems | prior run | per its own statement | [seat-03](record/council/seat-03.md) |
| 04 | AI evaluation | prior run | per its own statement | [seat-04](record/council/seat-04.md) |
| 05 | Safety and security | prior run | per its own statement | [seat-05](record/council/seat-05.md) |
| 06 | Open-source ecosystem | prior run | per its own statement | [seat-06](record/council/seat-06.md) |
| 07 | Developer tooling | prior run | per its own statement | [seat-07](record/council/seat-07.md) |
| 08 | HCI | prior run | per its own statement | [seat-08](record/council/seat-08.md) |
| 09 | Computational creativity | prior run | per its own statement | [seat-09](record/council/seat-09.md) |
| 10 | Methodology and reproducibility | this session, fresh agent | yes (no read access to council/) | [seat-10](record/council/seat-10.md) |
| 11 | Product strategy | this session, fresh agent | yes | [seat-11](record/council/seat-11.md) |
| 12 | Adversarial technical review | this session, fresh agent | yes | [seat-12](record/council/seat-12.md) |

All seats are the same model family as the executor. "Blind" means no access to peer memos. It does not mean independence of priors.

## Where the seats started

- **Toward one strong worker plus checks:** 01, 03, 04, 10, 11, 12. All of them say added agents must earn their cost at equal budget.
- **Toward portability tests first:** 06, 07, 03.
- **Toward user decision quality:** 02, 08, 11.
- **Ideation small, with reserved pilots:** 09.
- **Information-flow and offline audit first:** 05.
- **Rejected 55 roles as a design commitment:** every seat that addressed it (01, 06, 10, 11, 12).

## Deliberation

| Step | Files | Outcome |
|---|---|---|
| Critique round | [G1](record/deliberation/critique-G1.md) (01/04/10), [G2](record/deliberation/critique-G2.md) (03/07/05), [G3](record/deliberation/critique-G3.md) (06/11/08), [G4](record/deliberation/critique-G4.md) (02/09/12) | No proposal acceptable as written. G1 and G4 ranked C narrowed > B embedded > A. G2 ranked B > A > C. G3 proposed a fourth option (a claim-ledger checker). |
| Defences | [A](record/deliberation/defense-A.md), [B](record/deliberation/defense-B.md), [C](record/deliberation/defense-C.md) | Each proponent conceded its distinctive bet (catalogue; Temporal first; selector) and adopted the others' surviving parts |
| Adjudication | [adjudication](record/deliberation/adjudication.md) | Configuration D. Disagreements preserved. Novelty classification. PROVISIONAL. |

## Answers to the mission's premise questions (council consensus unless marked)

| Question | Answer |
|---|---|
| Is 55 roles optimal? | No evidence supports any fixed number. Untestable at feasible N. 7 launch roles. |
| Permanent roles, dynamic capabilities or hybrid? | Hybrid. Audit functions are frozen, versioned instruments. Producers are capabilities behind typed contracts. |
| Nine engines? | Fourteen in fact. All kept as documented packages; research and ideation are workflows, the rest merged into services or deferred (docs/engines/, ADR-014 after external review). |
| Scopes as execution layers? | No, metadata (ADR-003). |
| Collaboration without contamination? | Sealed lanes on disjoint source families, separate caches, release at join, shared-source agreement not counted as corroboration. |
| Is the creativity system worthwhile? | Unproven. 10 candidates with 2 reserved pilots as the starting default; 200 stays the configurable maximum; larger defaults by paired test. |
| Synthesizer central or decentralized? | Central controller with joins. Cross-team collaboration deferred. |
| Registry, marketplace or protocol? | Formats first (protocol-lite), git index, no marketplace. Dissent: seat 06 wants outside authors to gate release. |
| Inheritance without hidden defects? | Variants never inherit results; parent and child re-run together on a holdout the child author never saw. |
| Evaluating across providers? | Model as blocking factor, dated snapshots, one batch window, paired by task. |
| Strongest way to establish correctness? | Deterministic checks, pre-registered contracts, re-execution within tolerance, outside reproduction (R-levels). LLM review finds omissions but is not evidence of correctness. |
| What stays privileged? | Controller, broker, ledger, grants, flow labels, sealing, approvals, gate evaluation, R-levels, invalidation (docs/01 §3). |
| What is differentiated? | No mechanism. Possibly the combination and a measurement (decision §9). |
| Unnecessary complexity? | For the first release: most engines, scope passes, custom Arena, hosted products, Temporal, adaptive selector. These are deferred, not deleted (ADR-014). |
| What would experienced researchers build? | One orchestrator, deterministic verifiers, a typed claim store, a frozen task suite with a single-agent baseline from week 1 (seat 12; matches D). |

## After the council: external review

On 2026-12-05 the project owner pasted an external review (another model family; not run through ARIS). It accepted architecture D's engineering decisions and objected to product scope, removed capabilities, incomplete ARIS stages and the delivered file layout. Changes made in response: ADR-013, ADR-014, the deep-research workflow (07 §2a, H13), engine package specs (docs/engines/), and a cross-family review packet ([cross-family-review-packet.md](cross-family-review-packet.md)). The review is a single outside opinion, not an executed `research-review`; its scores are its own judgments.
