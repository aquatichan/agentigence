# Proposal C · Demand-driven evidence blackboard

**Seat 06, independent design. Status: proposed and untested.** Users specify what their answer must establish. A versioned store tracks the outstanding questions, candidate answers, counterevidence and decisions. Each missing piece of evidence can activate a package that knows how to obtain or check it. A simple request may finish with one tool. A discrepancy may call for a specialist that the workflow author never anticipated.

## What changes

V4 already recruits agents dynamically. Here the portable unit is an **obligation**: a typed question with parameters, a scope, an acceptance policy and a freshness condition. A workflow declares root obligations. Each installed capability declares the evidence it can produce and its admissible prerequisites. The executed dependency graph emerges from the evidence actually found. The controller can explain why a worker was selected and why competing routes stopped. No standing hierarchy or transcript exchange is required.

An illustrative task compares a published quantity limit in two editions of a public specification. Root obligations cover authoritative passages for both editions, normalization of units, applicability dates, and exceptions. A previously unknown annex may require an additional investigator. An open-ended request such as “identify a new research direction” needs an exploratory pass to propose candidates and human or independently specified criteria for deciding which merit investigation. Completing a badly framed list of obligations can still produce a wrong answer.

```mermaid
flowchart TD
    G["User goals and acceptance rules"] --> B["Versioned evidence blackboard"]
    B --> Q["Open obligations"]
    Q --> S["Bounded rule selector"]
    R["Pinned capability catalog"] --> S
    S --> W["Isolated producers"]
    S --> V["Independent checkers"]
    W --> I["Typed submissions"]
    V --> I
    I --> P["Policy and dependency checks"]
    P --> B
    B --> O["Qualified answer and unresolved questions"]
```

## Runtime and package boundary

| Component | Input, output and authority |
| --- | --- |
| Goal compiler | Maps the request to roots and acceptance classes. A reviewed template covers the initial domain. Ambiguity is visible. Only an authorized revision can weaken a root. |
| Blackboard and artifact store | SQLite holds revisions, dependencies, objections, attempts and decisions. Files hold content-addressed source snapshots and raw observations. Workers see assigned inputs and submit candidates through a broker. |
| Capability index | Indexes local manifests by output predicate, schema version, scope and preconditions. Required tools, data access, child predicates, cost ceilings and execution digest are explicit. Zero matches leave a visible capability gap. |
| Selector and budget ledger | Filters by policy and compatibility, reserves work and verification budgets, leases an attempt and records the decision. Initially order by mandatory status, readiness, age and historical cost with a stable tie-break. Unknown packages use conservative resource limits. |
| Producers | Retrieve primary material, calculate deterministic outputs, propose interpretations, identify contradictions or request a declared prerequisite. Producers have no authority to dispatch peers, grant themselves access or accept their own submissions. |
| Checkers and adjudicator | Check schemas, source IDs, spans, normalized units and arithmetic deterministically. A separately assigned reader evaluates semantic support against primary material. Human adjudication is available where the contract specifies it. Supported objections reopen the affected claim. |
| Controller and renderer | Reconciles leases, records revision and policy decisions, enforces data access, exports the realized graph and renders per-claim status and unresolved gaps. Rechecks the rendered claim list against the accepted evidence versions. |
| Package and evaluation exchange | A release includes a digest, input/output contracts, meaning and scope fixtures, permission requirements, lineage, failure cases, evaluator version and independent run receipts. Distribution can begin with a curated source directory. |

For example, the rule head could be `limit_in_edition(item, edition, jurisdiction, unit)`. Its input requires the archived edition digest and a scoped source passage. A lease identifies the target revision, candidate rule digest, authorized view, attempt identifier, timeout and cost reservation. A returned record specifies the actual provider if known, source byte ranges, inputs consumed, measured spend and a typed result such as candidate, contrary evidence, missing input or failure. Only a separately pinned acceptance policy can transition a candidate into accepted evidence.

## Coordination and memory in one run

1. The goal compiler posts the comparison and two source obligations. A retrieval package and table parser receive scoped leases. The same implementation can serve both editions independently.
2. A footnote in the second edition refers to an exception. The parser submits its excerpt and a proposed obligation. The controller checks the declared child type and resource limit. A separately authored cross-reference package now resolves the annex.
3. A reader sees the authentic passages. If independence is required, it seals its own extraction before the controller reveals the producer's result. Actual model identity, provider family, shared sources and context exposure are recorded. A changed role name cannot establish independence.
4. When the annex applies to only one subtype, the final claim is narrowed. An unavailable annex leaves a visible qualification or blocks finalization under the chosen policy. A bounded search that found no exception carries its corpus, date and strategy.
5. A corrected edition creates a new revision. The reverse dependency index marks its derived comparison, semantic review and rendered claim stale. Results for the other edition remain usable only when their original scope, grants and freshness conditions still hold.

Several derivations can discharge one obligation (OR). A derivation may depend on several premises (AND). An objection can block an otherwise complete route. The controller normalizes scoped parameters, rejects circular justifications, requires grounded leaves, deduplicates equivalent pending work, and bounds depth, frontier, total attempts, concurrent calls, expenses and time. Work left open at the cap is reported. Priority aging and a reserved check budget prevent cheap facts from exhausting resources needed for material objections.

An attempt keeps a private working view and, where required, sealed findings. Project memory stores immutable source revisions, derivations and actual read-sets. A similarity search can suggest reuse but only explicit dependencies count toward acceptance. Reuse keys include evidence revision, scope, policy, checker and model/tool identity where available. Time-sensitive facts require a new freshness decision. Only consenting projects share sanitized examples or evaluation receipts. Replay reconstructs past state from recorded events. Fresh execution is a new observation, especially when a remote model alias or web source can change.

## Evolution, community and operational safeguards

A contributor forks an immutable producer or rule-selection policy in response to a retained failure case. Development and challenge data use separate custodians. A candidate passes conformance fixtures, independent evaluation and permission review before a maintainer publishes a new digest. Every live run keeps its catalog lock. A security revocation suspends affected outstanding calls and flags dependent material. A failed candidate remains discoverable with its known limitations. No live model may rewrite acceptance policies or its runtime.

Test ecosystem value before hosting a marketplace. Ask one unaffiliated maintainer to implement an alternative passage locator and another to consume it across two workflows using only public fixtures and manifests. Record author time, host patches, manual interpretation and escaped semantic mismatches. A repeated need to change core code invalidates the claimed extension point. The protocol may survive even if the adaptive scheduler fails.

The broker issues per-attempt grants for tools and source views. Pin dependencies, independently enforce resource, network and filesystem limits, and keep untrusted source text separate from authority-bearing instructions. Remote endpoints with mutable implementations receive weaker reproducibility labels. A signed digest identifies what was evaluated. Its signer can still be wrong or biased. Separate scorer custody, raw outputs and reproduction evidence allow others to check the result. Restrict benchmark secrets to the grader and private project documents to authorized workers. Redacted exports report which checks require local access.

Before dispatch, commit the reservation, attempt and outbound request to a durable transaction. Use idempotency keys where supported and monotonic lease tokens to reject late completions from superseded workers. If a paid request times out after possible acceptance, hold the reservation and reconcile with the provider. Ambiguous work can end unresolved. Rerunning it automatically risks double charging. A process restart restores the exact catalog and verifies referenced digests before resuming.

## Where complexity is earned

With average branching b and depth d, naïve expansion can visit on the order of b^d paths before accounting for joint prerequisites. Memoization helps where validity conditions coincide. A global admissions cap K limits actual attempts. It does not limit bytes parsed or the time spent executing applicability predicates. Require bounded declarative matching, indexed type lookups and independent limits for parsing. With indexed reverse edges, stale-marking visits the affected dependency subgraph. Record actual worker-seconds, wall time, peak frontier size, cache reuse, checker cost and missed questions.

| Potential gain | How it fails | Observable test |
| --- | --- | --- |
| Late recruitment resolves surprising exceptions | Missing roots produce a falsely complete answer | Blinded human omissions checklist and injected counterexamples |
| Interchangeable packages reduce integration labor | Semantic mismatch despite type agreement | Cross-author substitution without host changes, plus wrong-unit and edition fixtures |
| Revision tracking saves repeated work | Undeclared reads leave stale conclusions intact | Mutate one source, effective date, grant or policy and inspect exact invalidation |
| Several evidence routes expose counterarguments | Correlated sources or cheap claims crowd out hard checks | Missed objections, shared citation provenance and completion by difficulty stratum |
| Fine-grained evidence increases confidence | Verification is more expensive than performing the task | Strong one-worker and deterministic baselines at matched budget and deadline |

## Prototype and falsification

Build a local SQLite prototype with three producers (edition retrieval, table reading, cross-reference resolution), a deterministic source checker, an independent semantic review path, a mock model adapter, a content-addressed store and one renderer. Reuse V4's existing design for provider boundaries, project grants, cost accounting and audit events wherever feasible. These are design-level reuse decisions. No implementation or performance is asserted. Formal proof engines, public marketplaces and learned scheduling add little to this first test.

Build a versioned, redistributable public-specification corpus. Split by document family before tuning. Include lookup, footnote exceptions, missing annexes and corrected editions. Independent humans prepare the reference evidence and adjudicate disputed outcomes, blinded to arm. Compare one strong tool-using agent, one model with a deterministic checklist, a fixed investigator/independent worker/verifier arrangement, and this blackboard. Run a deterministic-only baseline for simple lookups. Match available models, source snapshots, tools, hard spend and time ceilings, output requirements and opportunity for independent verification. Record realized consumption and repeat across at least two budget caps. Ablate adaptive selection and selective recomputation separately.

The primary endpoint is the fraction of assigned tasks whose complete answer and material claims survive blinded adjudication. Count every assigned task, including failures and abstentions. Also report justified abstentions, material false acceptance, missing conditions, cost per accepted answer, median and tail latency, revision cost, exposure violations and setup labor. Cluster uncertainty estimates by source family. Use a pilot for variance and power estimation. Freeze the final decision rule before unblinding.

**Illustrative decision gates.** Expand to exception-heavy tasks only if the lower confidence bound for paired absolute accuracy improvement exceeds five percentage points relative to the strongest prespecified fixed comparator under the common cap. Alternatively, expand to recurring revision tasks if the lower bound for relative rerun savings exceeds 25% and the lower bound for quality change exceeds minus two points. Use 95% intervals with a prespecified multiplicity adjustment if both positive claims are tested. An unauthorized disclosure or knowingly stale accepted claim blocks release pending correction. Inconclusive results support a narrower trial. These margins are proposals, not measured effects.

## Primary precedents and limits

- Hearsay-II demonstrated artifact-mediated coordination in speech understanding. Aesop implements extensible backward search and subgoal priorities for formal proofs. Natural-language support has no universal trusted checker. [Hearsay-II](https://mas.cs.umass.edu/Documents/Erman_Hearsay80.pdf) · [Aesop](https://github.com/leanprover-community/aesop/blob/master/README.md)
- Skyframe records dependencies on immutable values and supports invalidation. Snakemake can reevaluate a DAG after data-dependent checkpoints. Both supply implementation ideas, with different assumptions about inputs and success. [Skyframe](https://bazel.build/reference/skyframe) · [Snakemake](https://snakemake.readthedocs.io/en/stable/snakefiles/rules.html#data-dependent-conditional-execution)
- CAMEL Workforce implements runtime worker creation on failure. AFlow and ADAS report workflow or design search improvements in their own evaluated settings. These are precedents for staffing and offline evolution, neither a novelty claim nor evidence that C works. [CAMEL Workforce](https://github.com/camel-ai/camel/blob/master/camel/societies/workforce/workforce.py) · [AFlow](https://proceedings.iclr.cc/paper_files/paper/2025/hash/5492ecbce4439401798dcd2c90be94cd-Abstract-Conference.html) · [ADAS](https://proceedings.iclr.cc/paper_files/paper/2025/hash/36b7acf6f6010652b3f2a433774a66fe-Abstract-Conference.html)
- MCP metadata and A2A cards can inform discovery. Inspect can run independent evaluation tasks. The in-toto Statement binds a predicate to an artifact digest. Adapters still need operational semantics, authorization, independent ownership and evidence. [MCP Registry](https://modelcontextprotocol.io/registry/about) · [A2A §8](https://a2a-protocol.org/latest/specification/#8-agent-discovery-the-agent-card) · [Inspect](https://inspect.aisi.org.uk/) · [in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)
