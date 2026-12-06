# Seat 11 · Product strategy · Initial position

**Judgment: these documents describe a platform company. It names no first user, and one student working with coding agents cannot ship it. Orchestration, checkpointing, permissions, plugin distribution, eval harnesses and cross-model research review are all commodities now. Only one candidate distinction survives (evidence.md, novelty row 4): a claim-level evidence ledger that records how independent each review was, and when an input changes, marks only the conclusions that depend on it as stale. Build that small, on existing infrastructure, and measure it publicly against a one-prompt baseline. Postpone the Hub, Arena, Studio, Atlas, the 55-role library and 13 of the 14 engines until outside users exist.**

## Weaknesses in the originals

1. **No first user.** VISION §16 serves four segments, and §7.2 lists six workflow domains.
2. **The engine count is wrong.** The V4 header says 9 engines, but §6.1–6.10 define 14. Five are relabelled roles: Success Connector is role 26, Charismatic Champion is 27, Ethical Edge is 28, Writer's Dream is 55, and Gluer is 53. None of them coordinates multiple agents, which is how V4 §0 defines an engine.
3. **The thesis is tested last.** VISION §8 calls Arena "the differentiator," yet baselines come in V4 Phase 8 (§23) and VISION Phase 5 (§18).
4. **It rebuilds commodity parts.** V4 §19.1 excludes LangGraph and CrewAI, then rebuilds the checkpointing, resume and human-in-the-loop that both already document. Evidence row E11 already warned against this.
5. **It contradicts itself.**
   - VISION §0.3 rejects "a directory of system prompts," but §20 makes the 55 prompts the founding library.
   - §3.5 aims to set a protocol standard, but §6 only adds one more manifest format next to Claude Code plugins, MCP `server.json` and Inspect tasks.
   - Synthesizer team-matching (§10) contradicts §19.
   - The §14 business model assumes hosting and enterprise sales staff that the project does not have.

## Answers to the premise questions

**Is 55 roles optimal?** No evidence supports 55, and V4 §0 admits this. Users choose outcomes, not catalogues. The first workflow needs about six roles: Principal Investigator, Blind Investigator, Novelty Prosecutor, one merged evidence auditor (Forensics, Provenance, Claim-to-Result and Epistemic overlap), Chief Adjudicator and a kill-argument reviewer. Most of Division A belongs in controller code.

**Registry, marketplace or protocol?** None of them yet. Distribution channels already exist:
- a Claude Code marketplace, which is a git repo with `marketplace.json`, pinnable sources and one-command install;
- the MCP registry for tools;
- Inspect for evals.

The only protocol worth writing is the run-bundle and claim-ledger schema.

**What is genuinely differentiated?** Four things:
- per-claim support states;
- the §1.3 independence profile;
- hash-based STALE invalidation (§7.3, test 20);
- equal-budget comparisons when a single component is swapped.

Everything else already exists. ARIS ships the §1.1 lifecycle as installable skills with cross-model review. AI Scientist v2 does ideation with novelty checks and tree search.

**Engines and pillars:**
- Cut Success Connector, Charismatic Champion and Writer's Dream. Each serves a different user and would be a separate product.
- Ethical Edge becomes a policy file.
- Merge Gluer, Manual Pipeliner and Evidence Radar into one invalidation service. A human edit, a source change and a package change all do the same thing: mark downstream claims stale.
- Postpone Creativity Flourisher. E05 gives no support for generating 200 candidates.
- Cut the Synthesizer and the five §6.10 engines.
- Core runs on the Claude Agent SDK or LangGraph. Arena becomes local Inspect tasks. Hub becomes a git marketplace. Studio and Atlas are cut.

## Alternative product shape and sequence

**Product:** a claim-ledger checker for AI-assisted research write-ups, shipped as a Python CLI and a Claude Code plugin.

**First user:** a student or early researcher drafting with an agent. The job they hire it for: "Before I submit, show me which sentences I can defend and which ones broke after my last edit."

**How it works:**
- It extracts material claims and resolves their sources through public metadata APIs.
- It checks each claim with a model from a different family than the one that drafted the text.
- It writes `ledger.jsonl` with V4 verdicts and independence profiles.
- After an edit, it re-checks only the claims affected.

**Sequence:**

| Weeks | Work |
|---|---|
| 1–2 | Seeded Inspect benchmark: 40–60 claims from public papers, with fabricated citations, misattributions, number mismatches and scope inflation planted. Baselines: a single prompt, plus ARIS's audit skills where they run. |
| 3–5 | Ledger, source resolver, cross-family check and verdicts. |
| 6–7 | Stale invalidation, plus evidence.md's dependency-revision test. |
| 8 | Release on PyPI and as a plugin. Publish paired per-task results, failures included. |
| 9–12 | Outside usage. One external developer swaps the entailment component and reproduces the comparison. This is the only ecosystem test in the plan. |

A multi-agent research workflow comes second, built on an existing orchestrator, and only if the criteria below pass.

## Falsifier and kill criteria

Fix these thresholds before the first run.

- **H1, value.** At no more than 2× the baseline's cost, the checker's recall on the seeded unsupported claims beats the single-prompt baseline by at least 15 points, with precision of at least 0.8 and non-overlapping confidence intervals. **Kill** if it does not: the tool is then just a prompt. Publish the negative result.
- **H2, staleness.** After seeded revisions, it misses no more than 5% of affected claims and needlessly invalidates no more than 20% of unaffected ones. **Otherwise**, drop invalidation as a selling point.
- **H3, adoption.** Within 4 weeks, at least 5 of 20 or more targeted users run it on their own document, and at least 3 rerun it unprompted within 14 days. **Otherwise**, stop coding and re-interview users.
- **H4, ecosystem.** By week 12, at least one outside contributor submits a replacement component and someone reproduces the comparison. **If not**, no Hub, inheritance or package-format work for six months.

## Sources actually opened

- inspect.aisi.org.uk: tasks (dataset + solver + scorer), sandboxes, external agents such as Claude Code, a log viewer and a listing of "over 200" benchmarks.
- github.com/modelcontextprotocol/registry: "an app store for MCP servers"; preview status with a v0.1 API freeze.
- docs.langchain.com/oss/python/langgraph/persistence: checkpointers, time travel, human-in-the-loop and `SqliteSaver`.
- openai.github.io/openai-agents-python: handoffs, guardrails, sessions, tracing and non-OpenAI providers.
- github.com/ag2ai/ag2: the v1.0 Network with a registry, write-ahead log, audit trail and human-in-the-loop hook.
- docs.crewai.com: flows that persist and resume.
- github.com/SakanaAI/AI-Scientist-v2: novelty checks, tree search and a write-up stage; reports "lower success rates" than v1; warns to run it in a sandbox.
- github.com/wanshuiyin/Auto-claude-code-research-in-sleep: "Markdown-only skills," a plugin install and cross-model review.
- code.claude.com/docs/en/plugin-marketplaces: a git repo plus `marketplace.json`, with ref/sha pinning.
- code.claude.com/docs/en/agent-sdk/overview: subagents, hooks, permissions, sessions and plugins.
- E05 and E11 are evidence-ledger leads; I did not open them.
