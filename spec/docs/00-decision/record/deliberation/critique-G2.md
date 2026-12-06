# Critique G2 · Distributed systems (seat 03), developer tooling (seat 07), AI safety and security (seat 05)

Each lens argues from its own memo: seat 03, no duplicate effect or false success under process death and ambiguous paid calls; seat 07, a newcomer replaces a capability and verifies a bundle offline with zero provider requests; seat 05, authority shrinks across delegation, every disclosure has an authorized destination, history is checkable within a stated trust model. Nothing has been implemented or run.

Common to all three: the Anthropic SDK retries twice by default, including timeouts; the OpenAI SDK never sends its idempotency key (verify/engineering #1, #3a). The Anthropic errors page (https://platform.claude.com/docs/en/api/errors, opened) documents `request-id` only on received responses and mentions no idempotency mechanism. For model calls, the "reconcile with the provider" step all three rely on has nothing documented to reconcile against.

## Proposal A

- Seat 03, SERIOUS. Recovery is one sentence; there is no effect identity, request digest, or fencing of late completions after a user change invalidates one of up to three live branches (A §Coordination; V4 §16.3, test 8). Fix: adopt B's five-step broker protocol and C's monotonic lease tokens bound to the target revision.
- Seat 07, SERIOUS. The first job (which idea merits a prototype) has no gold answer, so an outside-author swap is checkable for integrity, not correctness. A 55-role catalogue invites contributors to target names without contracts. Fix: start with a mechanically checkable fixture (B's timetables, or seat 07's span plus source-ID extraction) and publish the catalogue as unsupported documentation.
- Seat 07, MINOR. No run modes beyond "hashes allow exact playback". Fix: separate simulation, playback, offline verification and live modes.
- Seat 05, SERIOUS. Permission intersection leaves data flow uncontrolled: the Synthesizer's "approved artifact" exchange moves private findings into a branch with retrieval egress, with no permission increase (seat 05, row 1). Fix: give each artifact project, visibility and permitted-destination labels, and have the broker check them on every outbound call, model calls and search queries included.
- Seat 05, MINOR. Agent SDK custom tools run in-process with controller privileges, and auto-approved calls skip `can_use_tool` (engineering #2). Fix: run tool-capable workers out of process and enforce through deny rules or a `PreToolUse` hook.

## Proposal B

- Seat 03, SERIOUS. Temporal is unjustified for a single developer's local-first release. B itself places timeout ambiguity "at the system performing the effect", outside Temporal. Activities "may be executed multiple times" (engineering #5), so the broker must be idempotent anyway. Temporal adds a second authority needing cross-store reconciliation and coherent backup (B concedes), and determinism plus in-flight versioning taxes weekly iteration. B's falsifier and seat 03 both favor an embedded runner for individuals. Fix: SQLite runner behind the same broker interface; qualify Temporal later for lab mode.
- Seat 03, SERIOUS. B's step 4 says to "query an authoritative receiver if possible", but for model calls none is documented. Temporal activity retries multiply the SDK defaults, invisibly to the ledger. Fix (for A and C too): `max_retries=0` on every adapter, explicit retry policy on paid activities, and two effect classes: a billable read may be re-dispatched after a user-visible write-off at its reserved maximum; a state-changing effect never automatically. Add a terminal "unresolvable, charged at maximum" state.
- Seat 07, SERIOUS. A server process in the quickstart threatens the 10-minute example and zero-request offline CI. Temporal's testing page (https://docs.temporal.io/develop/python/testing-suite, opened) confirms `start_local()` but not whether it downloads a binary at runtime. Fix: fixtures, swaps and verification run without Temporal; B guarantees this only for bundle inspection. B's timetable fixture, with a gold answer and publisher holdout, is still the best contributor target of the three.
- Seat 05, SERIOUS. Temporal history, and the local UI on port 8233 (engineering #5), keep whatever activities return. "Keep hashes and opaque IDs in workflow history" is a convention that nothing enforces. Fix: type activity returns as references only, count Temporal in the trusted base, cover its persistence in the deletion policy. B's grants are the strongest of the three but still permission-shaped: a reviewer holding private evidence and a retrieval grant can encode it in a query.

## Proposal C

- Seat 03, SERIOUS, and close to FATAL for an 8–12-week part-time build. Leases are cheap standard fencing; the obligation engine is the risk. It must normalize scoped parameters, deduplicate equivalent pending work (a semantic key; seat 12), reject cycles, cancel losing OR-derivations with late completions, age priorities and bound the frontier: a truth-maintenance system plus scheduler, exactly where AI-generated code is most likely to be subtly wrong. Invalidation is prior art (novelty report), so C's distinct effort buys adaptive selection, which its author rates low-confidence (seat 06). Fix: release a fixed graph first, keep obligations as typed contracts only, and test the selector later as an ablation arm.
- Seat 03, SERIOUS. Stale-marking needs complete read-sets; Skyframe does not track undeclared reads (engineering #18) and parametric knowledge is never a recorded read. Fix: label claims "complete for brokered inputs only" and measure missed stale claims.
- Seat 07, SERIOUS. Contributors must author predicates and preconditions, then debug a graph that differs per run, worsening seat 07's "time to diagnose an ambiguous attempt". Fix: provide an explain-selection command and a fixed-graph mode, and run the contributor pilot in that mode first.
- Seat 05, FATAL for any release that admits third-party or network-capable producers, SERIOUS otherwise. Untrusted producer submissions propose child obligations whose parameters drive recruitment, so an injected passage can steer private data into a producer with egress. This is the compositional failure Peters-Gill et al. report: CaMeL's guarantees "do not compose" across a handoff (papers #17). Fix: taint parameters derived from untrusted content, make child obligations inherit flow labels, and have the selector refuse any capability whose destination set exceeds the data's permitted destinations.
- Seat 05, MINOR. Revocation assumes connectivity. Fix: separate historical verification from new execution and show trust-metadata age (seat 05, row 4).

## What must be privileged, and what can be delegated

All three lenses agree on extending seat 12's privileged kernel: the event log and state machine, the budget and effect ledger with reservations, credential custody, a broker for all external I/O including model calls, grant issuance, flow labels, sealing and release of blind findings, one-use approvals bound to exact input digests, the catalogue lock with digest verification, and gate evaluation over verdict artifacts. Delegated and untrusted: model calls, package prompts, parsing, semantic-support judgments (returned as artifacts and never as gate decisions), and any task, edge or obligation a model proposes. A declarative package that drives a tool-using worker carries the same risk as code within its grant, so the grant must come from the controller and never from the package. No proposal offers offline verification that resists the local administrator; hash chains catch accidents only. Fix: sign an in-toto Statement over the bundle's digest manifest (engineering #12), scope the claim to history before a checkpoint the recipient already holds and to key custody, and use private references where a digest exposes short content.

## (a) Disagreements

- Seats 03 and 05 disagree about Temporal. Seat 03 accepts it at lab scale for long waits; seat 05 counts it as a larger trusted base and second data store at any scale; seat 07 prefers embedded on install grounds.
- Seats 07 and 05 disagree about the contributor test. Seat 07's outsiders "author a compatible extractor" in week one; if that is code, seat 05 forbids it in the controller and rejects a bare subprocess as containment. Unresolved; interim answer is a declarative extractor or a no-network, read-only subprocess labeled uncontained.
- Seats 03 and 07 disagree about LangGraph. SqliteSaver is "for development" and replay re-executes downstream LLM calls (engineering #4), so the broker must return stored receipts anyway; seat 03 sees little left for LangGraph to own, seat 07 still wants it as a comparison arm.
- Seat 05's memo gives CaMeL's figure as 67%. The correct figure is 77% (84% undefended) (papers #14).

## (b) Combinations

B's effect protocol with seat 07's `max_retries=0` and the two effect classes; A's single local SQLite controller; C's revision-bound leases and its rule that producers cannot dispatch peers, grant access or accept their own submissions; B's timetable fixture as first run, with C's typed contract for one evidence type as the replaceable unit; seat 05's flow labels and a signed bundle statement.

## (c) Ranked preference

As written: B, then A, then C. B has the most complete effect and grant semantics and the only gold-answer fixture; its Temporal choice is unjustified for this builder, as its own falsifier concedes. A is buildable but weak on recovery and fixtures. C puts its highest implementation risk and widest information-flow surface behind the claim its author is least confident about. We recommend a fourth configuration: B's kernel on an embedded SQLite runner with the combinations above, Temporal and C's selector deferred to measured trials.

## (d) Questions evidence cannot yet settle

1. Does any provider offer authoritative lookup of a lost request? If not, "uncertain" is terminal for model calls and budgets charge maximum exposure.
2. Does `start_local()` fetch a binary at runtime? If so, Temporal breaks offline CI.
3. What utility do flow controls cost on research tasks? CaMeL's 77% versus 84% is AgentDojo only. If ordinary audits need broad grants, narrow the workflow before admitting community code.
4. How often do ambiguous timeouts occur? No input gives a rate; a low one makes a manual reconciliation queue sufficient.
5. Do typed obligation contracts survive two independent authors? Only the swap test settles it; failure sinks C's package unit.
6. Can a student project hold keys well enough for signed checkpoints to mean anything externally? If not, integrity claims stay local.
