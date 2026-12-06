# Proposal B · Durable research workflows on Temporal

**Architectural bet.** A lab running interrupted, multi-stage investigations should borrow durable orchestration and spend its engineering effort on verifiable evidence, explicit capability grants and interchangeable research components. Temporal owns execution progress. Agentigence owns a portable record of the research, permission and spending decisions, and the contract an outside package author implements. Choose B only if the operational workload justifies a service.

## A concrete first run

An analyst supplies two frozen public transit timetables and asks which routes lost weekend service. A deterministic parser enumerates schedules and counts changes. An investigator checks exceptions such as holiday calendars against source documents. A fresh reviewer receives the tables, source fragments and arithmetic and identifies contradictions. The report names affected routes, dates, unresolved ambiguities and evidence for each conclusion. A lost provider response can pause the investigation without erasing previous findings. This proposed fixture permits a gold answer. A later open-web run tests retrieval separately.

```mermaid
flowchart TD
  CLI["Analyst and package CLI"] --> W["Versioned Temporal workflow"]
  W --> A["Research and review activities"]
  W --> G["Evidence gate and export"]
  A --> P["Policy and effect broker"]
  P --> E["Retrieval, model or validator"]
  P --> L["Effect, grant and budget ledger"]
  E --> R["Captured response and artifacts"]
  R --> G
  G --> B["Portable run bundle"]
```

Workflow replay reconstructs orchestration from recorded history. Activities encapsulate I/O. Timeout ambiguity and duplicate delivery need explicit semantics at the system performing the effect. Keep hashes and opaque IDs in workflow history. Fetch sensitive evidence through authorized activities. [Temporal workflows](https://docs.temporal.io/workflow-definition) · [Temporal activities](https://docs.temporal.io/activities) · [AWS service-design experience](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

## Architecture and coordination

| Component | Responsibility | Implementation boundary |
|---|---|---|
| Portable package | Input/output schemas, instructions, implementation and dependency digests, capabilities, example and conformance fixture | Launch with declarative roles and audited built-ins. Third parties can replace an investigator without running an installer or gaining network access. |
| Workflow | Validated plan revision, ordering, bounded branches, joins, approval/change messages, cancellation and report status | Start with one named workflow and one repair branch. Keep compatible workers for in-flight runs. Replay old histories before an upgrade. |
| Activity | One scoped investigation, review, fetch, validator or gate calculation | Use direct provider adapters with explicit retry settings. All credentialed I/O passes through the broker to account for each call. |
| Broker | Capability intersection, stable logical effect identity, immutable request digest, budget reservation, dispatch and acknowledgment | Bind a scoped task handle to the allowed resources. Record each receiver's deduplication window and lookup support. |
| Evidence store | Captured source bytes or permitted excerpts, locators, artifact revisions, claims, objections, reviews and dependency edges | Enforce access independently of content hashes. Offline verification reports missing, redacted and restricted evidence. |
| Exporter | Workflow/version digest, framework-independent task receipts, model identity provenance, retained evidence, evaluator version and open disputes | Other tools can inspect a bundle without running Temporal. Label replay of recorded outputs separately from a new live investigation. |

**Agent and workflow model.** Begin with one investigator. Spawn a second only for a predeclared independent source set or a blinded review required by the evaluation arm. Broker-enforced grants seal each branch’s private evidence until its first output commits. An adjudicator retains conflicting observations and links them to the evidence. A human who changes the date range creates a versioned instruction. Invalidate dependent reviews and publication, then reuse unaffected inputs when their access and freshness still permit it. Retain a late worker’s receipt and charge even if its result cannot enter the current revision.

**Context and memory.** A context packet includes the question, scope, authorized source handles, excerpt locators, objections and remaining budget. Workers can request surrounding text from the authorized source. Record which content each worker saw and which references were omitted. A verifier can reopen primary evidence after the original context expires. Cross-project reuse requires a new grant. Liu et al. measured position sensitivity in document QA and key-value retrieval. Their results motivate measuring retrieval recall and context placement on the actual tasks. They do not determine a universally optimal context size. [Liu et al., TACL 2024](https://aclanthology.org/2024.tacl-1.9/) · [Anthropic engineering account](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)

## The boundary between local history and remote work

1. Give each logical effect a stable ID from the run, node, occurrence and authorized input revision. Store the request digest separately. Distinct intents can have identical contents. A repeated ID with a different digest is an error.
2. Atomically reserve a bounded maximum charge against settled spend and outstanding holds, record policy revision and create the intent. An uncapped operation is ineligible for a strict budget. A retry reuses the existing reservation.
3. Check the current grant and input revision when admitting the effect. Record that it may have been sent before dispatch. An activity retry must consult this record before making another call. Retry with the same key only inside the receiver’s documented deduplication scope and window, or after authoritative proof the original was never executed.
4. Persist the response and settle the amount. A repeated activity can return an existing receipt. Persist artifact bytes durably before publishing a reference. After remote acceptance followed by a lost response, query an authoritative receiver if possible. Otherwise hold the reservation, expose uncertainty and suspend that branch. Owner-authorized abandonment retains the uncertainty and any subsequent charge.
5. A pause blocks new admissions. Cancellation fences publication and asks existing activities to stop. Already dispatched work may still be billable. Gate decisions bind to exact input digests. A terminal report lists incomplete tasks, remaining holds and missing evidence.

SQLite suits a single-host broker with short transactions and one concurrent writer. Remote workers must not share a SQLite WAL directory over a network filesystem. A shared deployment uses one broker service and a transactional database. Temporal is authoritative for execution progress and the ledger for financial effects and evidence receipts. Cross-store operations converge through stable identities and reconciliation. Coherent backups and restores are a genuine operational cost. [SQLite WAL](https://sqlite.org/wal.html)

**Evidence and assurance.** Record source identity, time, digest, locator, claim scope and semantic-support verdict. Distinguish retrieval, reproduction and semantic support. Log reviewer identity source, source overlap, exposure to a draft and independent recomputation. Unknown identity cannot satisfy a verified cross-family policy. Even verified reviewers can share the same mistaken premise. Inspect ground truth, counterexamples and reviewer judgments separately. Unsupported claims are qualified or block publication according to the declared policy.

**Security.** Authenticate approval and change requests. Bind grants to a principal, audience, effect, input digest, expiry and cap. Enforce grants at retrieval and action time. Source text cannot change privileges. Keep provider credentials in the broker and raw sensitive inputs out of workflow payloads, logs and public bundles. Admitting executable community tools would require isolated workers, controlled egress and resource limits. A package digest establishes identity. Behavior and permission suitability need separate tests.

## Framework choice and feasibility

| Candidate | What it buys | Remaining cost |
|---|---|---|
| Temporal, B’s selected backend | Explicit replayable workflows, retryable activities, long waits, worker restarts and workflow versioning | Operate a service and workers, handle old histories, build the effect broker and restore dependent stores consistently. |
| LangGraph with SQLite checkpointer | Embedded graph state, thread-scoped resume and human interrupts | A resumed interrupt restarts its node. Side effects before the interrupt require protection. Broker and evidence costs remain. |
| Fixed Python workflow with SQLite | Small dependency surface, direct inspection and local transaction control | Own leases, fences, cancellation, retry classification and graph migrations as requirements expand. |

Temporal’s developer CLI requires a persistent filename to survive server death. Its production guidance distinguishes self-hosting from a managed service. A lab needs an explicit production deployment before promising unattended service. LangGraph documents its SQLite checkpointer for local workflows and node restarts after interrupts. [Temporal CLI](https://docs.temporal.io/cli/command-reference/server) · [Temporal deployment](https://docs.temporal.io/production-deployment) · [LangGraph checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers) · [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

**Build order and complexity.** Start with one workflow, one mock receiver with switchable deduplication, one real read-only provider and offline bundle verification. Build the parser, investigator, optional reviewer, ledger and export. Ask an outside contributor to swap the investigator using only the published fixture. Defer executable third-party tools, general graph compilation, public Hub, Studio and Atlas. A Python team familiar with the SDK can prototype this bounded audit. An unattended shared service with cross-store disaster recovery and support for many receivers is a substantially larger commitment.

## Evaluation and rejection rules

**Task quality.** Compare a deterministic parser, one agent with retrieval and validation, an equal-resource second pass by the same agent, and a split investigator/reviewer. Pin inputs, tool access, model access and spend limits. Hold out timetable publishers and stratify normal schedules and exception-heavy cases. Report exact route-set correctness, holiday errors, unsupported claims per audited material claim, abstention and coverage, operator minutes, total spend per correct task and latency. Calculate paired intervals by question with repeated model runs nested within question. If the parser wins ordinary cases, route them directly to it. Anthropic reports high token use in its research product relative to chat. That comparison cannot establish the cost or benefit of B on this workload. [Anthropic research system](https://www.anthropic.com/research/multi-agent-research-system)

**Operational qualification.** Give Temporal and the fixed local runner the same workflow and broker. Interrupt before send, after remote commit, after receipt persistence and before report publication. Include stale completion after cancellation, racing reservations, a lost response, changed inputs, upgrade and restore. Inspect independent receiver counters. Measure duplicate effects, false completion, incorrect debit, time to reconcile, manual repair and clean-machine setup. Exclude a build on any unauthorized effect, false success or unrecorded budget breach. A short test cannot establish production-wide reliability.

**Advantages and disadvantages.** Recovery and version handling can be tested independently of model quality. Outside developers can target a small domain contract. Shared research pipelines with long waits are a plausible fit. For cheap single-shot reports, the extra service and ledger add setup and maintenance costs. Providers without authoritative status can strand budget. Replay-compatible change management, evidence adjudication and cross-store backups remain operator responsibilities.

**Falsifier.** Prefer the embedded alternative for the first release if it passes the same recovery faults and outside-author swap while Temporal offers no material reduction in measured repair work and makes installation harder. Reject extra investigators for a workload where matched-budget evidence fails to earn their cost. These are proposed decision rules. No Temporal production deployment or comparative quality evaluation was performed.
