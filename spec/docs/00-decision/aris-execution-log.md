# ARIS skill inventory, execution order and execution log

## What exists

The supplied inventory (`aris-inventory.json`, 197 SKILL.md entries) contains the main pack plus `skills-codex`, `skills-codex-claude-review` and `skills-codex-gemini-review` variants. In this session the main pack is installed as the `aris-research-skills` plugin (93 skill directories). No skill named or described as a "council" exists in the inventory or the installed pack. The closest council-like ARIS primitives are `research-review` (one external reviewer, multi-round), `kill-argument` (two fresh threads, attack and defence, plus adjudication) and `auto-review-loop` (review→fix→re-review).

## Reviewer routes in this session

Every reviewer-bearing ARIS skill resolves its reviewer as invocation → `.aris/reviewer.json` → host default (Codex MCP), through `codex`, `antigravity`, `grok` or `claude-review` MCP routes. None of those MCP servers are connected in this session (checked: the installed `~/.claude.json` lists no MCP servers, and no `mcp__codex__*`, `mcp__antigravity__*`, `mcp__grok__*` or `mcp__claude-review__*` tools are present). Under ARIS's own rule (`shared-references/reviewer-backends.md`), an unavailable selected route is `REVIEW_UNAVAILABLE` and must not silently switch providers. This log follows that rule.

## Correct order for this mission

The skills' own composition (`idea-discovery`: research-lit → idea-creator → novelty-check → research-review → research-refine-pipeline; `research-pipeline`: idea-discovery → experiment-bridge → auto-review-loop → paper-writing) and `reviewer-independence.md` ("the reviewer forms its own assessment from primary artifacts") give this order for an architecture decision:

| Step | ARIS skill | Receives | Independence rule |
|---|---|---|---|
| 1 | `research-lit` (+ `arxiv`, `semantic-scholar`, `openalex` as sources) | the question only | none needed |
| 2 | `citation-crosscheck` / `citation-audit` | the bibliography from step 1 | blind to the claims' authors' framing |
| 3 | blind expert positions (no ARIS skill; see gap) | originals + evidence ledger | **blind** to peer positions |
| 4 | `idea-creator`-style proposal generation (3 materially different architectures) | steps 1–3 | proposals written without reading competing proposals |
| 5 | `novelty-check` | each proposal's claimed delta | fresh context |
| 6 | `research-review` | proposals + evidence, primary artifacts | fresh reviewer, not the author |
| 7 | `kill-argument` | the leading proposal | attack and defence threads both fresh; adjudicator sees both |
| 8 | `experiment-plan` | the selected direction | after selection, so the plan tests the actual decision |
| 9 | (later, after implementation) `experiment-bridge` → `result-to-claim` → `paper-claim-audit` → `citation-audit` | real results | zero-context final audit |

## Execution log (what actually ran)

| Step | Skill | Who ran it | Status | Output |
|---|---|---|---|---|
| 1 | `research-lit` | prior run (GPT), per seat memos and `evidence.md` | Ran, according to the prior record. That record says the local paper directories were empty and the arXiv helper was absent; web retrieval was used. | `evidence.md` |
| 2a | `research-lit` pre-search ID check | prior run | Ran on 9 arXiv IDs (`candidate_papers.json` → `verified_papers.json`, PASS). Existence only. | `verified_papers.json` |
| 2b | citation crosscheck | this session, fresh general-purpose subagents instructed to follow the crosscheck protocol (blind extraction, web re-fetch, field delta). **Not** the `citation-crosscheck` skill itself: that skill's deterministic `cx_verify.py` gate was not run. | Substitute, labelled | `verify/papers.md`, `verify/engineering.md` |
| 3 | council seats 01–09 | prior run | Ran blind, according to the memos' own statements | `seat-01…09.md` |
| 3 | council seats 10–12 | this session, three fresh subagents denied read access to peer memos | Substitute for a nonexistent ARIS council skill; same model family as executor | `seat-10…12.md` |
| 4 | proposals A, B, C | prior run (A signed seat 01; C signed seat 06; B unsigned) | Ran | `proposal-A/B/C.md` |
| 5 | `novelty-check` | this session, executor | Phases A, B, D ran. **Phase C cross-model verification: REVIEW_UNAVAILABLE** | `novelty_report.md` |
| 6 | `research-review` | not run | **REVIEW_UNAVAILABLE** (no reviewer MCP). Substitute: same-family critique round (step 7 substitute) | — |
| 7 | `kill-argument` | not run as a skill | **REVIEW_UNAVAILABLE**. Substitute: fresh critic subagents (attack), fresh proponent subagents (defence), and a fresh adjudicator subagent, following the skill's two-thread + adjudication structure. All Anthropic-family, so `PROVISIONAL` under V4 §7.3 and ARIS reviewer-independence rules | `deliberation/*.md` |
| 8 | `experiment-plan` | not run | **Not executed.** The session hit a usage limit during adjudication, so the first-pilot plan in `docs/11-arena-and-evaluation.md` was written directly by the executor, following the skill's claim → experiment → run-order structure. Run `/experiment-plan` on that section before the pilot. | — |
| 7b | adjudication | this session, one fresh subagent that took no part in critique or defence | Completed (`record/deliberation/adjudication.md`); PROVISIONAL | — |

## Consequences

No architectural verdict in this repository carries cross-family review. Under the repository's own verdict vocabulary, the decision report's status is `PROVISIONAL`. The cheapest upgrade is to connect one non-Anthropic reviewer route and run `research-review` and `kill-argument` on `docs/00-decision/01-architecture-decision-report.md` with fresh contexts.
