# Seat 12 · Adversarial technical review · Initial position

## Rejection memo

Do not build this as specified. The two documents define different first products. V4 §0.1 asks for a full research run: landscape scan, 3–5 workers, a novelty challenge, an experiment and pause/resume. Vision §19 asks for a package loader, manifests and one example workflow "to prove that packages are portable". V4 has no package concept; its roles live in `config/roles.yaml`.

The test that would justify all this complexity is the §18.1 baseline comparison, and it is scheduled last (V4 Phase 8, §27 step 12). Every earlier acceptance test can pass on plumbing alone. The outside evidence does not favour the bet:

- Kim et al. found multi-agent effects that range from +80.8% on decomposable work to −70.0% on sequential planning.
- Anthropic reports about 15× the tokens of a chat, and calls tasks with many dependencies a poor fit.

The §7.1 pipeline is mostly one sequential chain.

Several guarantees presented as deterministic actually rest on an LLM's judgment:

- Role #1 "owns the task graph" and role #9 "defines completion" criteria, which contradicts invariant 1.
- "Mechanical" deduplication keys on a natural-language `dedup_key`.
- The Pipeliner's severity classification decides whether an S4 permission change stops work.
- "Agents cannot approve their own work" holds only per invocation, because model identity is often declared by the caller (§1.3).

The build plan also contradicts itself. §24 Task 3 calls `claude-agent-sdk` "optional", but plain `uv add` makes it a required dependency. §19.1 bans LangGraph, while the evidence ledger's own decisive test (E11) is to run the workflow on an existing framework.

## Attack points classified

| Point | Class | Evidence / § |
|---|---|---|
| The value test is deferred to the end; no frozen task suite exists from day one | FATAL as specified | V4 §18.1 vs Phase 8, §27(12); ledger E09 |
| V4 and Vision disagree on the first release | SERIOUS | V4 §0.1 vs Vision §19, §18 Phase 0 |
| LLM roles own the task graph and stopping, against invariant 1 | SERIOUS | roles #1, #6, #9 vs §2.3(1); partly mitigated by §3.1, §4.4 |
| "No self-approval" cannot be enforced at the model level | SERIOUS | §2.3(2); partly mitigated by §1.3, §25 tests 16 and 18 (PROVISIONAL) |
| A safety stop depends on LLM change classification | SERIOUS | §6.7; detect permission diffs structurally instead |
| "Mechanical" dedup needs a semantic key | SERIOUS (minor) | §6.1 schema, §10.3 |
| The "supported" and minority-protection labels rest on LLM adjudication | SERIOUS | §2.3(7), role #51, §12.2 |
| Cross-family review is required, but the sprint has one provider | SERIOUS | §21.2 `reviewer_policy` vs §24 Tasks 3, 7 |
| An ambiguous paid call must be "reconciled", with no mechanism named | SERIOUS | §7.5, §16.3; provider idempotency support UNVERIFIED |
| The budget unit is undefined: "80 model calls" vs SDK turns at `max`/`conference_ready` | SERIOUS | §21.2 vs §9.4 `max_turns: 8` |
| A custom durable scheduler is built while frameworks are banned | SERIOUS | §19.1 vs E11, novelty table |
| Hosted-model churn erodes the Arena's "reproduced" labels | SERIOUS | Vision §8.6, §22 |
| The "optional" dependency is installed as required | ADDRESSABLE | `uv add --optional <extra>` exists (local `--help`) |
| §12.4's promise to "strip active instructions" overstates what is possible | ADDRESSABLE | enforcement via §10.4, §14.2; E13 |
| `allowed_tools` does not restrict tools | ADDRESSABLE | §10.4 matches the SDK README |
| Claiming tests passed without receipts | ADDRESSABLE | §13.3, §25 test 28 |
| Editorial errors: "Section 6" should be §5; "9 engines" vs 14; Vision §25 missing | ADDRESSABLE | V4 §4.1, header, §20 |
| V4 §26 B refs 1–4 | Not fabricated | all four resolve and match |

Ref 2 tested homogeneous 7–8B models on GSM-Hard and MMLU-Hard. V4 §1.2 leaves out that scale caveat. Two claims are UNVERIFIED: the ARIS "87 skills" figure (§1.1) and the ledger's `candidate_papers.json` check.

## What survives

**Keep privileged and deterministic in the core runtime:**

- the event log and state machine
- budget enforcement before every dispatch
- a permission broker and OS sandbox that sit outside the model
- content-addressed artifacts, so audits go stale when their inputs change
- gate policy evaluated over verdict artifacts
- execution receipts
- model identity recorded as reported, never upgraded

V4 §3.1, §11 and §13.3 are sound on these points.

**Unnecessary at the start:**

- the 55 roles and 14 engines
- the matrix of axes × scopes × interaction modes
- the Multiagent Synthesizer inside a single run
- Writer's Dream, Charismatic Champion and Ethical Edge
- a new protocol alongside MCP, A2A, Inspect and RO-Crate (E15–E16)
- Hub, Arena, Studio and Atlas

**What independent distributed-systems and AI researchers would likely recommend:**

- One orchestrator, with parallel fan-out only for breadth retrieval (Kim et al.; Anthropic).
- Either a thin SQLite event log or an existing checkpointer, chosen by a one-week bake-off.
- A shared, typed claim and evidence store as the coordination layer (compare ScaleMAS).
- Deterministic verifiers (DOI resolution, hashes, numeric matching against raw files), with every LLM judgment labelled as such.
- A frozen suite of about 20 checkable tasks from week 1. Every change is compared at equal budget against a single-agent baseline, with paired per-task outcomes.
- Packages come later, as export adapters.

## Falsifier

Run V4 §24 Task 8 on 20 checkable questions at an equal token budget, in two configurations:

- (a) one strong model with deterministic citation and execution tools;
- (b) the Principal Investigator, Blind Investigator and Evidence Forensics trio.

If (b) shows clearly higher claim precision and better critical-error detection across paired, repeated tasks, my central attack is wrong. A secondary falsifier: a provider mechanism that attests model identity or makes calls idempotent would downgrade two SERIOUS rows to ADDRESSABLE.

## Sources actually opened

- https://www.mdpi.com/1999-5903/18/6/326, reached by redirect from doi.org/10.3390/fi18060326. Zhu, Liu, Yu, Zhang, *Future Internet* 18(6):326, 2026. Ref 1 confirmed.
- https://arxiv.org/abs/2605.00914, which lists DOI 10.1145/3786335.3813137 (Bertalanič & Fortuna).
- https://www.caisconf.org/program/2026/papers/decomposing-sycophancy-fragility-consensus-collapse-and-cost-in-homogeneous-mult/ — the CAIS 2026 listing links that DOI. Ref 2 confirmed. The doi.org link itself errored, and I did not open the ACM page.
- https://www.mdpi.com/3043-0097/1/2/8, reached by redirect from doi.org/10.3390/superintelligence1020008. Gao, Yu, Li, *J. Superintelligence* 1(2):8. Ref 3 confirmed.
- https://arxiv.org/abs/2502.14743 (Sun et al.). Ref 4 confirmed.
- https://github.com/anthropics/claude-agent-sdk-python
- https://www.anthropic.com/research/multi-agent-research-system
- https://arxiv.org/abs/2512.08296
- https://arxiv.org/abs/2610.16120
- https://arxiv.org/abs/2606.07591
- https://docs.langchain.com/oss/python/langgraph/persistence
- Local output of `uv add --help`.
