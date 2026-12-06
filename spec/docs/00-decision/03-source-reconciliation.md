# Source reconciliation and requirement traceability

Inputs reconciled: `AGENTIGENCE_ECOSYSTEM_VISION.md` (Vision, v1.0), `INTELLIGENCE_HARNESS_V4_IMPLEMENTATION_SPEC.md` (V4), and the prior run's artifacts. **Limitation:** the Project's earlier conversation history was not available in this session. Only the uploaded files were read, so decisions made only in conversation are not reflected unless an uploaded file records them.

Dispositions: **Preserved** (as written), **Modified**, **Merged**, **Rejected**, **Deferred**. No new decision here is attributed to the originals. "New" marks additions from the council.

## 1. Contradictions found

| # | Contradiction | Resolution |
|---|---|---|
| C1 | V4 §0.1 first milestone is a full multi-worker research run; Vision §19 first release is a package loader proving portability | Neither alone. v0.1 = one checkable workflow plus the formats; portability claimed only after T-SWAP-1 (ADR-001) |
| C2 | V4 header "9 specialized engines" vs 14 named in §6.1–6.10 | All 14 dispositioned ([../05-engines.md](../05-engines.md)) |
| C3 | V4 §24 task 3 calls claude-agent-sdk optional but `uv add claude-agent-sdk` makes it required | `uv add --optional claude-agent claude-agent-sdk` ([../09-providers-and-routing.md §1](../09-providers-and-routing.md)) |
| C4 | V4 §19.1 "do not add LangGraph" vs the evidence ledger's decisive test of running on an existing framework | Time-boxed comparison spike (ADR-007) |
| C5 | Invariant I1 (controller owns state and stopping) vs LLM roles 1, 6, 7, 9 owning task graph, budgets, stop criteria | Roles become controller functions |
| C6 | V4 §18.1 baselines in Phase 8 vs "evaluate against simpler baselines" as a design principle | Baselines move to weeks 1–2 (H03, H11) |
| C7 | Vision §0.3 "not a directory of system prompts" vs §20 "55 prompts as founding library" | Roles are contracts with dispositions; only 7 ship |
| C8 | Vision §10 cross-team Synthesizer matching vs §19 exclusion of public collaboration matching | Cross-team collaboration deferred until outside contributors exist |
| C9 | V4 §21.2 requires cross-family critical review while the §24 sprint configures one provider | Routing may prefer another family; labels follow measured catch rate (ADR-009) |
| C10 | V4 §21.2 runs four scope passes; §18.3 ablates "no scope metadata" | Scope as metadata (ADR-003) |
| C11 | Budget unit undefined ("80 model calls" vs agent turns vs cost) | Cost in USD with reservations is the controlling unit; calls and turns are secondary caps |
| C12 | V4 §4.1 says "registry appears in Section 6" (it is §5); Vision skips §25 | Editorial; noted |

## 2. Duplicates merged

Success Connector = role 26; Charismatic Champion = role 27; Ethical Edge = role 28; Writer's Dream = role 55; Gluer = role 53; Manual Pipeliner + Gluer + Evidence Radar = one change-and-invalidation function; three label systems (V4 §7.3, Vision §8.6, §12.2) → two axes (ADR-008); Literature Archaeologist, Domain Cartographer, Global/Local/Hyperlocal analysts → `investigator` with scope parameter.

## 3. Missing interfaces (now specified)

Effect identity and receiver dedup semantics (docs/01 §6). Grant schema. Flow labels. Lease tokens. Typed worker result envelope (docs/13 §2). Capability contract and meaning fixtures. Run bundle layout and verification. Change-request impact computation. Reproduction levels. Evaluation suite and result formats. Proposed-obligation queue.

## 4. Traceability table

| Source § | Requirement (abridged) | Disposition | Where now |
|---|---|---|---|
| V4 §0 | Separate role, instance, engine, runtime service, scope | Modified: engine = workflow package; scope = metadata | docs/01 §1; ADR-003 |
| V4 §0 | Hybrid hierarchical runtime with adaptive recruitment | Modified: fixed graphs; recruitment deferred | docs/07; decision §7 |
| V4 §0.1 | 3–5 independent workers in first run | Rejected for v0.1; sealed lane is an evaluation arm | ADR-006 |
| V4 §0.1 | Pause, resume, recover without duplication | Preserved | T-RUN-3, fault matrix |
| V4 §1.1 | ARIS patterns (landscape, gap ideation, dedup, novelty dossier, experiment bridge, integrity, result-to-claim, zero-context audit, citation audit, kill argument, wiki, meta-optimization gate) | Preserved except meta-optimization (deferred) and wiki (replaced by claim ledger) | docs/07, docs/08 |
| V4 §1.1 | Leaf worker read-only, cannot delegate or write shared files | Preserved | I1, I2; docs/06 §4 |
| V4 §1.1 | Bounded repair: 2 patches + 2 reimplementations | Preserved for v0.3 experiment workflow | docs/07 §3 |
| V4 §1.1 | Effort vs assurance as separate axes | Modified: assurance profiles name checks; effort = budget caps | docs/07; ADR-008 |
| V4 §1.3 | Independence profile | Modified: added shared source families, template digest, measured catch rate | schemas/review |
| V4 §2.1 | Long-running multi-stage workflows | Preserved | docs/01 |
| V4 §2.1 | Dynamic recruitment | Deferred | decision §7 |
| V4 §2.1 | Global/domain/local/hyperlocal investigation | Modified: scope metadata plus selectable lanes in the dossier | ADR-003; docs/07 §2a |
| V4 §2.1 | Preserve independent work before collaboration | Preserved | sealing; T-SEAL |
| V4 §2.1 | Accept mid-run human changes | Preserved | docs/07 §6; T-CH |
| V4 §2.1 | Execute code in constrained environments | Deferred to v0.3 | computational-claim-check |
| V4 §2.1 | Preserve negative findings | Preserved | I13 |
| V4 §2.1 | Measure whether more agents justify cost | Preserved, moved forward | docs/11 |
| V4 §2.2 | Non-goals (no 55 continuous agents, no 200 concurrent, no auto external actions, no self-modifying policy) | Preserved | docs/01 §2 |
| V4 §2.3 #1–15 | Non-negotiable invariants | Preserved and amended (I1–I14) | docs/01 §2 |
| V4 §3 | Five planes | Merged into components | docs/01 §3 |
| V4 §3.5 | Do not store hidden chain-of-thought | Preserved | docs/01 §12 |
| V4 §3.6 | Collaboration broker, no all-to-all | Modified: joins and sealing only | docs/05 |
| V4 §4.3 | Four interaction modes | Modified: blind and adversarial kept; bounded collaboration and joint execution deferred | docs/07 |
| V4 §4.4 | Per-invocation capabilities | Preserved as grants | schemas/grant |
| V4 §5 | 55-role registry | Modified (dispositions) | docs/03 |
| V4 §6.1 | Creativity Flourisher, 200 records, lenses, Pareto selection | Deferred; 10 + 2 pilots; cap by test | docs/07 §4 |
| V4 §6.2–6.5 | Success Connector, Writer's Dream, Champion, Ethical Edge | Deferred / Deferred (user-controlled) / Deferred (reframed as public-rubric analysis) / Modified to policy | docs/engines/ |
| V4 §6.6 | Multiagent Synthesizer | Modified (within-run) / Deferred (cross-team) | docs/engines/multiagent-synthesizer.md |
| V4 §6.7 | Manual Pipeliner S0–S4 | Merged; severity from structural diff | docs/07 §6 |
| V4 §6.8 | Gluer deterministic then semantic checks | Merged | docs/05 |
| V4 §6.9 | Evidence Radar | Deferred | docs/05 |
| V4 §6.10 | Proof/Build/Decision/Learning/Document | Deferred / Merged / Deferred / Deferred / Modified | docs/engines/ |
| V4 §7.2 | Sanity-first experiment bridge | Preserved for v0.3 | docs/07 §3 |
| V4 §7.3 | Five assurance layers and verdict vocabulary | Preserved | docs/08; schemas/common |
| V4 §7.4 | Purpose-specific context policy | Preserved | role `context_policy` |
| V4 §7.5 | No blind retry after ambiguous timeout | Preserved and made concrete | ADR-005 |
| V4 §8 | Effort, assurance, difficulty, checkpoint axes | Modified: budget caps + named assurance policies + human checkpoints; "conference_ready" removed | decision §4 |
| V4 §8.5 | Budgets enforced before dispatch | Preserved | docs/01 §6 |
| V4 §9 | Run, task and invocation state machines | Modified (added UNCERTAIN, STALE, AWAITING_OBLIGATION_APPROVAL) | docs/01 §5 |
| V4 §10 | Provider-neutral adapter | Modified: retries off, dedup declaration, max-exposure pricing | docs/09 |
| V4 §10.4 | allowed_tools is not a removal list | Preserved, extended with verified details | docs/09 |
| V4 §11 | SQLite MVP, tables, append-only events | Preserved, extended | docs/13 §1 |
| V4 §12 | Sources, atomic claims, evidence hierarchy, injection protection | Preserved; "strip active instructions" softened to "treat as data" | docs/06; docs/12 |
| V4 §13 | Experiment contract, integrity, safety | Preserved (v0.3); added tolerance, stopping and exclusion rules | schemas/experiment |
| V4 §14 | Threat model, profiles, approvals | Preserved, extended (flow labels) | docs/12 |
| V4 §15 | Scheduler, concurrency 3–5, retry taxonomy, cost controls | Modified (3 default, reserved verification fraction) | docs/01 §10 |
| V4 §16 | Checkpoint, resume, idempotency | Preserved | docs/01 §11 |
| V4 §17 | CLI first, no decorative progress | Preserved | docs/13 §3 |
| V4 §18 | Baselines, metrics, ablations, anti-gaming | Modified: moved first; primary endpoint; power | docs/11 |
| V4 §19 | Stack (Python, Pydantic, SQLite, Typer) | Preserved; "no LangGraph" modified | ADR-007 |
| V4 §20 | Repository structure | Modified (fewer modules) | handoffs |
| V4 §23 | Phase 0–8 plan | Modified | docs/14 |
| V4 §24 | First sprint | Modified (H01–H05) | docs/14 |
| V4 §25 | 55 acceptance tests | Merged into docs/15; tests #42–43 retained for v0.2 ideation; #44–48 move to the deferred engine package specs in docs/engines/ | docs/15 |
| Vision §0.2 | Contribute → package → validate → benchmark → publish → compose → run → report | Preserved as lifecycle | docs/10 §4 |
| Vision §1 | Three layers; independent of Taro/UbeOS | Preserved | docs/01 §1 |
| Vision §2.1 | Six problems (incomparable results … lost negative results) | Preserved as goals | docs/10, docs/11 |
| Vision §3 | Six pillars | Core, Protocol: preserved (reduced). Arena: local + Inspect. Hub: git index. Studio, Atlas: deferred | decision §7 |
| Vision §4 | Package types | Modified (v0.1 subset) | docs/10 §1 |
| Vision §5 | Variants, lineage, semver, immutable parents | Preserved; added "no inherited results" | docs/10 §2 |
| Vision §6 | Manifest format; manifest is not a security boundary | Preserved, schema'd | schemas/package-manifest |
| Vision §7 | Workflow packages, contract, inheritance | Preserved | schemas/workflow |
| Vision §7.1 | Scientific Discovery mega-workflow | Modified: front half is deep-research-dossier (v0.2); ideation and experiments v0.2–v0.3 | docs/07 §2a |
| Vision §8 | Arena principles, dimensions, no global leaderboard, integrity, assurance labels | Preserved / Modified (labels) | docs/11 |
| Vision §9 | Hub, lifecycle states, ratings vs evaluation | Modified (git index; status labels with evidence) | docs/10 §4–5 |
| Vision §10 | Team discovery and matching | Deferred (ecosystem capability) | docs/engines/multiagent-synthesizer.md |
| Vision §11 | Manual Pipeliner ecosystem interaction | Merged | docs/07 §6 |
| Vision §12 | Threats, layered trust, permission enforcement, supply chain, injection, local-first privacy | Preserved | docs/12 |
| Vision §13 | Governance, RFCs, licensing | Preserved | docs/12 §9 |
| Vision §14 | Business model | Deferred | docs/12 §10 |
| Vision §15 | Taro, UbeOS | Deferred | decision §7 |
| Vision §16–17 | User journeys; CLI vision | Modified (CLI is `ih`; `agentigence` alias later) | docs/13 §3 |
| Vision §18 | Roadmap Phases 0–7 | Modified | docs/14 |
| Vision §19 | First release include/exclude lists | Preserved except "a few example roles" → 7 launch roles; "one real provider adapter" → Anthropic + OpenAI + Ollama + mock | docs/14 |
| Vision §20 | Founding library of 55 | Modified | docs/03 |
| Vision §21 | Success metrics; avoid vanity metrics | Preserved | docs/11 |
| Vision §22 | Risks | Preserved, extended in docs/18 | docs/18 |
| Vision §23 | Brand and naming clearance | Preserved (not done) | docs/18 |
| Vision §24 | Open decisions table | Resolved by ADR-001…012 where possible | docs/16 |
| Vision §26 | Order: runtime → portable → traceable → composable → reproducible → registry | Modified: evaluation and reproducibility move alongside the runtime | docs/14 |
| New | Effect ledger, grants, flow labels, R-levels, capability contracts, catch-rate labels, "not checked" list, correction CLI | Added | docs/01, docs/12 |
