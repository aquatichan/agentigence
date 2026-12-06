# Implementation plan and coding-agent handoffs

Each handoff is executable without the conversation history: it names its own context files. Order and parallelism:

```mermaid
flowchart LR
  H01 --> H02
  H01 --> H03
  H02 --> H03b
  H02 --> H04
  H04 --> H05
  H04 --> H06
  H05 --> H07
  H06 --> H08
  H07 --> H08
  H08 --> H09
  H08 --> H10
  H03 --> H11
  H09 --> H11
  H10 --> H11
  H11 --> H13
  H11 --> H12
```

Sequential spine: H01 → H02 → H04 → H05/H06 → H07 → H08 → H09/H10 → H11 → H13 (and H12 in parallel). Parallel: H03 with H02/H04; H03b (optional spike) with H04; H05 with H06; H09 with H10.

Indicative calendar for one part-time developer (judgment, not an estimate from data): weeks 1–2 H01–H03; weeks 3–4 H04–H06; week 5 H07–H08; weeks 6–8 H09–H11; weeks 9–14 H13 (first research product) in parallel with H12. If behind schedule, cut flow labels beyond the broker check first (adjudication §3).

| ID | Title | Depends on | Can run in parallel with |
|---|---|---|---|
| [H01](../handoffs/H01.md) | Repository skeleton, typed models, offline CI | — | — |
| [H02](../handoffs/H02.md) | Event store and run database | H01 | H03 |
| [H03](../handoffs/H03.md) | Seeded task pack v0.1 and Inspect export | H01 | H02, H03b |
| [H03b](../handoffs/H03b.md) | LangGraph comparison spike (optional, time-boxed 2 days) | H02 | H04 |
| [H04](../handoffs/H04.md) | Controller: compile, state machines, leases, scheduler | H02 | H03, H03b |
| [H05](../handoffs/H05.md) | Broker, effect ledger, grants, flow labels, mock receivers | H04 | H06 |
| [H06](../handoffs/H06.md) | Claim ledger, deterministic checkers, R-levels, gate engine | H04 | H05 |
| [H07](../handoffs/H07.md) | Provider adapters and routing | H05 | H08 (prompt authoring only) |
| [H08](../handoffs/H08.md) | Launch role packages and claim-support-brief end to end | H06, H07 | — |
| [H09](../handoffs/H09.md) | Dependency index, change & invalidation, correction CLI | H08 | H10 |
| [H10](../handoffs/H10.md) | Renderer, exporter and offline bundle verification | H08 | H09 |
| [H11](../handoffs/H11.md) | Evaluation runner and first experiments (E1 dev, E2, E3) | H03, H09, H10 | — |
| [H13](../handoffs/H13.md) | Deep-research dossier workflow (v0.2, first research product) | H11 | H12 |
| [H12](../handoffs/H12.md) | Outside-author swap kit (v0.2) | H11 | — |

Phase mapping to the originals: V4 Phases 0–2 → H01–H05; V4 Phase 3–4 → H06, H08; V4 Phase 5 (experiment bridge) → v0.3 computational-claim-check; V4 Phase 6 (coordination, human changes) → H09; V4 Phase 7 (engines) → deferred per docs/05; V4 Phase 8 (benchmark) → moved forward to H03 and H11. Vision Phases 0–3 → H01–H12; Vision Phases 4–7 → entry criteria in the decision report §7.
