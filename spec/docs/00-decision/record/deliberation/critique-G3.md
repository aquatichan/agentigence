# Critique G3 · Seats 06 (open-source ecosystem), 11 (product strategy), 08 (HCI)

Each lens argues from its own memo; seat 06 wrote C and criticises it as hard as A and B. Nothing has been implemented or user-tested.

## Seat 06 lens: ecosystem architecture

Criterion: an unaffiliated author closes an evidence gap for several workflows by publishing one capability, checked against public fixtures with schema-valid wrong units, dates or editions.

Distribution, for all three. Each proposal invents a manifest, but channels exist. A Claude Code marketplace is a git repo with `.claude-plugin/marketplace.json` and ref/sha-pinnable sources (opened: https://code.claude.com/docs/en/plugin-marketplaces). The MCP Registry is a metadata-only, unvetted preview not built for self-hosting (verify/engineering #8). A2A cards sit at `/.well-known/agent-card.json` (#9). Inspect tasks carry dataset, solver and scorer (#10). None records whether a substitute answers the same. So: no registry, no hosted marketplace; ship via git/plugin marketplace, evaluate as Inspect tasks, and limit the protocol to the claim-ledger/run-bundle schema plus versioned semantic fixture sets.

A
- A1 SERIOUS. Keeps 55 roles as a catalogue. Each name is a compatibility promise without contract, fixture or second implementation. Fix: publish a role only with fixtures and two implementations.
- A2 SERIOUS. Contract is schema plus unspecified "test fixtures"; no semantic traps. Fix: adopt C's meaning-and-scope fixtures.
- A3 SERIOUS. Portability test needs "two workflows"; A specifies one recipe. Fix: name the second consumer now.

B
- B1 SERIOUS. Swap target is the investigator, the least specifiable role, so conformance is undefinable. Fix: swap the holiday-exception checker.
- B2 SERIOUS. Divergent replay raises a non-determinism error (#5), so packages inside workflow code inherit Temporal's rules. Fix: package as a pure function over the context packet; Temporal stays host-side.
- B3 MINOR. No mapping to existing channels. Fix: as above.

C (seat 06's own)
- C1 FATAL to C's central claim within 12 weeks. With three first-party producers, demand-driven selection is a dispatch table; its benefit needs a catalogue that will not exist (cold start). The seat-06 memo itself gave low confidence that dynamic selection beats a tuned workflow. Fix: v1 runs a fixed recipe over obligations; test the selector after several independently authored capabilities exist.
- C2 SERIOUS. Predicates like `limit_in_edition(item, edition, jurisdiction, unit)` form an ontology. Goal templates and acceptance policies change only by "authorized revision", so a new evidence class still needs a core edit, contradicting the memo's central promise. Fix: govern one predicate per release with its fixtures; call new predicates core changes.
- C3 SERIOUS. The manifest demands predicate, schema version, scope, preconditions, child predicates, cost ceilings, digest, fixtures, failure cases, evaluator version and run receipts: far more than a plugin. Fix: require predicate, fixtures, permissions; generate the rest.
- C4 SERIOUS. Specification-edition lookup is where semantic contracts are easiest; it shows nothing about research claims. Fix: add a citation-support fixture set.
- C5 MINOR. Custodian separation and revocation precede any contributor. Fix: defer.

## Seat 11 lens: product strategy

Criterion: a named first user whose decision improves, small build on commodity parts, thesis tested first, feasible solo in 8–12 weeks.

A
- A4 SERIOUS. "A team" choosing a prototype is no segment, and whether the choice was right is unobservable in the trial. Fix: a user with a checkable job.
- A5 SERIOUS. Maps all 14 engines to recipes, including Success Connector, Writer's Dream and Learning Studio, which serve different buyers. Fix: cuts in (b).
- A6 SERIOUS. A five-to-six-arm powered trial with expert labels; A concedes labels and an outside author are harder than the dispatcher. Fix: seeded-error benchmark, labels by construction (seat-11 memo).

B
- B4 FATAL as first artifact. A deterministic parser answers the timetable question, and B says to route ordinary cases to it. Good test, implausible customer. Fix: make it a regression test.
- B5 SERIOUS. Temporal pays off in long unattended runs the first artifact lacks; evidence.md novelty row 1 finds no primitive-level novelty in durable graphs; B's own falsifier favours the embedded runner. Fix: Python runner on SQLite.
- B6 SERIOUS. Effort goes to broker and cross-store reconciliation. Fix: keep a single-writer ledger guarding paid calls, since the OpenAI SDK sends no idempotency key (#3a).

C
- C6 SERIOUS. The first user compares specification editions, outside the research audience, and must state "what their answer must establish". Users buy outcomes. Fix: derive obligations from claims extracted from the user's draft.
- C7 SERIOUS. Blackboard, backward search and invalidation are prior art (Hearsay-II, Aesop, Skyframe; novelty_report: Doyle 1979, Assay). Disclaiming novelty leaves value resting on the selector, the least-evidenced part. Fix: sell the ledger and measured stale marking.
- C8 SERIOUS. Goal compiler, leased selector, budget ledger, reverse index, three producers, checker, renderer, a human-labelled corpus, a four-arm trial at two caps and two outside maintainers exceed 8–12 weeks. Fix: ledger, one producer, one checker, renderer.

## Seat 08 lens: human–computer interaction

Criterion: a research lead detects a consequential error, keeps sound findings and corrects the record before anyone acts; claim, scope, decisive passage, source version and strongest objection appear together; justified acceptance and justified resistance are measured separately.

Against all three, SERIOUS: blinded experts score outputs, but nobody measures whether the human catches seeded errors or over-relies (Buçinca et al.; Schemmer et al.; seat-08 memo).

A
- A7 SERIOUS. "Evidence tier" labels on a decision brief invite the over-trust seat 08 flagged in V4 §8.2 `conference_ready`. Fix: list checks run and disagreements.
- A8 MINOR. Correction means changing constraints; the lead cannot narrow a claim or mark it unresolved, and "until adjudicated" names no interface. Fix: CLI narrow/unresolve with downstream preview; keep A's "observation most likely to reverse the choice".

B
- B7 SERIOUS. No operator view. Holds and reservations would sit beside conclusions, merging the progress and assurance V4 §22.2 separates. Fix: two views.
- B8 MINOR. Fewer "operator minutes" may mean missed errors. Fix: record intervention opportunities and outcomes.
- B9 MINOR. The only correction is a date-range change. Fix: claim-level narrowing.

C
- C9 SERIOUS, near fatal. A board of discharged obligations looks complete; C's own table admits missing roots yield a falsely complete answer, invisible to the one person who could catch it. Fix: show roots for editing before the run, print "not checked", test seeded omissions.
- C10 SERIOUS. "Why a worker was selected" answers a developer. Fix: design the renderer around the lead's question; keep C's correction semantics (narrowing a claim to one subtype, with stale propagation), the best offered.
- C11 SERIOUS. Users must write typed acceptance policies while templates hide the framing where errors originate. Fix: an editable plain-language obligation list.

## (a) Disagreements

06 vs 11: seat 06 says without two unaffiliated maintainers and two consuming workflows the project is just a tool; seat 11 measures one outside swap but will not gate release on it, because recruiting binds a solo student. 08 vs 11: seat 11's H1 is machine recall and precision, and seat 08 holds that machine recall can rise while human decisions worsen; its 12-person pilot consumes recruiting time seat 11 wants for adoption. 06 vs 08 on C: typed obligations give the lead per-claim structure, yet manufacture false completeness. Against other seats: seat 03 favours a durable engine, which seat 11 rejects for v1 and seat 06 accepts only host-side; seat 01 keeps the 55-role catalogue, which all three lenses reject.

## (b) Combine and cut

Combine: C's obligations and meaning-and-scope fixtures (without the selector); A's brief content plus seat 08's correction path (narrow, unresolve, preview, reopen checks); B's embedded ledger with stable effect IDs; seat 11's CLI plus Claude Code plugin evaluated on a seeded Inspect benchmark; and the novelty report's positioning as applied Doyle/Skyframe/Assay, measuring invalidation precision and recall over stochastic verdicts.

Engines: merge Manual Pipeliner, Gluer and Evidence Radar into one invalidation service; keep a minimal Document Foundry as renderer; Ethical Edge becomes a policy file; cut Success Connector, Charismatic Champion, Writer's Dream, Learning Studio, Multiagent Synthesizer and Decision Arena; defer Creativity Flourisher (E05), Proof Lab and Build Lab. Pillars: thin Core; Protocol reduced to ledger, bundle and fixture schemas; Arena as Inspect tasks; cut Hub, Studio, Atlas. The 55-role catalogue has no product value: users choose outcomes (11), uncontracted names are liabilities (06), and titles like "Chief Adjudicator" lend unearned authority (08). Keep about six as internal prompts.

## (c) Ranking

None is acceptable as written. We prefer a fourth option, D: a local claim-ledger checker for AI-assisted write-ups whose first user is a researcher about to share a draft. It shows each claim with its decisive passage and strongest objection, lets the user narrow or unresolve it, and after edits marks only affected claims stale; packages follow C's fixture contracts. Among the three: C narrowed, then A narrowed, then B. C's data model is closest to D, A's brief serves the user best, and B solves an operations problem the first artifact lacks. The seat-08 lens ranks A above C: A shows what would reverse the decision; C makes the lead author the framing.

## (d) Open questions

1. Do researchers rerun a checker after editing? If not (seat-11 H3), selective invalidation has no buyer.
2. How precise is invalidation over LLM verdicts? If full reruns are cheap at document scale, it is engineering without user benefit.
3. Can a semantic contract be written for a research claim rather than a lookup? If not, interchangeability stops at narrow extractors.
4. Can unaffiliated maintainers be recruited within 12 weeks? If not, v1 makes no portability claim.
5. Does a per-claim view reduce erroneous acceptance or raise over-reliance? Until seat 08's pilot answers, ship without assurance tiers.
