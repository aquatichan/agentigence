# Agentigence + Intelligence Harness: documentation repository

Specification for a local-first research runtime (**Intelligence Harness**, CLI `ih`) and the formats that let independently authored capabilities be swapped, compared and shared (**Agentigence**). Nothing here is implemented yet. Every architectural decision is **PROVISIONAL**, because the review council ran on one model family (see [docs/00-decision/aris-execution-log.md](docs/00-decision/aris-execution-log.md)).

**What is being built:** an autonomous research system whose components are independently authored, evaluated and replaceable packages. It is built in this order:

1. **Infrastructure slice (v0.1, weeks 1–8): `claim-support-brief`.** Checks the claims in a draft against pinned sources. Chosen because its answers are known, so it validates the controller, effect broker, claim ledger (evidence, dependencies, support status, reproduction level R0–R5), selective invalidation and offline-verifiable bundles. It is not the product.
2. **First research product (v0.2, weeks 9–14): `deep-research-dossier`.** Parallel research lanes (global, domain, literature and negative evidence by default; local and hyperlocal optional), then evidence synthesis, a gap map, counterexamples and a claim-verified dossier.
3. **Then ideation with reserved pilots, and computational experiments (v0.2–v0.3).**

All 55 original roles and all 14 original engines remain in the library as documented packages with a status. None are removed; workflows activate only what they need. Evaluation against a single-agent baseline starts in week 1. Reasoning: [docs/00-decision/01-architecture-decision-report.md](docs/00-decision/01-architecture-decision-report.md) (§3a covers product scope).

## Master index

| # | Deliverable (mission Part III) | File |
|---|---|---|
| 0 | Architecture decision report (Part I §7) | [docs/00-decision/01-architecture-decision-report.md](docs/00-decision/01-architecture-decision-report.md) |
| 0 | Council record, deliberation, adjudication | [docs/00-decision/02-council-record.md](docs/00-decision/02-council-record.md), [docs/00-decision/record/](docs/00-decision/record/) |
| 0 | Source reconciliation and traceability (Part II) | [docs/00-decision/03-source-reconciliation.md](docs/00-decision/03-source-reconciliation.md) |
| 0 | ARIS skills: order and execution log | [docs/00-decision/aris-execution-log.md](docs/00-decision/aris-execution-log.md) |
| 0 | Cross-family review packet (to run in a non-Anthropic model) | [docs/00-decision/cross-family-review-packet.md](docs/00-decision/cross-family-review-packet.md) |
| 1 | Master architecture and system specification | [docs/01-master-architecture.md](docs/01-master-architecture.md) |
| 2 | Master coding-agent prompt | [docs/02-master-coding-agent-prompt.md](docs/02-master-coding-agent-prompt.md) |
| 3 | Role registry (55, revised) | [docs/03-role-registry.md](docs/03-role-registry.md), data: [data/roles.json](data/roles.json) |
| 4 | Individual role contracts and system prompts | [docs/roles/](docs/roles/) (55 files) |
| 5 | Engine specifications (14 found, each a documented package) | [docs/05-engines.md](docs/05-engines.md), [docs/engines/](docs/engines/) (14 package specs) |
| 6 | Orchestration and delegation prompts | [docs/06-orchestration-prompts.md](docs/06-orchestration-prompts.md) |
| 7 | Research, ideation, novelty, feasibility and experimental workflows | [docs/07-workflows.md](docs/07-workflows.md), graphs: [workflows/](workflows/) |
| 8 | Verification and adversarial review prompts | [docs/08-verification-prompts.md](docs/08-verification-prompts.md) |
| 9 | Provider integration and model routing | [docs/09-providers-and-routing.md](docs/09-providers-and-routing.md) |
| 10 | Package development and publishing | [docs/10-package-development.md](docs/10-package-development.md), example: [examples/packages/passage-locator/](examples/packages/passage-locator/) |
| 11 | Benchmarking and Arena | [docs/11-arena-and-evaluation.md](docs/11-arena-and-evaluation.md) |
| 12 | Security, permissions, privacy, governance | [docs/12-security-governance.md](docs/12-security-governance.md) |
| 13 | Database schema, interfaces, API | [docs/13-data-model-and-api.md](docs/13-data-model-and-api.md), JSON Schemas: [schemas/](schemas/) (23) |
| 14 | Implementation plan and coding-agent handoffs | [docs/14-implementation-plan.md](docs/14-implementation-plan.md), [handoffs/](handoffs/) (H01–H13, H03b) |
| 15 | Acceptance tests and completion criteria | [docs/15-acceptance-tests.md](docs/15-acceptance-tests.md) |
| 16 | Architecture decision records | [docs/16-adrs.md](docs/16-adrs.md) |
| 17 | Bibliography and evidence ledger | [docs/17-bibliography-evidence-ledger.md](docs/17-bibliography-evidence-ledger.md) |
| 18 | Unresolved questions and future research | [docs/18-open-questions.md](docs/18-open-questions.md) |
| 19 | This README and the dependency graph | below |
| — | Verification and documentation audit (Part VII) | [docs/19-audit-report.md](docs/19-audit-report.md) |
| — | Repository self-check | [tools/validate_repo.py](tools/validate_repo.py) |

## Documentation dependency graph

An arrow means "is constrained by". Change an upstream file first, then update its dependents.

```mermaid
flowchart TD
  ORIG["Originals: Vision v1.0, V4 spec"] --> REC["00/03 reconciliation"]
  EV["17 evidence ledger + record/verification"] --> DEC
  COUNCIL["record/council + deliberation + adjudication"] --> DEC["00/01 decision report"]
  REC --> DEC
  DEC --> ADR["16 ADRs"]
  DEC --> ARCH["01 master architecture"]
  ADR --> ARCH
  ARCH --> DATA["13 data model + schemas/"]
  ARCH --> SEC["12 security & governance"]
  ARCH --> PROV["09 providers & routing"]
  DEC --> ROLES["03 role registry + roles/"]
  DEC --> ENG["05 engines"]
  ROLES --> WF["07 workflows + workflows/"]
  ENG --> WF
  DATA --> WF
  WF --> ORCH["06 orchestration prompts"]
  WF --> VER["08 verification prompts"]
  DATA --> PKG["10 packages + examples/"]
  SEC --> PKG
  WF --> EVAL["11 arena & evaluation"]
  ARCH --> TESTS["15 acceptance tests"]
  SEC --> TESTS
  EVAL --> TESTS
  TESTS --> PLAN["14 plan + handoffs/"]
  DATA --> PLAN
  PLAN --> MASTER["02 master coding-agent prompt"]
  DEC --> OPEN["18 open questions"]
  PLAN --> AUDIT["19 audit report"]
  TESTS --> AUDIT
```

## How to use this repository

1. Read the decision report, then the master architecture.
2. Give a coding agent [docs/02-master-coding-agent-prompt.md](docs/02-master-coding-agent-prompt.md) plus one handoff at a time, in the order in [docs/14-implementation-plan.md](docs/14-implementation-plan.md).
3. Keep this folder structure exactly as is; the validator and every link rely on it. Run `python3 tools/validate_repo.py` after editing any schema, workflow, role or doc link (needs `jsonschema` ≥ 4.18).
4. Record any architectural change as a new ADR in docs/16 and update its dependents per the graph.

Generated files: `schemas/*.json`, `docs/roles/*.md`, `docs/03-role-registry.md`, `docs/14-implementation-plan.md` and `handoffs/*.md` are produced by [tools/generators/](tools/generators/) (`python3 -I tools/generators/<script>.py .` from the repo root). Edit the generator data, not the outputs, then rerun the self-check.
